"""Multi-page PDF export using img2pdf."""

from __future__ import annotations

import io

import img2pdf
from PIL import Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass

VALID_PAGE_SIZES = {"fit", "a4", "letter"}


def _prepare_image_bytes(raw: bytes, jpeg_quality: int) -> bytes:
    """Normalize image bytes for img2pdf (lossless PNG if quality >= 100, else 300 DPI RGB JPEG)."""
    if jpeg_quality >= 100:
        if raw.startswith(b"\x89PNG\r\n\x1a\n") or raw.startswith(b"\xff\xd8\xff"):
            return raw
        with Image.open(io.BytesIO(raw)) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="PNG", dpi=(300, 300))
            return buf.getvalue()

    quality = max(1, min(99, int(jpeg_quality)))
    with Image.open(io.BytesIO(raw)) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA"):
            rgba = im.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, (255, 255, 255))
            rgb.paste(rgba, mask=rgba.split()[3])
        elif im.mode != "RGB":
            rgb = im.convert("RGB")
        else:
            rgb = im
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=quality, subsampling=0, dpi=(300, 300), optimize=True)
        return buf.getvalue()


def images_to_pdf(
    image_bytes_list: list[bytes],
    *,
    page_size: str = "fit",
    jpeg_quality: int = 90,
) -> bytes:
    """Convert a list of image byte buffers into a single PDF document."""
    if not image_bytes_list:
        raise ValueError("image_bytes_list must contain at least one image")
    if page_size not in VALID_PAGE_SIZES:
        raise ValueError(f"Invalid page_size {page_size!r}; expected one of {sorted(VALID_PAGE_SIZES)}")

    prepared = [_prepare_image_bytes(raw, jpeg_quality) for raw in image_bytes_list]

    if page_size == "fit":
        layout_fun = img2pdf.get_fixed_dpi_layout_fun((300, 300))
    elif page_size == "a4":
        layout_fun = img2pdf.get_layout_fun(
            (img2pdf.mm_to_pt(210), img2pdf.mm_to_pt(297)), auto_orient=True
        )
    else:  # letter
        layout_fun = img2pdf.get_layout_fun(
            (img2pdf.in_to_pt(8.5), img2pdf.in_to_pt(11.0)), auto_orient=True
        )

    return img2pdf.convert(prepared, layout_fun=layout_fun)
