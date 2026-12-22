#!/usr/bin/env python3
"""Пины-списки для подборок: делегирует в светлый шаблон C (tools/make_pins.py).

Сохраняет совместимость со старым CLI:
  python3 tools/make_pin_list.py --slug <slug>
  python3 tools/make_pin_list.py --slug <slug> --force

Рендерит 2× (2000×3000) → 1200×1800 (4:4:4) по брендбуку GEEKOVSKI
(Sofia Sans Extra Condensed + Golos Text) и вписывает `pin:` во frontmatter.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.make_pins as mp  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()

    f = ROOT / "content" / "posts" / f"{a.slug}.md"
    if not f.exists():
        raise SystemExit(f"нет статьи: {f}")
    meta, body, text = mp.read_post(f)
    items = mp.podbor_items(body)
    if not items:
        raise SystemExit(f"в {a.slug} нет списка (строки - title:) — это не подборка")
    target = pathlib.Path(a.out) if a.out else (mp.IMG / f"{a.slug}-pin.jpg")
    if target.exists() and not a.force:
        if not meta.get("pin") and not a.no_write:
            mp.write_pin(f, text, a.slug)
        print("пин-список уже есть:", target)
        return
    jpg = mp.render(a.slug, meta, body, template="c", out_jpg=target)
    if not a.no_write:
        mp.write_pin(f, text, a.slug)
    print("пин-список [c]:", jpg, jpg.stat().st_size // 1024, "КБ,", len(items), "пунктов")


if __name__ == "__main__":
    main()
