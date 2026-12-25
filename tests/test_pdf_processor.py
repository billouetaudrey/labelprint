"""Tests for PDF rendering, auto-crop bbox detection, rotation, and 10x15 export."""

from __future__ import annotations

import fitz
from PIL import Image

from app.pdf_processor import (
    CropRect,
    detect_content_bbox,
    export_label_pdf,
    get_pdf_pages_meta,
    render_label_image,
    render_page_preview,
)


def _make_sample_a4_pdf(box_rect: tuple[float, float, float, float] = (50, 50, 300, 420)) -> bytes:
    """Create a synthetic A4 PDF with a dark rectangle simulating a shipping label."""
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)  # A4 in pt
        page.draw_rect(fitz.Rect(*box_rect), color=(0, 0, 0), fill=(0, 0, 0))
        return doc.tobytes()


def test_get_pdf_pages_meta_and_preview():
    pdf_bytes = _make_sample_a4_pdf()
    meta = get_pdf_pages_meta(pdf_bytes)
    assert len(meta) == 1
    assert meta[0]["page_index"] == 0
    assert meta[0]["width_pt"] == 595.0
    assert meta[0]["height_pt"] == 842.0

    png_bytes = render_page_preview(pdf_bytes, 0, preview_dpi=100)
    assert png_bytes.startswith(b"\x89PNG")


def test_detect_content_bbox_finds_label_region():
    # Label placed in top-left quadrant of A4
    pdf_bytes = _make_sample_a4_pdf((30, 40, 280, 400))
    bbox = detect_content_bbox(pdf_bytes, 0)
    assert 0.0 <= bbox.x < 0.1
    assert 0.0 <= bbox.y < 0.1
    assert 0.35 < bbox.width < 0.60
    assert 0.35 < bbox.height < 0.55


def test_render_label_image_dimensions_and_modes():
    pdf_bytes = _make_sample_a4_pdf()

    img_203 = render_label_image(
        pdf_bytes=pdf_bytes,
        page_index=0,
        crop=CropRect(0, 0, 1, 1),
        rotation=0,
        dpi=203,
        threshold=150,
        bw_mode="threshold",
        fit_mode="contain",
    )
    assert img_203.size == (812, 1218)
    assert img_203.mode == "1"

    img_300_rot = render_label_image(
        pdf_bytes=pdf_bytes,
        page_index=0,
        crop=CropRect(0, 0, 0.5, 0.5),
        rotation=90,
        dpi=300,
        threshold=150,
        bw_mode="dither",
        fit_mode="stretch",
    )
    assert img_300_rot.size == (1200, 1800)
    assert img_300_rot.mode == "1"


def test_export_label_pdf_10x15():
    img = Image.new("1", (812, 1218), color=255)
    out_pdf = export_label_pdf(img, label_width_mm=100.0, label_height_mm=150.0)
    with fitz.open(stream=out_pdf, filetype="pdf") as doc:
        assert len(doc) == 1
        rect = doc[0].rect
        # 100 x 150 mm -> ~283.46 x 425.20 pt
        assert abs(rect.width - 283.46) < 0.5
        assert abs(rect.height - 425.20) < 0.5


def test_render_label_image_custom_square_100x100mm():
    pdf_bytes = _make_sample_a4_pdf()
    img = render_label_image(
        pdf_bytes=pdf_bytes,
        page_index=0,
        crop=CropRect(0, 0, 1, 1),
        dpi=203,
        label_width_mm=100.0,
        label_height_mm=100.0,
    )
    # 100 / 25.4 * 203 = 799 px
    assert img.size == (799, 799)
    assert img.mode == "1"
