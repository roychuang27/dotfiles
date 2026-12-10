#!/usr/bin/env python3
"""CLI for the dual-stack document scanner."""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

from scanner.pdf_export import images_to_pdf
from scanner.pipeline import ScanOptions, scan_image_bytes

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".bmp", ".tif", ".tiff"}


def _natural_key(path: Path) -> list[int | str]:
    parts = re.split(r"(\d+)", path.name.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def _collect_inputs(inputs: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in inputs:
        p = Path(raw)
        if p.is_dir():
            dir_files = [
                child
                for child in p.iterdir()
                if child.is_file() and child.suffix.lower() in IMAGE_EXTENSIONS
            ]
            files.extend(sorted(dir_files, key=_natural_key))
        elif p.is_file():
            files.append(p)
        else:
            raise FileNotFoundError(f"Input path not found: {raw}")
    return files


def _format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Dual-stack document scanner CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    scan_p = sub.add_parser("scan", help="Scan document images into a multi-page PDF")
    scan_p.add_argument("inputs", nargs="+", help="Input image files or directories")
    scan_p.add_argument("-o", "--output", default="output.pdf", help="Output PDF path (default: output.pdf)")
    scan_p.add_argument("--stack", choices=["classical", "neural"], default="classical")
    scan_p.add_argument("--mode", choices=["magic", "grayscale", "bw", "raw"], default="magic")
    scan_p.add_argument("--no-crop", action="store_true", help="Disable automatic document cropping")
    scan_p.add_argument("--no-dewarp", action="store_true", help="Disable neural UVDoc dewarping")
    scan_p.add_argument("--no-unshadow", action="store_true", help="Disable neural GCDRNet unshadowing")
    scan_p.add_argument("--deblur", choices=["none", "bilateral", "nafdpm"], default="bilateral")
    scan_p.add_argument("--page-size", choices=["fit", "a4", "letter"], default="fit")
    scan_p.add_argument("--quality", type=int, default=90, help="JPEG quality (1-99, >=100 for lossless)")
    scan_p.add_argument("--save-images", type=Path, default=None, help="Optional directory to save processed pages")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command != "scan":
        parser.print_help()
        return 1

    try:
        files = _collect_inputs(args.inputs)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not files:
        print("Error: no matching image files found.", file=sys.stderr)
        return 1

    if args.save_images is not None:
        args.save_images.mkdir(parents=True, exist_ok=True)

    options = ScanOptions(
        stack=args.stack,
        auto_crop=not args.no_crop,
        mode=args.mode,
        dewarp=not args.no_dewarp,
        unshadow=not args.no_unshadow,
        deblur=args.deblur,
        jpeg_quality=args.quality,
    )

    total_t0 = time.perf_counter()
    processed_pages: list[bytes] = []

    for idx, path in enumerate(files, start=1):
        raw_bytes = path.read_bytes()
        result = scan_image_bytes(raw_bytes, options)
        processed_pages.append(result.image_bytes)

        if args.save_images is not None:
            ext = ".png" if result.media_type == "image/png" else ".jpg"
            out_img = args.save_images / f"{idx:03d}_{path.stem}{ext}"
            out_img.write_bytes(result.image_bytes)

        steps_str = ", ".join(result.steps) if result.steps else "none"
        print(
            f"[{idx}/{len(files)}] {path.name}: {result.width}x{result.height} "
            f"| detect={result.detect_method} | steps=[{steps_str}] | {result.elapsed_ms:.1f} ms"
        )

    pdf_t0 = time.perf_counter()
    pdf_bytes = images_to_pdf(processed_pages, page_size=args.page_size, jpeg_quality=args.quality)
    pdf_ms = (time.perf_counter() - pdf_t0) * 1000.0

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(pdf_bytes)

    total_ms = (time.perf_counter() - total_t0) * 1000.0
    print(
        f"Saved {out_path} ({len(processed_pages)} pages, {_format_bytes(len(pdf_bytes))}, "
        f"pdf={pdf_ms:.1f} ms, total={total_ms:.1f} ms)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
