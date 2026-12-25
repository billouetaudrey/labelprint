"""FastAPI application for LabelPrint."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import time
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.auth import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE,
    create_session_token,
    get_auth_credentials,
    get_authenticated_user,
    is_auth_enabled,
    is_https_request,
    sanitize_next_url,
    verify_credentials,
)
from app.config import (
    APP_VERSION,
    AppSettings,
    CropProfile,
    load_settings,
    resolve_label_dimensions_mm,
    save_settings,
)
from app.pdf_processor import (
    CropRect,
    detect_content_bbox,
    export_label_pdf,
    get_pdf_pages_meta,
    image_to_png_bytes,
    render_label_image,
    render_page_preview,
)
from app.printer import (
    PrinterConnectionError,
    discover_printers,
    image_to_zpl,
    send_cups_pdf,
    send_zpl_tcp,
    test_cups_printer,
    test_tcp_connection,
)
from app.updater import UpdateApplyError, apply_github_update, check_for_updates, detect_github_repo

APP_DIR = Path(__file__).resolve().parent
BASE_DIR = APP_DIR.parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

JOB_TTL_SECONDS = 7200  # 2 hours


def get_jobs_dir() -> Path:
    """Return the temporary jobs directory, configurable via env var."""
    path = Path(os.environ.get("LABELPRINT_JOBS_DIR", "/tmp/labelprint_jobs"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def cleanup_expired_jobs() -> None:
    """Remove job folders older than JOB_TTL_SECONDS."""
    jobs_dir = get_jobs_dir()
    now = time.time()
    for entry in jobs_dir.iterdir():
        if entry.is_dir():
            try:
                if now - entry.stat().st_mtime > JOB_TTL_SECONDS:
                    shutil.rmtree(entry, ignore_errors=True)
            except OSError:
                pass


class CropInput(BaseModel):
    """Normalized crop coordinates from client."""

    x: float = Field(0.0, ge=0.0, le=1.0)
    y: float = Field(0.0, ge=0.0, le=1.0)
    width: float = Field(1.0, gt=0.0, le=1.0)
    height: float = Field(1.0, gt=0.0, le=1.0)


class RenderRequest(BaseModel):
    """Parameters for label preview, PDF export, or printing."""

    job_id: str
    page_uid: int = Field(0, ge=0)
    crop: CropInput = Field(default_factory=CropInput)
    rotation: Literal[0, 90, 180, 270] = 0
    dpi: Literal[203, 300] | None = None
    threshold: int = Field(150, ge=40, le=220)
    bw_mode: Literal["threshold", "dither"] = "threshold"
    fit_mode: Literal["contain", "stretch"] = "contain"
    label_size: Literal["4x6in", "100x150mm", "100x100mm", "custom"] | None = None
    label_width_mm: float | None = Field(default=None, ge=20.0, le=300.0)
    label_height_mm: float | None = Field(default=None, ge=20.0, le=300.0)
    copies: int = Field(1, ge=1, le=50)


class TestPrinterRequest(BaseModel):
    """Optional overrides when testing printer connectivity from Settings modal."""

    print_method: Literal["zpl", "cups"] | None = None
    zebra_ip: str | None = None
    zebra_port: int | None = None
    cups_printer: str | None = None


app = FastAPI(title="LabelPrint", version=APP_VERSION)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

PUBLIC_EXACT_PATHS = {"/login", "/logout", "/manifest.json", "/sw.js", "/api/health", "/share-target"}


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """Enforce signed session cookie on UI and API routes when AUTH_ENABLED is true."""
    path = request.url.path
    if (
        not is_auth_enabled()
        or path in PUBLIC_EXACT_PATHS
        or path.startswith("/static/")
    ):
        return await call_next(request)

    if get_authenticated_user(request) is not None:
        return await call_next(request)

    if path.startswith("/api/"):
        return JSONResponse(status_code=401, content={"detail": "Authentification requise."})

    target = path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(url=f"/login?next={quote(target, safe='')}", status_code=302)


async def _create_job_from_uploads(files: list[UploadFile]) -> dict:
    """Persist uploaded PDFs into a job directory and extract page metadata."""
    cleanup_expired_jobs()
    valid_pdfs: list[tuple[str, bytes]] = []

    for f in files:
        content = await f.read()
        if not content:
            continue
        filename = f.filename or "etiquette.pdf"
        if not (filename.lower().endswith(".pdf") or content.startswith(b"%PDF")):
            continue
        valid_pdfs.append((filename, content))

    if not valid_pdfs:
        raise HTTPException(
            status_code=400,
            detail="Aucun fichier PDF valide reçu. Veuillez importer au moins un PDF.",
        )

    job_id = uuid4().hex[:12]
    job_dir = get_jobs_dir() / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    pages: list[dict] = []
    uid = 0
    for file_idx, (filename, pdf_bytes) in enumerate(valid_pdfs):
        try:
            pdf_pages = get_pdf_pages_meta(pdf_bytes)
        except Exception as exc:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(
                status_code=400,
                detail=f"Impossible de lire le PDF '{filename}' : {exc}",
            ) from exc

        pdf_path = job_dir / f"{file_idx}.pdf"
        pdf_path.write_bytes(pdf_bytes)

        for p in pdf_pages:
            pages.append(
                {
                    "page_uid": uid,
                    "file_index": file_idx,
                    "page_index": p["page_index"],
                    "filename": filename,
                    "total_pages_in_file": len(pdf_pages),
                    "width_pt": p["width_pt"],
                    "height_pt": p["height_pt"],
                }
            )
            uid += 1

    meta = {"job_id": job_id, "pages": pages}
    (job_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return meta


def _load_job_page(job_id: str, page_uid: int) -> tuple[bytes, int]:
    """Load PDF bytes and page index for a given job_id and global page_uid."""
    if not job_id.isalnum():
        raise HTTPException(status_code=400, detail="Identifiant de job invalide.")
    job_dir = get_jobs_dir() / job_id
    meta_path = job_dir / "meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="Session expirée ou introuvable. Veuillez réimporter le PDF.")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    pages = meta.get("pages", [])
    if page_uid < 0 or page_uid >= len(pages):
        raise HTTPException(status_code=404, detail="Page introuvable dans cette session.")

    page_info = pages[page_uid]
    pdf_path = job_dir / f"{page_info['file_index']}.pdf"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Fichier PDF source introuvable.")

    return pdf_path.read_bytes(), int(page_info["page_index"])


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, next: str = "/"):
    """Render the mobile-first login page."""
    safe_next = sanitize_next_url(next)
    if get_authenticated_user(request) is not None:
        return RedirectResponse(url=safe_next, status_code=302)
    _, expected_pass = get_auth_credentials()
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "app_version": APP_VERSION,
            "next_url": safe_next,
            "error": "",
            "auth_configured": bool(expected_pass),
        },
    )


@app.post("/login", response_class=HTMLResponse)
async def login_submit(
    request: Request,
    username: str = Form(default=""),
    password: str = Form(default=""),
    next: str = Form(default="/"),
    remember: bool = Form(default=False),
):
    """Verify credentials and set an HttpOnly signed session cookie."""
    safe_next = sanitize_next_url(next)
    _, expected_pass = get_auth_credentials()
    if not expected_pass:
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "app_version": APP_VERSION,
                "next_url": safe_next,
                "error": "Mot de passe serveur non configuré (définissez AUTH_PASSWORD).",
                "auth_configured": False,
            },
            status_code=503,
        )

    if not verify_credentials(username.strip(), password):
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "app_version": APP_VERSION,
                "next_url": safe_next,
                "error": "Identifiant ou mot de passe incorrect.",
                "auth_configured": True,
            },
            status_code=401,
        )

    token = create_session_token(username.strip())
    response = RedirectResponse(url=safe_next, status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE if remember else None,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
        path="/",
    )
    return response


@app.post("/logout")
async def logout():
    """Clear the session cookie and redirect to /login."""
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return response


@app.get("/", response_class=HTMLResponse)
async def index(
    request: Request,
    shared_id: str | None = None,
    shared: str | None = None,
    share_error: str | None = None,
):
    """Serve the main mobile-first LabelPrint web interface."""
    settings = load_settings()
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_version": APP_VERSION,
            "settings_json": settings.model_dump_json(),
            "shared_job_id": shared_id or shared or "",
            "share_error": share_error or "",
            "auth_enabled": is_auth_enabled(),
            "github_repo_url": f"https://github.com/{detect_github_repo()}",
        },
    )


@app.get("/manifest.json")
async def manifest():
    """Serve PWA manifest at root scope."""
    return FileResponse(str(STATIC_DIR / "manifest.json"), media_type="application/manifest+json")


@app.get("/sw.js")
async def service_worker():
    """Serve Service Worker at root scope."""
    return FileResponse(str(STATIC_DIR / "sw.js"), media_type="application/javascript")


@app.get("/api/health")
async def health():
    """Docker healthcheck endpoint."""
    return {"status": "ok", "version": APP_VERSION}


@app.post("/share-target")
async def share_target(
    request: Request,
    file: list[UploadFile] = File(default=[]),
    files: list[UploadFile] = File(default=[]),
    title: str = Form(default=""),
    text: str = Form(default=""),
    url: str = Form(default=""),
):
    """Receive PDF files shared from Android/PWA Web Share Target API."""
    is_authed = get_authenticated_user(request) is not None
    incoming = [*file, *files]
    try:
        meta = await _create_job_from_uploads(incoming)
        dest = f"/?shared_id={meta['job_id']}"
    except HTTPException:
        dest = "/?share_error=invalid_pdf"

    if not is_authed:
        return RedirectResponse(url=f"/login?next={quote(dest, safe='')}", status_code=303)
    return RedirectResponse(url=dest, status_code=303)


@app.post("/api/upload")
async def upload_pdfs(files: list[UploadFile] = File(...)):
    """Upload one or more label PDFs and return extracted page list."""
    return await _create_job_from_uploads(files)


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    """Return metadata for an existing upload/share job."""
    if not job_id.isalnum():
        raise HTTPException(status_code=400, detail="Identifiant de job invalide.")
    meta_path = get_jobs_dir() / job_id / "meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="Session expirée ou introuvable.")
    return JSONResponse(content=json.loads(meta_path.read_text(encoding="utf-8")))


@app.get("/api/jobs/{job_id}/pages/{page_uid}/image")
async def get_page_image(job_id: str, page_uid: int):
    """Return PNG preview of the full PDF page for Cropper.js."""
    pdf_bytes, page_index = _load_job_page(job_id, page_uid)
    png_bytes = render_page_preview(pdf_bytes, page_index, preview_dpi=150)
    return Response(content=png_bytes, media_type="image/png")


@app.get("/api/jobs/{job_id}/pages/{page_uid}/thumb")
async def get_page_thumb(job_id: str, page_uid: int):
    """Return a lightweight PNG thumbnail for the bottom adjacent-pages strip."""
    pdf_bytes, page_index = _load_job_page(job_id, page_uid)
    png_bytes = render_page_preview(pdf_bytes, page_index, preview_dpi=55)
    return Response(content=png_bytes, media_type="image/png")


@app.get("/api/jobs/{job_id}/pages/{page_uid}/auto-crop")
async def get_auto_crop(job_id: str, page_uid: int):
    """Detect and return the normalized bounding box of non-white content."""
    pdf_bytes, page_index = _load_job_page(job_id, page_uid)
    bbox = detect_content_bbox(pdf_bytes, page_index)
    return {
        "x": round(bbox.x, 4),
        "y": round(bbox.y, 4),
        "width": round(bbox.width, 4),
        "height": round(bbox.height, 4),
    }


def _render_from_request(req: RenderRequest):
    """Helper to render the 1-bit Pillow image from a RenderRequest."""
    settings = load_settings()
    dpi = req.dpi or settings.dpi
    label_size = req.label_size or settings.label_size
    width_mm, height_mm = resolve_label_dimensions_mm(
        label_size,
        req.label_width_mm if req.label_width_mm is not None else settings.label_width_mm,
        req.label_height_mm if req.label_height_mm is not None else settings.label_height_mm,
    )
    pdf_bytes, page_index = _load_job_page(req.job_id, req.page_uid)
    crop = CropRect(
        x=req.crop.x,
        y=req.crop.y,
        width=req.crop.width,
        height=req.crop.height,
    )
    return (
        render_label_image(
            pdf_bytes=pdf_bytes,
            page_index=page_index,
            crop=crop,
            rotation=req.rotation,
            dpi=dpi,
            threshold=req.threshold,
            bw_mode=req.bw_mode,
            fit_mode=req.fit_mode,
            label_width_mm=width_mm,
            label_height_mm=height_mm,
        ),
        settings,
        label_size,
        width_mm,
        height_mm,
    )


@app.post("/api/preview")
async def preview_label(req: RenderRequest):
    """Render and return the final B&W PNG preview."""
    img, _, _, _, _ = _render_from_request(req)
    return Response(content=image_to_png_bytes(img), media_type="image/png")


@app.post("/api/download-pdf")
async def download_pdf(req: RenderRequest):
    """Export the cropped label as a PDF download matching the selected label size."""
    img, _, label_size, width_mm, height_mm = _render_from_request(req)
    pdf_bytes = export_label_pdf(img, label_width_mm=width_mm, label_height_mm=height_mm)
    slug = label_size if label_size != "custom" else f"{round(width_mm)}x{round(height_mm)}mm"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="etiquette-{slug}.pdf"'},
    )


@app.post("/api/print")
async def print_label(req: RenderRequest):
    """Render the label and send it to the configured Zebra printer."""
    img, settings, _, width_mm, height_mm = _render_from_request(req)

    try:
        if settings.print_method == "cups":
            pdf_bytes = export_label_pdf(img, label_width_mm=width_mm, label_height_mm=height_mm)
            send_cups_pdf(
                settings.cups_printer,
                pdf_bytes,
                copies=req.copies,
                label_width_mm=width_mm,
                label_height_mm=height_mm,
            )
            return {
                "status": "ok",
                "method": "cups",
                "message": f"Étiquette envoyée vers CUPS ({settings.cups_printer}, {req.copies} copie(s)).",
            }

        zpl_bytes = image_to_zpl(img, copies=req.copies)
        send_zpl_tcp(settings.zebra_ip, settings.zebra_port, zpl_bytes)
        return {
            "status": "ok",
            "method": "zpl",
            "message": f"Étiquette imprimée sur Zebra ({settings.zebra_ip}:{settings.zebra_port}, {req.copies} copie(s)).",
        }
    except PrinterConnectionError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/api/settings")
async def get_settings():
    """Return current persisted settings."""
    return load_settings()


@app.put("/api/settings")
async def update_settings(new_settings: AppSettings):
    """Save updated settings to persistent JSON."""
    saved = save_settings(new_settings)
    return saved


@app.post("/api/settings/profiles")
async def add_profile(profile: CropProfile):
    """Add a custom crop profile to persisted settings."""
    settings = load_settings()
    settings.custom_profiles.append(profile)
    save_settings(settings)
    return settings


@app.delete("/api/settings/profiles/{profile_id}")
async def delete_profile(profile_id: str):
    """Delete a custom crop profile by ID."""
    settings = load_settings()
    settings.custom_profiles = [p for p in settings.custom_profiles if p.id != profile_id]
    save_settings(settings)
    return settings


@app.get("/api/printers/discover")
async def discover_printers_endpoint():
    """Scan local network (TCP 9100 + ZPL ~HI) and CUPS for available printers."""
    return await asyncio.to_thread(discover_printers)


@app.get("/api/check-update")
async def check_update_endpoint(force: bool = False):
    """Check GitHub for a newer LabelPrint version (cached 1h)."""
    return await asyncio.to_thread(check_for_updates, force)


async def _delayed_restart() -> None:
    """Exit process cleanly after 1s so Docker `restart: unless-stopped` relaunches it."""
    await asyncio.sleep(1.0)
    os.kill(os.getpid(), signal.SIGTERM)


@app.post("/api/apply-update")
async def apply_update_endpoint():
    """Pull latest code from GitHub and trigger a clean server restart."""
    try:
        result = await asyncio.to_thread(apply_github_update)
    except UpdateApplyError as exc:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    if result.get("restarting"):
        asyncio.create_task(_delayed_restart())
    return result


@app.post("/api/settings/test-printer")
async def test_printer(req: TestPrinterRequest):
    """Test connectivity to the configured or provided printer."""
    settings = load_settings()
    method = req.print_method or settings.print_method

    try:
        if method == "cups":
            printer = req.cups_printer if req.cups_printer is not None else settings.cups_printer
            msg = test_cups_printer(printer)
        else:
            ip = req.zebra_ip if req.zebra_ip is not None else settings.zebra_ip
            port = req.zebra_port if req.zebra_port is not None else settings.zebra_port
            msg = test_tcp_connection(ip, port)
        return {"status": "ok", "message": msg}
    except PrinterConnectionError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})
