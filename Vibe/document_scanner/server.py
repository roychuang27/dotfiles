#!/usr/bin/env python3
"""FastAPI + Uvicorn server for the dual-stack document scanner."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import onnxruntime as ort
import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from scanner.detect import (
    detect_corners,
    get_detect_device,
    is_docaligner_available,
    load_image_bgr,
    rotate_bgr,
)
from scanner.neural import get_neural_device, is_neural_available, is_neural_loaded
from scanner.pdf_export import images_to_pdf
from scanner.pipeline import ScanOptions, scan_image_bytes

STATIC_DIR = Path(__file__).resolve().parent / "static"
QR_POPUP_SCRIPT = Path(__file__).resolve().parent.parent / "qr_popup.py"

app = FastAPI(title="Document Scanner", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Elapsed-Ms",
        "X-Output-Width",
        "X-Output-Height",
        "X-Stack",
        "X-Steps",
        "X-Detect-Method",
        "X-Corners-Used",
        "X-Page-Count",
    ],
)


def _has_gpu() -> bool:
    providers = set(ort.get_available_providers())
    return bool(providers & {"CUDAExecutionProvider", "ROCMExecutionProvider", "CoreMLExecutionProvider", "DmlExecutionProvider"})


def _parse_bool(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


@app.get("/api/health")
async def health() -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "stacks": {
                "classical": {"available": True, "device": "cpu"},
                "neural": {
                    "available": is_neural_available(),
                    "loaded": is_neural_loaded(),
                    "device": get_neural_device(),
                },
            },
            "detector": {
                "docaligner": is_docaligner_available(),
                "opencv": True,
                "device": get_detect_device(),
            },
            "gpu": _has_gpu(),
            "providers": ort.get_available_providers(),
        }
    )


@app.post("/api/detect")
async def api_detect(
    file: UploadFile = File(...),
    rotation: int = Form(0),
) -> JSONResponse:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")

    t0 = time.perf_counter()
    try:
        img_bgr = load_image_bgr(raw)
        if rotation:
            img_bgr = rotate_bgr(img_bgr, rotation)
        corners, method = detect_corners(img_bgr)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    h, w = img_bgr.shape[:2]
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return JSONResponse(
        {
            "width": w,
            "height": h,
            "corners": corners,
            "method": method,
            "elapsed_ms": round(elapsed_ms, 2),
        }
    )


@app.post("/api/process")
async def api_process(
    file: UploadFile = File(...),
    stack: str = Form("classical"),
    auto_crop: str = Form("true"),
    corners: str | None = Form(None),
    rotation: int = Form(0),
    mode: str = Form("magic"),
    light_balance: float = Form(0.90),
    shadow_strength: float = Form(0.85),
    contrast: float = Form(1.15),
    sharpen: float = Form(0.6),
    dewarp: str = Form("true"),
    unshadow: str = Form("true"),
    flatten_lighting: str = Form("true"),
    deblur: str = Form("bilateral"),
    polish_white: str = Form("true"),
    jpeg_quality: int = Form(92),
) -> Response:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")

    parsed_corners: list[list[float]] | None = None
    if corners is not None and corners.strip():
        try:
            loaded = json.loads(corners)
            if not isinstance(loaded, list) or len(loaded) != 4:
                raise ValueError("corners must be a 4-element list of [x, y]")
            parsed_corners = [[float(pt[0]), float(pt[1])] for pt in loaded]
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid corners JSON: {exc}") from exc

    options = ScanOptions(
        stack=stack,
        auto_crop=_parse_bool(auto_crop),
        corners=parsed_corners,
        rotation=rotation,
        mode=mode,
        light_balance=light_balance,
        shadow_strength=shadow_strength,
        contrast=contrast,
        sharpen=sharpen,
        dewarp=_parse_bool(dewarp),
        unshadow=_parse_bool(unshadow),
        flatten_lighting=_parse_bool(flatten_lighting),
        deblur=deblur,
        polish_white=_parse_bool(polish_white),
        jpeg_quality=jpeg_quality,
    )

    try:
        result = scan_image_bytes(raw, options)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    headers = {
        "X-Elapsed-Ms": f"{result.elapsed_ms:.2f}",
        "X-Output-Width": str(result.width),
        "X-Output-Height": str(result.height),
        "X-Stack": result.stack,
        "X-Steps": ",".join(result.steps),
        "X-Detect-Method": result.detect_method,
        "X-Corners-Used": json.dumps(result.corners_used),
    }
    return Response(content=result.image_bytes, media_type=result.media_type, headers=headers)


@app.post("/api/pdf")
async def api_pdf(
    files: list[UploadFile] = File(...),
    page_size: str = Form("fit"),
    jpeg_quality: int = Form(90),
    filename: str = Form("scanned_document.pdf"),
) -> Response:
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    t0 = time.perf_counter()
    image_bytes_list: list[bytes] = []
    for f in files:
        data = await f.read()
        if data:
            image_bytes_list.append(data)

    if not image_bytes_list:
        raise HTTPException(status_code=400, detail="All uploaded files were empty")

    try:
        pdf_bytes = images_to_pdf(image_bytes_list, page_size=page_size, jpeg_quality=jpeg_quality)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    safe_name = Path(filename).name or "scanned_document.pdf"
    if not safe_name.lower().endswith(".pdf"):
        safe_name = f"{safe_name}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Page-Count": str(len(image_bytes_list)),
            "X-Elapsed-Ms": f"{elapsed_ms:.2f}",
        },
    )


@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    index_file = STATIC_DIR / "index.html"
    if not STATIC_DIR.is_dir() or not index_file.is_file():
        return HTMLResponse(
            "<h2>Document Scanner API is running</h2>"
            "<p>Frontend static bundle is not built yet (<code>static/index.html</code> missing).</p>",
            status_code=200,
        )

    rel = full_path.lstrip("/")
    if rel:
        candidate = (STATIC_DIR / rel).resolve()
        try:
            candidate.relative_to(STATIC_DIR.resolve())
            if candidate.is_file():
                mime, _ = mimetypes.guess_type(str(candidate))
                return FileResponse(candidate, media_type=mime or "application/octet-stream")
        except ValueError:
            pass

    return FileResponse(index_file, media_type="text/html")


def resolve_qr_url(host: str, port: int, lan_ips: list[str]) -> str:
    if host in ("0.0.0.0", "", "::"):
        target_host = lan_ips[0] if lan_ips else "127.0.0.1"
    else:
        target_host = host
    return f"http://{target_host}:{port}"


def launch_qr_popup(url: str) -> subprocess.Popen | None:
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        print("  QR popup: skipped (no Wayland/X11 display detected)", flush=True)
        return None
    if not QR_POPUP_SCRIPT.is_file():
        print(f"  QR popup: skipped ({QR_POPUP_SCRIPT} not found)", file=sys.stderr, flush=True)
        return None
    try:
        python_bin = "/usr/bin/python3" if Path("/usr/bin/python3").is_file() else sys.executable
        proc = subprocess.Popen(
            [python_bin, "-B", str(QR_POPUP_SCRIPT), "--title", "Document Scanner", url],
            start_new_session=False,
        )
        print(f"  QR popup: opened for {url}", flush=True)
        return proc
    except Exception as exc:
        print(f"  QR popup: failed to launch ({exc})", file=sys.stderr, flush=True)
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Document Scanner FastAPI server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8766, help="Port to listen on (default: 8766)")
    parser.add_argument(
        "--no-qr",
        action="store_true",
        help="Do not open the QR code GUI popup on startup",
    )
    args = parser.parse_args()

    lan_ips = get_lan_ips()
    print(f"Document Scanner listening on http://{args.host}:{args.port}", flush=True)
    print(f"  Local:   http://127.0.0.1:{args.port}", flush=True)
    for ip in lan_ips:
        print(f"  Network: http://{ip}:{args.port}", flush=True)
    print(f"  Static:  {STATIC_DIR}", flush=True)
    print(
        f"  Compute: GPU={'CUDA' if _has_gpu() else 'off'} "
        f"(detect={get_detect_device()}, neural={get_neural_device()}, classical=cpu)",
        flush=True,
    )

    qr_proc: subprocess.Popen | None = None
    if not args.no_qr:
        qr_url = resolve_qr_url(args.host, args.port, lan_ips)
        qr_proc = launch_qr_popup(qr_url)

    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    finally:
        if qr_proc is not None and qr_proc.poll() is None:
            qr_proc.terminate()
            try:
                qr_proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                qr_proc.kill()


if __name__ == "__main__":
    main()
