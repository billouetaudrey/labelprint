"""GitHub release/version update checker with 1-hour server-side cache."""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from app.config import APP_VERSION, BASE_DIR

CACHE_TTL_SECONDS = 3600  # 1 hour

_update_cache: dict[str, object] = {
    "timestamp": 0.0,
    "repo": "",
    "data": None,
}


def _parse_repo_from_url(url: str) -> str | None:
    """Extract `owner/repo` from a GitHub HTTPS or SSH remote URL."""
    s = url.strip()
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", s)
    return match.group(1) if match else None


def detect_github_repo() -> str:
    """Detect `owner/repo` from GITHUB_REPO env, `git remote get-url origin`, or fallback."""
    env_repo = os.environ.get("GITHUB_REPO", "").strip()
    if env_repo:
        return env_repo

    try:
        res = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode == 0 and res.stdout:
            parsed = _parse_repo_from_url(res.stdout)
            if parsed:
                return parsed
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    return "billouetaudrey/labelprint"


def _parse_semver(version: str | None) -> tuple[int, ...]:
    """Parse a version string like `v1.8.0` into a comparable integer tuple."""
    if not version:
        return (0,)
    cleaned = version.strip().lstrip("vV")
    nums = re.findall(r"\d+", cleaned)
    return tuple(int(n) for n in nums[:4]) if nums else (0,)


def _github_get_json(url: str, timeout: float = 4.0) -> dict:
    """Perform a GitHub API GET request with optional GITHUB_TOKEN."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"LabelPrint/{APP_VERSION}",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_changelog_section(markdown: str, version: str) -> str:
    """Extract the CHANGELOG.md section matching `version`."""
    pattern = rf"##\s*\[?v?{re.escape(version.lstrip('vV'))}\]?[^\n]*\n(.*?)(?=\n##\s|\Z)"
    match = re.search(pattern, markdown, flags=re.DOTALL)
    if not match:
        return ""
    return match.group(1).strip()[:1200]


def _fetch_remote_version_info(repo: str) -> dict:
    """Query GitHub `/releases/latest`, falling back to `VERSION` & `CHANGELOG.md` on `main`."""
    repo_url = f"https://github.com/{repo}"

    # 1. Try GitHub Releases API first
    try:
        rel = _github_get_json(f"https://api.github.com/repos/{repo}/releases/latest")
        latest = str(rel.get("tag_name", "")).lstrip("vV")
        if latest:
            return {
                "latest_version": latest,
                "release_url": rel.get("html_url") or repo_url,
                "changelog": (rel.get("body") or "").strip()[:1200],
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        if exc.code not in (404,):
            raise

    # 2. Fallback: read VERSION file from `main` branch
    ver_data = _github_get_json(f"https://api.github.com/repos/{repo}/contents/VERSION?ref=main")
    raw_b64 = ver_data.get("content", "")
    latest = base64.b64decode(raw_b64).decode("utf-8").strip().lstrip("vV")

    changelog_text = ""
    try:
        cl_data = _github_get_json(f"https://api.github.com/repos/{repo}/contents/CHANGELOG.md?ref=main")
        cl_md = base64.b64decode(cl_data.get("content", "")).decode("utf-8")
        changelog_text = _extract_changelog_section(cl_md, latest)
    except Exception:
        pass

    return {
        "latest_version": latest,
        "release_url": f"{repo_url}/blob/main/CHANGELOG.md",
        "changelog": changelog_text,
        "error": None,
    }


def check_for_updates(force: bool = False) -> dict:
    """Check GitHub for a newer LabelPrint version with 1-hour caching."""
    repo = detect_github_repo()
    now = time.time()

    if (
        not force
        and _update_cache["data"] is not None
        and _update_cache["repo"] == repo
        and (now - float(_update_cache["timestamp"])) < CACHE_TTL_SECONDS
    ):
        cached = dict(_update_cache["data"])  # type: ignore[arg-type]
        cached["cached"] = True
        return cached

    base_result = {
        "current_version": APP_VERSION,
        "latest_version": None,
        "update_available": False,
        "release_url": f"https://github.com/{repo}",
        "changelog": "",
        "error": None,
        "cached": False,
    }

    try:
        remote = _fetch_remote_version_info(repo)
        latest = remote["latest_version"]
        update_available = bool(latest) and (_parse_semver(latest) > _parse_semver(APP_VERSION))
        result = {
            **base_result,
            "latest_version": latest,
            "update_available": update_available,
            "release_url": remote["release_url"],
            "changelog": remote["changelog"],
            "error": None,
        }
        _update_cache["timestamp"] = now
        _update_cache["repo"] = repo
        _update_cache["data"] = result
        return result
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            msg = "Dépôt GitHub privé ou introuvable (HTTP 404). Renseignez GITHUB_TOKEN si le dépôt est privé."
        elif exc.code == 403:
            msg = "Limite de requêtes GitHub atteinte (HTTP 403). Réessayez plus tard."
        else:
            msg = f"Erreur API GitHub (HTTP {exc.code})."
        return {**base_result, "error": msg}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            **base_result,
            "error": f"Impossible de contacter GitHub : {exc}",
        }


class UpdateApplyError(Exception):
    """Raised when applying a git update fails."""


def _run_git(args: list[str], timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
    """Run a git command inside BASE_DIR with safe.directory configured."""
    return subprocess.run(
        ["git", "-c", f"safe.directory={BASE_DIR}", *args],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def apply_github_update() -> dict:
    """Fetch origin/main and reset local repository, then signal server restart."""
    if not shutil.which("git"):
        raise UpdateApplyError("La commande 'git' est introuvable dans le conteneur.")

    if not (BASE_DIR / ".git").exists():
        raise UpdateApplyError(
            "Dossier .git introuvable dans /app. Montez le dépôt (ex: .:/app) dans "
            "docker-compose.yml pour activer la mise à jour en un clic."
        )

    info = check_for_updates(force=True)
    if info.get("error"):
        raise UpdateApplyError(str(info["error"]))

    if not info.get("update_available"):
        return {
            "status": "up_to_date",
            "message": f"L'application est déjà à jour (v{APP_VERSION}).",
            "restarting": False,
        }

    try:
        fetch_res = _run_git(["fetch", "origin", "main"], timeout=30.0)
        if fetch_res.returncode != 0:
            err = (fetch_res.stderr or fetch_res.stdout or "Erreur git fetch").strip()
            raise UpdateApplyError(f"Échec de git fetch : {err}")

        reset_res = _run_git(["reset", "--hard", "origin/main"], timeout=15.0)
        if reset_res.returncode != 0:
            err = (reset_res.stderr or reset_res.stdout or "Erreur git reset").strip()
            raise UpdateApplyError(f"Échec de git reset : {err}")
    except PermissionError as exc:
        raise UpdateApplyError(f"Permissions insuffisantes pour mettre à jour : {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise UpdateApplyError("Délai dépassé lors de la synchronisation avec GitHub.") from exc
    except OSError as exc:
        raise UpdateApplyError(f"Erreur système lors de la mise à jour : {exc}") from exc

    _update_cache["data"] = None
    _update_cache["timestamp"] = 0.0

    return {
        "status": "ok",
        "message": f"Mise à jour vers v{info.get('latest_version')} appliquée. Redémarrage…",
        "restarting": True,
        "target_version": info.get("latest_version"),
    }
