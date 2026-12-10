#!/usr/bin/env python3
"""Clip Drop — Mobile/Web image crop, rotate & compress to Linux clipboard server."""

import argparse
import io
import ipaddress
import json
import mimetypes
import os
import shutil
import socket
import subprocess
import sys
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None

STATIC_DIR = Path(__file__).resolve().parent / "static"
QR_POPUP_SCRIPT = Path(__file__).resolve().parent.parent / "qr_popup.py"
READ_CHUNK_SIZE = 64 * 1024  # 64 KB chunks for progress/timing


def format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def timestamp() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def log(msg: str, *, err: bool = False):
    stream = sys.stderr if err else sys.stdout
    print(f"[{timestamp()}] {msg}", file=stream, flush=True)


def detect_converter() -> str:
    if PILImage is not None:
        return "pillow"
    if shutil.which("magick"):
        return "magick"
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    return "none"


def detect_clipboard_backend() -> str:
    if shutil.which("wl-copy"):
        return "wl-copy"
    if shutil.which("xclip"):
        return "xclip"
    return "none"


def to_png(raw: bytes, *, optimize_png: bool = False) -> tuple[bytes, str, bool, tuple[int, int] | None]:
    """Convert raw image bytes to PNG (and optionally optimize).

    Returns: (png_bytes, converter_name, was_converted_or_optimized, (width, height) | None)
    """
    is_png = raw.startswith(b"\x89PNG\r\n\x1a\n")
    dims: tuple[int, int] | None = None

    if PILImage is not None:
        with PILImage.open(io.BytesIO(raw)) as im:
            dims = im.size
            if is_png and not optimize_png:
                return raw, "passthrough", False, dims
            buf = io.BytesIO()
            im.save(buf, format="PNG", optimize=optimize_png, compress_level=9 if optimize_png else 1)
            out = buf.getvalue()
            if is_png and len(out) >= len(raw):
                return raw, "pillow(noop)", False, dims
            return out, "pillow", True, dims

    if is_png and not optimize_png:
        return raw, "passthrough", False, dims

    if shutil.which("magick"):
        cmd = ["magick", "-"]
        if optimize_png:
            cmd.extend(["-strip", "-define", "png:compression-level=9"])
        cmd.append("png:-")
        out = subprocess.run(cmd, input=raw, stdout=subprocess.PIPE, check=True).stdout
        if is_png and len(out) >= len(raw):
            return raw, "magick(noop)", False, dims
        return out, "magick", True, dims

    if shutil.which("ffmpeg"):
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-i", "pipe:0", "-f", "image2pipe", "-vcodec", "png", "pipe:1",
        ]
        out = subprocess.run(cmd, input=raw, stdout=subprocess.PIPE, check=True).stdout
        return out, "ffmpeg", True, dims

    if is_png:
        return raw, "passthrough", False, dims
    raise RuntimeError("Install Pillow, imagemagick, or ffmpeg to convert images to PNG")


def copy_png_to_clipboard(png_data: bytes) -> str:
    if shutil.which("wl-copy"):
        subprocess.run(["wl-copy", "--type", "image/png"], input=png_data, check=True, timeout=15)
        return "wl-copy"
    if shutil.which("xclip"):
        subprocess.run(
            ["xclip", "-selection", "clipboard", "-t", "image/png", "-i"],
            input=png_data,
            check=True,
            timeout=15,
        )
        return "xclip"
    raise RuntimeError("Install wl-copy (Wayland) or xclip (X11) for clipboard support")


_VIRTUAL_IFACE_PREFIXES = (
    "docker",
    "br-",
    "virbr",
    "veth",
    "waydroid",
    "lxc",
    "lxd",
    "podman",
    "cni",
    "flannel",
    "kube",
    "vboxnet",
    "vmnet",
    "tun",
    "tap",
    "wg",
    "tailscale",
    "zt",
    "utun",
    "cloudflare",
    "warp",
)


def _is_virtual_or_tunnel_iface(ifname: str, flags: set[str]) -> bool:
    if flags & {"POINTOPOINT", "NOARP", "LOOPBACK"}:
        return True
    return ifname.lower().startswith(_VIRTUAL_IFACE_PREFIXES)


