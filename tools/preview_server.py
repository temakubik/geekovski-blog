#!/usr/bin/env python3
"""Локальный сервер сборки с поддержкой edge-ресайза картинок.

Зачем: в разметке srcset ведёт на `/_onreza/image?url=…&w=…&q=…` — этот
endpoint делает платформа на своём edge. На localhost его нет, поэтому
`python3 -m http.server` из docs/ показывает битые картинки. Здесь тот же
путь реализован через Pillow, чтобы превью совпадало с продом.

    python3 tools/preview_server.py            # http://127.0.0.1:8770/
    python3 tools/preview_server.py --port 9000

Повторяет поведение платформы: ширина нормализуется вверх по её лестнице,
по умолчанию WebP, результат кэшируется в памяти процесса.
"""
import argparse
import io
import os
import socketserver
import urllib.parse
import http.server

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
SERVE_ROOT = ROOT  # переопределяется --root (нужно для замеров «до/после»)

# Лестница ширины ONREZA: запрос нормализуется вверх до ближайшей ступени.
LADDER = (16, 32, 48, 64, 96, 128, 160, 192, 256, 320, 384, 512, 640,
          768, 832, 1024, 1152, 1280, 1536, 1920, 2048, 2560, 3072, 3840, 4096)
QUALITY = (50, 65, 75, 85, 95)

_cache = {}
FONT_DELAY = 0.0  # секунды; >0 — искусственная задержка шрифтов для замеров CLS


def _normalize_width(w):
    for step in LADDER:
        if step >= w:
            return step
    return 4096


def _normalize_quality(q):
    return min(QUALITY, key=lambda s: abs(s - q))


class Handler(http.server.SimpleHTTPRequestHandler):
    # HTTP/1.1 + keep-alive: иначе Chrome открывает по соединению на файл,
    # браузерный лимит в 6 соединений на host искажает замеры Lighthouse.
    protocol_version = "HTTP/1.1"

    extensions_map = dict(
        http.server.SimpleHTTPRequestHandler.extensions_map,
        **{".webp": "image/webp", ".avif": "image/avif", ".woff2": "font/woff2",
           ".svg": "image/svg+xml", ".json": "application/json"},
    )

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=SERVE_ROOT, **kw)

    def log_message(self, format, *args):
        if "/_onreza/image" in self.path:
            return
        super().log_message(format, *args)

    def do_GET(self):
        if self.path.startswith("/_onreza/image"):
            return self._image()
        if FONT_DELAY and "/fonts/" in self.path:
            import time
            time.sleep(FONT_DELAY)
        return super().do_GET()

    def do_HEAD(self):
        if self.path.startswith("/_onreza/image"):
            return self._image(head=True)
        return super().do_HEAD()

    def _image(self, head=False):
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        src = (qs.get("url") or [""])[0]
        if not src.startswith("/"):
            self.send_error(400, "url param required")
            return
        width = _normalize_width(int((qs.get("w") or ["1280"])[0]))
        quality = _normalize_quality(int((qs.get("q") or ["75"])[0]))
        fmt = (qs.get("f") or ["webp"])[0]
        key = (src, width, quality, fmt)
        body = _cache.get(key)
        if body is None:
            path = os.path.normpath(os.path.join(SERVE_ROOT, src.lstrip("/")))
            if not path.startswith(SERVE_ROOT) or not os.path.isfile(path):
                self.send_error(404, "source not found")
                return
            try:
                from PIL import Image
            except Exception:
                self.send_error(501, "Pillow not installed: pip3 install pillow")
                return
            with Image.open(path) as im:
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGB")
                if im.width > width:
                    ratio = width / float(im.width)
                    resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
                    im = im.resize((width, max(1, round(im.height * ratio))), resample)
                buf = io.BytesIO()
                if fmt == "avif":
                    im.save(buf, "AVIF", quality=quality)
                    ctype = "image/avif"
                else:
                    im.save(buf, "WEBP", quality=quality, method=4)
                    ctype = "image/webp"
            body = buf.getvalue()
            _cache[key] = body
        else:
            ctype = "image/avif" if fmt == "avif" else "image/webp"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        self.end_headers()
        if not head:
            self.wfile.write(body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--font-delay", type=float, default=0.0,
                    help="задержка шрифтов в секундах — только для замеров CLS")
    ap.add_argument("--root", default=None, help="каталог сборки (по умолчанию ./docs)")
    args = ap.parse_args()
    global FONT_DELAY, SERVE_ROOT
    FONT_DELAY = args.font_delay
    if args.root:
        SERVE_ROOT = os.path.abspath(args.root)
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((args.bind, args.port), Handler) as httpd:
        print("GEEKOVSKI preview: http://%s:%d/  (из %s)" % (args.bind, args.port, SERVE_ROOT))
        httpd.serve_forever()


if __name__ == "__main__":
    main()
