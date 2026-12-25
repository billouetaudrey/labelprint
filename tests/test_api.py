"""Integration tests for FastAPI endpoints, settings persistence, and Web Share Target."""

from __future__ import annotations

from unittest.mock import patch

import fitz
import pytest
from fastapi.testclient import TestClient

from app.main import app


def _make_pdf_bytes(pages: int = 1) -> bytes:
    with fitz.open() as doc:
        for i in range(pages):
            page = doc.new_page(width=595, height=842)
            page.draw_rect(fitz.Rect(40, 40, 260, 360), color=(0, 0, 0), fill=(0, 0, 0))
            page.insert_text((60, 80), f"Label {i + 1}")
        return doc.tobytes()


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    cfg_path = tmp_path / "config.json"
    jobs_dir = tmp_path / "jobs"
    monkeypatch.setenv("LABELPRINT_CONFIG_PATH", str(cfg_path))
    monkeypatch.setenv("LABELPRINT_JOBS_DIR", str(jobs_dir))
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_USERNAME", "admin")
    monkeypatch.setenv("AUTH_PASSWORD", "super-secret-pass")
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret-key")
    return tmp_path


@pytest.fixture()
def auth_client(isolated_env):
    client = TestClient(app)
    res = client.post(
        "/login",
        data={"username": "admin", "password": "super-secret-pass", "next": "/"},
        follow_redirects=False,
    )
    assert res.status_code == 303
    return client


def test_health_and_manifest(isolated_env):
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.json()["version"] == "1.9.2"

    res_manifest = client.get("/manifest.json")
    assert res_manifest.status_code == 200
    m = res_manifest.json()
    assert m["name"] == "LabelPrint"
    assert m["share_target"]["action"] == "/share-target"
    assert m["share_target"]["params"]["files"][0]["name"] == "file"
    assert m["file_handlers"][0]["accept"]["application/pdf"] == [".pdf"]

    res_sw = client.get("/sw.js")
    assert res_sw.status_code == 200


def test_auth_protection_login_and_logout(isolated_env):
    client = TestClient(app)

    # Unauthenticated UI redirects to /login, API returns 401
    res_root = client.get("/", follow_redirects=False)
    assert res_root.status_code == 302
    assert res_root.headers["location"].startswith("/login")

    res_api = client.get("/api/settings")
    assert res_api.status_code == 401

    # Wrong password fails
    res_bad = client.post(
        "/login",
        data={"username": "admin", "password": "wrong", "next": "/"},
        follow_redirects=False,
    )
    assert res_bad.status_code == 401

    # Valid login with remember=true sets persistent 30-day HttpOnly cookie
    res_ok = client.post(
        "/login",
        data={"username": "admin", "password": "super-secret-pass", "next": "/", "remember": "true"},
        follow_redirects=False,
    )
    assert res_ok.status_code == 303
    assert "labelprint_session" in res_ok.cookies
    set_cookie = res_ok.headers.get("set-cookie", "")
    assert "Max-Age=2592000" in set_cookie
    assert "HttpOnly" in set_cookie

    # Login without remember sets temporary session cookie (no Max-Age / Expires)
    temp_client = TestClient(app)
    res_temp = temp_client.post(
        "/login",
        data={"username": "admin", "password": "super-secret-pass", "next": "/"},
        follow_redirects=False,
    )
    assert res_temp.status_code == 303
    temp_cookie = res_temp.headers.get("set-cookie", "")
    assert "Max-Age=" not in temp_cookie
    assert "expires=" not in temp_cookie.lower()

    # Now API works
    assert client.get("/api/settings").status_code == 200

    # Logout clears cookie and redirects
    res_out = client.post("/logout", follow_redirects=False)
    assert res_out.status_code == 303
    assert res_out.headers["location"] == "/login"
    assert client.get("/api/settings").status_code == 401


def test_settings_persistence_and_profiles(auth_client):
    client = auth_client

    res = client.get("/api/settings")
    assert res.status_code == 200
    data = res.json()
    data["zebra_ip"] = "10.0.0.42"
    data["dpi"] = 300
    data["label_size"] = "100x100mm"

    res_put = client.put("/api/settings", json=data)
    assert res_put.status_code == 200
    assert res_put.json()["zebra_ip"] == "10.0.0.42"
    assert res_put.json()["dpi"] == 300
    assert res_put.json()["label_size"] == "100x100mm"

    res_prof = client.post(
        "/api/settings/profiles",
        json={"name": "Vinted", "x": 0.0, "y": 0.0, "width": 0.5, "height": 0.5, "rotation": 90},
    )
    assert res_prof.status_code == 200
    profiles = res_prof.json()["custom_profiles"]
    assert len(profiles) == 1
    assert profiles[0]["name"] == "Vinted"

    res_del = client.delete(f"/api/settings/profiles/{profiles[0]['id']}")
    assert res_del.status_code == 200
    assert res_del.json()["custom_profiles"] == []