def _get_linux_lan_ips() -> list[str]:
    if not shutil.which("ip"):
        return []

    default_routes: list[tuple[int, str, str | None]] = []
    try:
        route_out = subprocess.run(
            ["ip", "-j", "-4", "route", "show", "table", "main"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            check=True,
            timeout=2,
        ).stdout
        for route in json.loads(route_out or "[]"):
            if route.get("dst") == "default" and route.get("dev"):
                metric = int(route.get("metric", 0))
                default_routes.append((metric, route["dev"], route.get("prefsrc")))
        default_routes.sort(key=lambda r: r[0])
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        pass

    default_dev_order = {dev: idx for idx, (_, dev, _) in enumerate(default_routes)}
    default_prefsrcs = [src for _, _, src in default_routes if src]

    candidates: list[tuple[tuple[int, int, int, int], str]] = []
    try:
        addr_out = subprocess.run(
            ["ip", "-j", "-4", "addr", "show", "up", "scope", "global"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            check=True,
            timeout=2,
        ).stdout
        for iface in json.loads(addr_out or "[]"):
            ifname = iface.get("ifname", "")
            flags = set(iface.get("flags", []))
            if _is_virtual_or_tunnel_iface(ifname, flags):
                continue
            operstate = iface.get("operstate", "")
            for addr in iface.get("addr_info", []):
                if addr.get("family") != "inet":
                    continue
                local = addr.get("local")
                prefixlen = addr.get("prefixlen", 32)
                if not local or prefixlen >= 32:
                    continue
                try:
                    ip_obj = ipaddress.IPv4Address(local)
                except ValueError:
                    continue
                if ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
                    continue
                priority = (
                    0 if local in default_prefsrcs else 1,
                    default_dev_order.get(ifname, 999),
                    0 if operstate == "UP" else 1,
                    0 if ip_obj.is_private else 1,
                )
                candidates.append((priority, local))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return []

    candidates.sort(key=lambda item: item[0])
    ips: list[str] = []
    for _, ip in candidates:
        if ip not in ips:
            ips.append(ip)
    return ips


def get_lan_ips() -> list[str]:
    ips = _get_linux_lan_ips()
    if ips:
        return ips
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    verbose = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, TimeoutError, socket.timeout)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    rbufsize = 256 * 1024
    timeout = 30

    def log_message(self, format, *args):
        if getattr(self.server, "verbose", True):
            log(f"HTTP {self.client_address[0]} - {format % args}")

    def _send_bytes(self, status: int, data: bytes, content_type: str, cache: str = "no-cache"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("Connection", "close" if self.close_connection else "keep-alive")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, payload: dict):
        data = json.dumps(payload).encode("utf-8")
        self._send_bytes(status, data, "application/json; charset=utf-8")

    def _read_body_chunked(self, length: int, client_ip: str) -> bytes:
        buf = bytearray()
        remaining = length
        last_pct_logged = -1
        while remaining > 0:
            chunk = self.rfile.read(min(READ_CHUNK_SIZE, remaining))
            if not chunk:
                break
            buf.extend(chunk)
            remaining -= len(chunk)
            if length >= 512 * 1024:
                pct = int((len(buf) / length) * 100)
                bucket = (pct // 25) * 25
                if bucket > last_pct_logged and bucket in (25, 50, 75, 100):
                    last_pct_logged = bucket
                    log(
                        f"  recv {client_ip}: {format_bytes(len(buf))} / {format_bytes(length)} ({pct}%)"
                    )
        return bytes(buf)

    def do_GET(self):
        parsed = urlparse(self.path)
        req_path = parsed.path

        if req_path == "/favicon.ico":
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            return

        if req_path == "/health":
            self._send_json(200, {
                "status": "ok",
                "converter": detect_converter(),
                "clipboard": detect_clipboard_backend(),
            })
            return

        if req_path == "/":
            rel = "index.html"
        else:
            rel = req_path.lstrip("/")

        target = (STATIC_DIR / rel).resolve()
        if not target.is_relative_to(STATIC_DIR) or not target.is_file():
            self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
            return

        mime, _ = mimetypes.guess_type(str(target))
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime = f"{mime}; charset=utf-8"

        self._send_bytes(200, target.read_bytes(), mime)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in ("/", "/upload"):
            self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
            return

        t_start = time.perf_counter()
        client_ip = self.client_address[0]
        content_type = self.headers.get("Content-Type", "application/octet-stream")
        orig_size_hdr = self.headers.get("X-Original-Size")
        dims_hdr = self.headers.get("X-Output-Dimensions")
        compress_hdr = self.headers.get("X-Compress-Summary")
        optimize_png = self.headers.get("X-Optimize-Png", "").lower() in ("1", "true", "yes")
        accepts_json = "application/json" in self.headers.get("Accept", "")

        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0:
                log(f"POST {parsed.path} from {client_ip}: empty request body", err=True)
                self._send_bytes(400, b"Empty request body", "text/plain; charset=utf-8")
                return

            meta_parts = [f"type={content_type}", f"size={format_bytes(length)}"]
            if dims_hdr:
                meta_parts.append(f"dims={dims_hdr}")
            if compress_hdr:
                meta_parts.append(f"compress={compress_hdr}")
            if orig_size_hdr and orig_size_hdr.isdigit():
                meta_parts.append(f"source={format_bytes(int(orig_size_hdr))}")
            log(f"POST {parsed.path} from {client_ip} ({', '.join(meta_parts)})")

            t_read0 = time.perf_counter()
            raw = self._read_body_chunked(length, client_ip)
            read_ms = (time.perf_counter() - t_read0) * 1000.0
            if len(raw) != length:
                log(
                    f"  warning: expected {length} bytes, received {len(raw)} bytes",
                    err=True,
                )

            t_conv0 = time.perf_counter()
            png_data, converter, converted, dims = to_png(raw, optimize_png=optimize_png)
            convert_ms = (time.perf_counter() - t_conv0) * 1000.0

            t_copy0 = time.perf_counter()
            backend = copy_png_to_clipboard(png_data)
            copy_ms = (time.perf_counter() - t_copy0) * 1000.0

            total_ms = (time.perf_counter() - t_start) * 1000.0
            read_speed_mbps = (len(raw) / (1024 * 1024)) / max(read_ms / 1000.0, 1e-6)
            dim_str = f"{dims[0]}x{dims[1]}" if dims else (dims_hdr or "unknown")

            log(
                f"  done: dims={dim_str} | recv={format_bytes(len(raw))} ({read_ms:.1f} ms, {read_speed_mbps:.1f} MB/s) "
                f"| png={format_bytes(len(png_data))} [{converter}, {convert_ms:.1f} ms] "
                f"| clipboard={backend} ({copy_ms:.1f} ms) | total={total_ms:.1f} ms"
            )

            summary = (
                f"Copied to Linux clipboard! ({format_bytes(len(png_data))} PNG, "
                f"{dim_str}, via {backend} in {total_ms:.0f} ms)"
            )
            if accepts_json:
                self._send_json(200, {
                    "ok": True,
                    "message": summary,
                    "received_bytes": len(raw),
                    "png_bytes": len(png_data),
                    "dimensions": dim_str,
                    "converter": converter,
                    "converted": converted,
                    "clipboard_backend": backend,
                    "read_ms": round(read_ms, 1),
                    "convert_ms": round(convert_ms, 1),
                    "copy_ms": round(copy_ms, 1),
                    "total_ms": round(total_ms, 1),
                })
            else:
                self._send_bytes(200, summary.encode("utf-8"), "text/plain; charset=utf-8")
        except Exception as exc:
            log(f"POST error from {client_ip}: {exc}", err=True)
            if getattr(self.server, "verbose", True):
                traceback.print_exc(file=sys.stderr)
            if accepts_json:
                self._send_json(500, {"ok": False, "error": str(exc)})
            else:
                msg = f"Error: {exc}".encode("utf-8")
                self._send_bytes(500, msg, "text/plain; charset=utf-8")


def resolve_qr_url(host: str, port: int, lan_ips: list[str]) -> str:
    if host in ("0.0.0.0", "", "::"):
        target_host = lan_ips[0] if lan_ips else "127.0.0.1"
    else:
        target_host = host
    return f"http://{target_host}:{port}"


def launch_qr_popup(url: str) -> subprocess.Popen | None:
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        log("  QR popup:  skipped (no Wayland/X11 display detected)")
        return None
    if not QR_POPUP_SCRIPT.is_file():
        log(f"  QR popup:  skipped ({QR_POPUP_SCRIPT} not found)", err=True)
        return None
    try:
        python_bin = "/usr/bin/python3" if Path("/usr/bin/python3").is_file() else sys.executable
        proc = subprocess.Popen(
            [python_bin, "-B", str(QR_POPUP_SCRIPT), "--title", "Clip Drop", url],
            start_new_session=False,
        )
        log(f"  QR popup:  opened for {url}")
        return proc
    except Exception as exc:
        log(f"  QR popup:  failed to launch ({exc})", err=True)
        return None


def main():
    parser = argparse.ArgumentParser(
        description="Clip Drop — WebUI image crop/rotate/compress to Linux clipboard"
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765)")
    parser.add_argument("-q", "--quiet", action="store_true", help="Reduce HTTP request logging")
    parser.add_argument(
        "--no-qr",
        action="store_true",
        help="Do not open the QR code GUI popup on startup",
    )
    args = parser.parse_args()

    if not (STATIC_DIR / "index.html").is_file():
        log(f"Error: static assets not found in {STATIC_DIR}", err=True)
        sys.exit(1)

    lan_ips = get_lan_ips()
    log(f"Clip Drop listening on http://{args.host}:{args.port}")
    log(f"  Local:     http://127.0.0.1:{args.port}")
    for ip in lan_ips:
        log(f"  Network:   http://{ip}:{args.port}")
    log(f"  Static:    {STATIC_DIR}")
    log(f"  Converter: {detect_converter()} | Clipboard: {detect_clipboard_backend()}")

    server = QuietThreadingHTTPServer((args.host, args.port), Handler)
    server.verbose = not args.quiet

    qr_proc: subprocess.Popen | None = None
    if not args.no_qr:
        qr_url = resolve_qr_url(args.host, args.port, lan_ips)
        qr_proc = launch_qr_popup(qr_url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("Shutting down.")
    finally:
        server.server_close()
        if qr_proc is not None and qr_proc.poll() is None:
            qr_proc.terminate()
            try:
                qr_proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                qr_proc.kill()


if __name__ == "__main__":
    main()
