#!/usr/bin/env python3
"""Генератор подборок: собирает content/posts/<slug>.md из data-описания.

Зачем: подборка — это не «напиши текст», а точный список с мета-полями
(rank, meta, why, slug), которые рендер превращает в нумерованные карточки,
а make_pin_list.py — в вертикальный пин. Этот скрипт пишет данные в одном
месте, чтобы не копипастить формат руками и не ошибиться в отступах.

  python3 tools/podbor_build.py specs/01-inogda.md
  python3 tools/podbor_build.py specs/*.md

Описание подборки (spec) — обычный markdown-подобный текст:

  slug: luchshie-igry-2026
  title: Лучшие игры 2026 года: 10 тайтлов, которые стоит пройти
  category: pc
  date: 2026-12-15 10:00
  cover: /assets/img/xxx.jpg
  pin: /assets/img/luchshie-igry-2026-pin.jpg
  summary: ...
  tldr: факт | факт | факт
  sources: Издание — метка | https://...; ...
  ---
  why_not: (необязательный) общий абзац после списка
  - title: Название
    meta: Год · платформа · жанр
    why: почему
    slug: inner-slug (необязательно: ссылка на свой тайтл/статью)
    url: https://...  (необязательно: внешняя ссылка)

Скрипт дописывает `podbor: true`, `kind: post`, `author: hermes`.
Повторный запуск перезаписывает файл — правки делай в spec, а не в .md.
"""
import argparse
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "content" / "posts"
FIELDS = ("slug", "title", "category", "date", "cover", "pin", "summary", "tldr",
          "sources", "credit", "seo_title", "updated")


def parse(spec_text):
    if spec_text.startswith("---"):
        spec_text = spec_text.split("---", 1)[1]
    head, _, body = spec_text.partition("\n---\n")
    if not _:
        head, _, body = spec_text.partition("---\n")
    fm = {}
    for line in head.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.+)$", line.strip())
        if m and m.group(1) in FIELDS:
            fm[m.group(1)] = m.group(2).strip()
    items = []
    cur = None
    note = []
    for raw in body.splitlines():
        s = raw.strip()
        if not s:
            continue
        m = re.match(r"^- title:\s*(.+)$", s)
        if m:
            cur = {"title": m.group(1).strip(), "meta": "", "why": "", "slug": "", "url": "", "ru": ""}
            items.append(cur)
            continue
        m = re.match(r"^(meta|why|slug|url|note|ru):\s*(.+)$", s)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2).strip()
            continue
        if cur is None:
            note.append(s)
    return fm, items, " ".join(note)


def emit(fm, items, note):
    if fm.get("category") == "podborki":
        raise SystemExit("category: podborki не нужна — подборка имеет рубрику по теме")
    for key in ("slug", "title", "category", "date", "cover", "pin", "summary"):
        if not fm.get(key):
            raise SystemExit("в spec нет поля %s" % key)
    out = ["---"]
    order = ["title", "seo_title", "date", "category", "author", "podbor", "kind",
             "summary", "tldr", "cover", "pin", "credit", "sources"]
    vals = dict(fm)
    vals.setdefault("author", "hermes")
    vals["podbor"] = "true"
    vals["kind"] = "post"
    for key in order:
        if vals.get(key):
            out.append("%s: %s" % (key, vals[key]))
    out.append("---")
    out.append("")
    for it in items:
        out.append("- title: %s" % it["title"])
        if it.get("ru"):
            out.append("  ru: %s" % it["ru"])
        if it.get("meta"):
            out.append("  meta: %s" % it["meta"])
        if it.get("why"):
            out.append("  why: %s" % it["why"])
        if it.get("slug"):
            out.append("  slug: %s" % it["slug"])
        if it.get("url"):
            out.append("  url: %s" % it["url"])
    if note:
        out.append("")
        out.append(note)
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    for spec in a.specs:
        text = pathlib.Path(spec).read_text(encoding="utf-8")
        fm, items, note = parse(text)
        if len(items) < 5:
            raise SystemExit("%s: в подборке %d пунктов — мало, нужно 5+" % (spec, len(items)))
        doc = emit(fm, items, note)
        slug = fm["slug"]
        target = OUT / (slug + ".md")
        if a.dry:
            print("=" * 20, slug, len(items), "пунктов")
            print(doc[:1200])
            continue
        target.write_text(doc, encoding="utf-8")
        print("написано:", target, "пунктов:", len(items))


if __name__ == "__main__":
    main()
