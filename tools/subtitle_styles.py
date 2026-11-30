#!/usr/bin/env python3
"""Три варианта фирменных субтитров для ВК-видео — сравнение на одном кадре.

    python3 tools/subtitle_styles.py --img static/img/arkheron-cover.jpg --out /tmp/subs

Шрифты берутся из бренда сайта (static/fonts): RG Spacious и Medeo Sans.
Arial остаётся только как аварийный запас.
"""
from __future__ import annotations

import argparse
import pathlib

from PIL import Image, ImageDraw, ImageFont

LANCZOS = getattr(Image, "Resampling", Image).LANCZOS

ROOT = pathlib.Path(__file__).resolve().parents[1]
FONTS = ROOT / "static" / "fonts"
W, H = 1080, 1920
BG = (10, 12, 15)
ACCENT = (33, 79, 189)    # #214FBD — акцент блога (брендбук, п.2)
INK_BG = (18, 27, 44)     # #121B2C — тёмная плашка
SOFIA = "SofiaSansExtraCondensed-Variable.woff2"
PIXEL = pathlib.Path("/Users/user/Library/Fonts/baltica-pixel-13_regular.otf")
WHITE = (255, 255, 255)
MUTED = (150, 158, 172)


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    if str(name).endswith(".otf"):
        if not pathlib.Path(name).exists():          # шрифт не установлен — берём брендовый
            return ImageFont.truetype(str(FONTS / SOFIA), size)
        return ImageFont.truetype(str(name), size)
    return ImageFont.truetype(str(FONTS / name), size)


def base(img_path: pathlib.Path) -> Image.Image:
    src = Image.open(img_path).convert("RGB")
    scale = max(W / src.width, H / src.height)
    src = src.resize((int(src.width * scale), int(src.height * scale)), LANCZOS)
    left, top = (src.width - W) // 2, min(int((src.height - H) * 0.35), src.height - H)
    frame = src.crop((left, top, left + W, top + H))
    return Image.blend(frame, Image.new("RGB", (W, H), BG), 0.55)


def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        probe = (cur + " " + w).strip()
        if d.textlength(probe, font=f) <= width:
            cur = probe
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def style_a(img):
    """Брендовая плашка: Medeo Sans капителью на акцентном поле, как метки на сайте."""
    d = ImageDraw.Draw(img)
    f = font("medeo-sans.woff2", 46)
    lines = wrap(d, "ГЕРОЯ СОБИРАЮТ ИЗ ЧЕТЫРЁХ ПРЕДМЕТОВ", f, W - 200)
    y = H - 520
    for line in lines:
        tw = d.textlength(line, font=f)
        d.rectangle([64, y - 18, 64 + tw + 56, y + 76], fill=ACCENT)
        d.text((92, y), line, font=f, fill=BG)
        y += 108
    return img


def style_b(img):
    """Редакционный (брендбук, п.4): Sofia Sans Extra Condensed курсивом, белым на
    тёмной плашке, акцентная черта #214FBD слева, компактная межстрочка 0.95."""
    d = ImageDraw.Draw(img)
    size, gap = 96, 91
    f = font(SOFIA, size)
    text = "Героя собирают из четырёх предметов"
    lines = wrap(d, text, f, W - 260)
    block = gap * len(lines)
    top = H - 480 - block
    pad = 34
    d.rectangle([48, top - pad, W - 48, top + block + pad - 14], fill=INK_BG)
    d.rectangle([72, top - pad, 84, top + block + pad - 14], fill=ACCENT)
    y = top
    for line in lines:
        d.text((124, y), line, font=f, fill=WHITE)
        y += gap
    return img


def style_c(img):
    """Хайтек-плашка: RG Spacious капителью, тёмное поле с акцентной рамкой снизу."""
    d = ImageDraw.Draw(img)
    f = font("RG-SpaciousBlackItalic.ttf", 62)
    lines = wrap(d, "ГЕРОЯ СОБИРАЮТ ИЗ ЧЕТЫРЁХ ПРЕДМЕТОВ", f, W - 220)
    box_h = len(lines) * 84 + 72
    top = H - 360 - box_h
    d.rectangle([64, top, W - 64, top + box_h], fill=(8, 10, 13))
    d.rectangle([64, top + box_h - 10, W - 64, top + box_h], fill=ACCENT)
    y = top + 36
    for line in lines:
        d.text((96, y), line, font=f, fill=WHITE)
        y += 84
    return img


def style_d(img):
    """Пиксельный: Baltica Pixel 13 — «ретро-экран», под темы старых консолей."""
    d = ImageDraw.Draw(img)
    size, gap = 78, 96
    f = font(PIXEL, size)
    lines = wrap(d, "ГЕРОЯ СОБИРАЮТ ИЗ ЧЕТЫРЁХ ПРЕДМЕТОВ", f, W - 260)
    block = gap * len(lines)
    top = H - 480 - block
    pad = 30
    d.rectangle([48, top - pad, W - 48, top + block + pad - 14], fill=INK_BG)
    d.rectangle([72, top - pad, 84, top + block + pad - 14], fill=ACCENT)
    y = top
    for line in lines:
        d.text((124, y), line, font=f, fill=WHITE)
        y += gap
    return img


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--img", required=True)
    ap.add_argument("--out", default="/tmp/subs")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    src = pathlib.Path(a.img)
    for name, fn in (("a", style_a), ("b", style_b), ("c", style_c), ("d", style_d)):
        img = fn(base(src))
        p = out / ("subs-%s.jpg" % name)
        img.save(p, quality=92)
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