def test_upload_preview_download_and_print_flow(auth_client):
    client = auth_client
    pdf_bytes = _make_pdf_bytes(pages=2)

    res_up = client.post(
        "/api/upload",
        files=[("files", ("mondial_relay.pdf", pdf_bytes, "application/pdf"))],
    )
    assert res_up.status_code == 200
    job = res_up.json()
    assert len(job["pages"]) == 2
    job_id = job["job_id"]

    res_auto = client.get(f"/api/jobs/{job_id}/pages/0/auto-crop")
    assert res_auto.status_code == 200
    crop = res_auto.json()
    assert 0 < crop["width"] < 1

    res_thumb = client.get(f"/api/jobs/{job_id}/pages/0/thumb")
    assert res_thumb.status_code == 200
    assert res_thumb.content.startswith(b"\x89PNG")

    res_prev = client.post(
        "/api/preview",
        json={"job_id": job_id, "page_uid": 0, "crop": crop, "rotation": 0},
    )
    assert res_prev.status_code == 200
    assert res_prev.content.startswith(b"\x89PNG")

    res_dl = client.post(
        "/api/download-pdf",
        json={"job_id": job_id, "page_uid": 0, "crop": crop, "rotation": 0},
    )
    assert res_dl.status_code == 200
    assert res_dl.content.startswith(b"%PDF")

    with patch("app.main.send_zpl_tcp") as mock_send:
        res_print = client.post(
            "/api/print",
            json={"job_id": job_id, "page_uid": 0, "crop": crop, "copies": 2},
        )
        assert res_print.status_code == 200
        assert res_print.json()["status"] == "ok"
        mock_send.assert_called_once()


def test_share_target_preserves_pdf_across_login(isolated_env):
    client = TestClient(app, base_url="https://testserver")
    pdf_bytes = _make_pdf_bytes(pages=1)

    res = client.post(
        "/share-target",
        files=[("file", ("vinted.pdf", pdf_bytes, "application/pdf"))],
        follow_redirects=False,
    )
    assert res.status_code == 303
    location = res.headers["location"]
    assert location.startswith("/login?next=%2F%3Fshared_id%3D")

    # Log in behind HTTPS reverse proxy with the preserved next target
    next_param = location.split("next=")[1]
    from urllib.parse import unquote
    res_login = client.post(
        "/login",
        data={"username": "admin", "password": "super-secret-pass", "next": unquote(next_param), "remember": "true"},
        headers={"X-Forwarded-Proto": "https"},
        follow_redirects=False,
    )
    assert res_login.status_code == 303
    assert "Secure" in res_login.headers.get("set-cookie", "")
    assert res_login.headers["location"].startswith("/?shared_id=")
    job_id = res_login.headers["location"].split("shared_id=")[1]

    res_job = client.get(f"/api/jobs/{job_id}")
    assert res_job.status_code == 200
    assert len(res_job.json()["pages"]) == 1


def test_share_target_authenticated_direct_redirect(auth_client):
    pdf_bytes = _make_pdf_bytes(pages=1)
    res = auth_client.post(
        "/share-target",
        files=[("file", ("colissimo.pdf", pdf_bytes, "application/pdf"))],
        follow_redirects=False,
    )
    assert res.status_code == 303
    assert res.headers["location"].startswith("/?shared_id=")


def test_discover_printers_endpoint(auth_client):
    client = auth_client
    fake = {
        "printers": [
            {"type": "zpl", "ip": "192.168.1.50", "port": 9100, "model": "ZD420", "dpi": 203, "label": "Zebra ZD420 (192.168.1.50:9100)"}
        ],
        "scanned_subnet": "192.168.1.0/24",
        "cups_available": False,
    }
    with patch("app.main.discover_printers", return_value=fake):
        res = client.get("/api/printers/discover")
        assert res.status_code == 200
        assert res.json()["printers"][0]["ip"] == "192.168.1.50"


def test_check_update_endpoint_and_cache(isolated_env, auth_client):
    # Unauthenticated request is rejected
    anon = TestClient(app)
    assert anon.get("/api/check-update").status_code == 401

    from app import updater
    updater._update_cache["data"] = None
    updater._update_cache["timestamp"] = 0.0

    fake_remote = {
        "latest_version": "9.9.9",
        "release_url": "https://github.com/billouetaudrey/labelprint/releases/tag/v9.9.9",
        "changelog": "- Nouveautés de test",
        "error": None,
    }
    with patch("app.updater._fetch_remote_version_info", return_value=fake_remote) as fetch_mock:
        res1 = auth_client.get("/api/check-update")
        assert res1.status_code == 200
        body1 = res1.json()
        assert body1["update_available"] is True
        assert body1["latest_version"] == "9.9.9"
        assert body1["cached"] is False
        assert fetch_mock.call_count == 1

        # Second call within 1h uses server-side cache
        res2 = auth_client.get("/api/check-update")
        assert res2.status_code == 200
        assert res2.json()["cached"] is True
        assert fetch_mock.call_count == 1


def test_apply_update_endpoint(isolated_env, auth_client, tmp_path, monkeypatch):
    # Unauthenticated request is rejected
    anon = TestClient(app)
    assert anon.post("/api/apply-update").status_code == 401

    from app import updater
    # Missing .git directory returns clear 400 error
    monkeypatch.setattr(updater, "BASE_DIR", tmp_path)
    res_no_git = auth_client.post("/api/apply-update")
    assert res_no_git.status_code == 400
    assert ".git" in res_no_git.json()["detail"]

    # With .git present and mocked git commands + update available
    (tmp_path / ".git").mkdir()
    fake_info = {"update_available": True, "latest_version": "9.9.9", "error": None}
    import subprocess
    ok_proc = subprocess.CompletedProcess(args=["git"], returncode=0, stdout="", stderr="")
    with (
        patch("app.updater.check_for_updates", return_value=fake_info),
        patch("app.updater._run_git", return_value=ok_proc) as git_mock,
        patch("app.main.asyncio.create_task") as task_mock,
    ):
        res_ok = auth_client.post("/api/apply-update")
        assert res_ok.status_code == 200
        assert res_ok.json()["restarting"] is True
        assert git_mock.call_count == 2
        task_mock.assert_called_once()
        # Close unawaited coroutine passed to mocked create_task to avoid RuntimeWarning
        task_mock.call_args[0][0].close()
