"""Dual-stack (Classical + Neural) document scanning package."""

from scanner.classical import process_classical
from scanner.detect import (
    detect_corners,
    is_docaligner_available,
    load_image_bgr,
    order_corners,
    rotate_bgr,
    warp_perspective,
)
from scanner.neural import is_neural_available, is_neural_loaded, process_neural
from scanner.pdf_export import images_to_pdf
from scanner.pipeline import ScanOptions, ScanResult, scan_image_bytes

__all__ = [
    "ScanOptions",
    "ScanResult",
    "detect_corners",
    "images_to_pdf",
    "is_docaligner_available",
    "is_neural_available",
    "is_neural_loaded",
    "load_image_bgr",
    "order_corners",
    "process_classical",
    "process_neural",
    "rotate_bgr",
    "scan_image_bytes",
    "warp_perspective",
]
