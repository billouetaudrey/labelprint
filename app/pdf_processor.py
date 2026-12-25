"""PDF rendering, smart bounding-box detection, cropping, and 10x15 cm label export."""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Literal

import fitz  # PyMuPDF
from PIL import Image, ImageOps

def mm_to_px(width_mm: float, height_mm: float, dpi: int) -> tuple[int, int]:
    """Convert physical label dimensions in mm to exact pixels at given DPI."""
    if dpi not in (203, 300):
        raise ValueError(f"DPI non supporté : {dpi}")
    w_px = max(1, round(width_mm / 25.4 * dpi))
    h_px = max(1, round(height_mm / 25.4 * dpi))
    return w_px, h_px


@dataclass(frozen=True)
class CropRect:
    """Normalized crop rectangle (0.0 to 1.0)."""

    x: float = 0.0
    y: float = 0.0
    width: float = 1.0
    height: float = 1.0

    def clamped(self) -> CropRect:
        """Return a valid CropRect clamped within [0.0, 1.0]."""
        x1 = max(0.0, min(0.99, self.x))
        y1 = max(0.0, min(0.99, self.y))
        x2 = max(x1 + 0.01, min(1.0, self.x + self.width))
        y2 = max(y1 + 0.01, min(1.0, self.y + self.height))
        return CropRect(x=x1, y=y1, width=x2 - x1, height=y2 - y1)


def get_pdf_pages_meta(pdf_bytes: bytes) -> list[dict[str, float | int]]:
    """Return metadata (index, width_pt, height_pt) for each page in a PDF."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return [
            {
                "page_index": i,
                "width_pt": round(page.rect.width, 2),
                "height_pt": round(page.rect.height, 2),
            }
            for i, page in enumerate(doc)
        ]


def render_page_preview(pdf_bytes: bytes, page_index: int, preview_dpi: int = 150) -> bytes:
    """Render a PDF page to PNG bytes for interactive cropping in the UI."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if page_index < 0 or page_index >= len(doc):
            raise ValueError(f"Index de page invalide : {page_index}")
        page = doc[page_index]
        zoom = preview_dpi / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")


def detect_content_bbox(pdf_bytes: bytes, page_index: int) -> CropRect:
    """Detect the non-white content bounding box on a PDF page."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if page_index < 0 or page_index >= len(doc):
            raise ValueError(f"Index de page invalide : {page_index}")
        page = doc[page_index]
        zoom = 100.0 / 72.0
        pix = page.get_pixmap(
            matrix=fitz.Matrix(zoom, zoom),
            colorspace=fitz.csGRAY,
            alpha=False,
        )
        img = Image.frombytes("L", (pix.width, pix.height), pix.samples)

    # Mask non-white pixels (< 245) to find bounding box
    mask = img.point(lambda p: 255 if p < 245 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return CropRect(0.0, 0.0, 1.0, 1.0)

    left, top, right, bottom = bbox
    w, h = img.size

    # Add 1.5% safety margin around detected content
    pad_x = int(w * 0.015)
    pad_y = int(h * 0.015)

    x1 = max(0, left - pad_x) / w
    y1 = max(0, top - pad_y) / h
    x2 = min(w, right + pad_x) / w
    y2 = min(h, bottom + pad_y) / h

    return CropRect(x=x1, y=y1, width=x2 - x1, height=y2 - y1).clamped()


def render_label_image(
    pdf_bytes: bytes,
    page_index: int,
    crop: CropRect,
    rotation: Literal[0, 90, 180, 270] = 0,
    dpi: Literal[203, 300] = 203,
    threshold: int = 150,
    bw_mode: Literal["threshold", "dither"] = "threshold",
    fit_mode: Literal["contain", "stretch"] = "contain",
    label_width_mm: float = 101.6,
    label_height_mm: float = 152.4,
) -> Image.Image:
    """Crop, rotate, resize to target label dimensions at target DPI, and binarize to 1-bit B&W."""
    c = crop.clamped()
    target_w, target_h = mm_to_px(label_width_mm, label_height_mm, dpi)

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if page_index < 0 or page_index >= len(doc):
            raise ValueError(f"Index de page invalide : {page_index}")
        page = doc[page_index]
        rect = page.rect
        clip = fitz.Rect(
            rect.x0 + c.x * rect.width,
            rect.y0 + c.y * rect.height,
            rect.x0 + (c.x + c.width) * rect.width,
            rect.y0 + (c.y + c.height) * rect.height,
        )
        # Render at high DPI for crisp barcodes before resampling
        zoom = max(dpi, 300) / 72.0
        pix = page.get_pixmap(clip=clip, matrix=fitz.Matrix(zoom, zoom), alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")

    # Apply clockwise rotation
    if rotation in (90, 180, 270):
        img = img.rotate(-rotation, expand=True)

    # Resize to exact thermal label pixel dimensions
    if fit_mode == "stretch":
        canvas = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    else:
        contained = ImageOps.contain(img, (target_w, target_h), method=Image.Resampling.LANCZOS)
        canvas = Image.new("L", (target_w, target_h), color=255)
        offset_x = (target_w - contained.width) // 2
        offset_y = (target_h - contained.height) // 2
        canvas.paste(contained, (offset_x, offset_y))

    # Convert to 1-bit black & white
    if bw_mode == "dither":
        return canvas.convert("1", dither=Image.Dither.FLOYDSTEINBERG)

    # Threshold mode keeps barcode edges razor sharp
    clamped_thresh = max(40, min(220, threshold))
    return canvas.point(lambda p: 255 if p >= clamped_thresh else 0, mode="1")


def image_to_png_bytes(img: Image.Image) -> bytes:
    """Serialize a Pillow Image to PNG bytes."""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def export_label_pdf(
    img_1bit: Image.Image,
    label_width_mm: float = 101.6,
    label_height_mm: float = 152.4,
) -> bytes:
    """Export a 1-bit label image as a single-page PDF with exact target mm dimensions."""
    png_bytes = image_to_png_bytes(img_1bit)
    width_pt = label_width_mm / 25.4 * 72.0
    height_pt = label_height_mm / 25.4 * 72.0
    with fitz.open() as out_doc:
        page = out_doc.new_page(width=width_pt, height=height_pt)
        page.insert_image(page.rect, stream=png_bytes)
        return out_doc.tobytes(deflate=True)
