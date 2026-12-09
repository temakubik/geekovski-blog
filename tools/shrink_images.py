#!/usr/bin/env python3
"""Разовая усадка картинок исходников: `static/img` → меньше мегабайт в сборке.

Зачем: вес `docs` напрямую определяет время публикации на ONREZA (215 МБ
доезжали 6+ минут и падали по таймауту). Публикация статьи не должна тащить
полтораста мегабайт картинок заново.

Что делает:
  · ширина больше лимита → уменьшает до лимита (JPEG 1200, WebP 1400);
  · ширина в норме, но файл тяжёлый → перекодирует в целевом качестве;
  · файл уже в норме → не трогает. Поэтому повторный запуск ничего не меняет,
    и сборка остаётся детерминированной.

  python3 tools/shrink_images.py --dry-run      # только посчитать
  python3 tools/shrink_images.py                # сжать static/img на месте
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMG = ROOT / "static" / "img"

JPEG_W, JPEG_Q, JPEG_CAP = 1200, 80, 150 * 1024
WEBP_W, WEBP_Q, WEBP_CAP = 1400, 76, 110 * 1024


def shrink(path: pathlib.Path, dry: bool) -> tuple[int, int]:
    """Возвращает (было, стало) в байтах; (0, 0), если файл не трогали."""
    suffix = path.suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".webp", ".png"):
        return 0, 0
    size = path.stat().st_size
    limit_w = WEBP_W if suffix == ".webp" else JPEG_W
    cap = WEBP_CAP if suffix == ".webp" else JPEG_CAP
    try:
        from PIL import Image
    except Exception:
        print("нет Pillow — нечего делать", file=sys.stderr)
        return 0, 0
    try:
        with Image.open(path) as im:
            width, height = im.size
            if width <= limit_w and size <= cap:
                return 0, 0
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            if width > limit_w:
                resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
                im = im.resize((limit_w, max(1, round(height * limit_w / width))), resample)
            if dry:
                return size, int(size * 0.6)
            tmp = path.with_suffix(path.suffix + ".tmp")
            if suffix == ".webp":
                im.save(tmp, "WEBP", quality=WEBP_Q, method=6)
            elif suffix == ".png":
                im.save(tmp, "PNG", optimize=True)
            else:
                im.save(tmp, "JPEG", quality=JPEG_Q, optimize=True, progressive=True)
        new = tmp.stat().st_size
        if new < size * 0.95:
            tmp.replace(path)
            return size, new
        tmp.unlink(missing_ok=True)
        return 0, 0
    except Exception as exc:
        print("  пропуск %s: %s" % (path.name, exc), file=sys.stderr)
        return 0, 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Ужать картинки в static/img")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dir", default=str(IMG))
    a = ap.parse_args()
    base = pathlib.Path(a.dir)
    if not base.exists():
        raise SystemExit("нет каталога %s" % base)
    before = after = touched = 0
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        b, n = shrink(path, a.dry_run)
        if b:
            touched += 1
            before += b
            after += n
    print("%s: %d файлов, %.1f МБ → %.1f МБ (минус %.1f МБ)"
          % ("план" if a.dry_run else "готово", touched,
             before / 1048576, after / 1048576, (before - after) / 1048576))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
