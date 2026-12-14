#!/usr/bin/env python3
"""Пины-списки для подборок: вертикальные 1000×1500 с нумерованным списком.

Зачем отдельный генератор: обычный T7 (make_pins.py) ставит большой заголовок
на фото. Для подборки нужен другой шаблон — тот самый «сохраняемый список»:
крупная цифра/ранг, тезисное название и 6–10 пунктов, которые читаются в
ленте Pinterest без клика. Один пин — один список.

  python3 tools/make_pin_list.py --slug <slug>        # собрать пин подборки
  python3 tools/make_pin_list.py --slug <slug> --force

Пинает static/img/<slug>-pin.jpg (перезаписывает обычный T7-пин подборки,
это намеренно: у подборок список — главное) и вписывает pin: во frontmatter.

Данные берутся из content/posts/<slug>.md: title, summary, category и список
пунктов подборки (строки `- title: …` при podbor: true). Фон — обложка
статьи (data-URI, локально), скрим — чтобы текст читался на любом кадре.
"""
import argparse
import base64
import mimetypes
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMG = ROOT / "static" / "img"
OUT = pathlib.Path("/tmp/pin_lists")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

CAT_LABEL = {"switch": "Nintendo Switch", "playstation": "PlayStation", "xbox": "Xbox",
             "pc": "PC-игры", "vr": "VR", "gadgets": "Гаджеты", "kino": "Кино",
             "serialy": "Сериалы", "ai": "AI", "podborki": "Подборки"}
CAT_COLOR = {"switch": "#E60012", "playstation": "#2F6DF6", "xbox": "#2FB344",
             "pc": "#8B5CF6", "vr": "#A855F7", "gadgets": "#22D3EE",
             "kino": "#F0553F", "serialy": "#F5A524", "ai": "#14B8A6",
             "podborki": "#7FA8F7"}

HTML = """<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<link rel="stylesheet" href="https://geekovski.ru/assets/fonts.css">
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:1000px;height:1500px;overflow:hidden;background:#0A0C0F;position:relative;
  font-family:'Medeo Sans',sans-serif;color:#E9EBEE}}
.photo{{position:absolute;inset:0;background-image:url('{img}');background-size:cover;background-position:center}}
.scrim{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(10,12,15,.55) 0%,rgba(10,12,15,.82) 38%,rgba(10,12,15,.96) 70%,#0A0C0F 100%);}}
.tint{{position:absolute;inset:0;background:radial-gradient(circle at 15% 8%,{c}44 0%,transparent 50%);mix-blend-mode:screen}}
.wrap{{position:absolute;inset:0;padding:52px 58px 58px;display:flex;flex-direction:column;z-index:2}}
.top{{display:flex;align-items:center;justify-content:space-between;margin-bottom:26px}}
.brand{{font-family:'Chava',monospace;font-size:24px;letter-spacing:.22em;color:#7FA8F7}}
.tag{{font-family:'Chava',monospace;font-size:23px;letter-spacing:.14em;color:{c};border:2px solid {c};padding:6px 14px}}
.kicker{{font-family:'Chava',monospace;font-size:24px;letter-spacing:.18em;text-transform:uppercase;color:#8B939E;margin-bottom:10px}}
h1{{font-family:'Random Grotesque Spacious',serif;font-style:italic;font-weight:900;font-size:{size}px;line-height:1.0;letter-spacing:-.025em;text-wrap:balance}}
.sub{{margin-top:14px;font-size:26px;line-height:1.35;color:#B6BEC8;max-width:860px}}
.list{{margin-top:auto;display:flex;flex-direction:column;gap:{gap}px;padding-top:26px}}
.row{{display:flex;align-items:baseline;gap:18px;border-top:1px solid rgba(255,255,255,.09);padding-top:{gap}px}}
.row:first-child{{border-top:0;padding-top:0}}
.num{{font-family:'Chava',monospace;font-size:30px;letter-spacing:.06em;color:{c};min-width:52px;line-height:1.15}}
.name{{flex:1;min-width:0;font-size:{fs}px;line-height:1.2;font-weight:500;color:#F3F5F8;
  display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}}
.why{{font-family:'Medeo Sans',sans-serif;font-size:20px;color:#8B939E;white-space:nowrap;margin-left:12px}}
.foot{{margin-top:30px;display:flex;justify-content:space-between;align-items:center;
  font-family:'Chava',monospace;font-size:22px;letter-spacing:.14em;text-transform:uppercase;color:#7A828C}}
.foot b{{color:#7FA8F7;font-weight:400}}
</style></head><body>
<div class="photo"></div><div class="tint"></div><div class="scrim"></div>
<div class="wrap">
  <div class="top"><span class="brand">GEEKOVSKI</span><span class="tag">{cat}</span></div>
  <div class="kicker">Подборка · {n} {items_word}</div>
  <h1>{title}</h1>
  {sub}
  <div class="list">{rows}</div>
  <div class="foot"><b>geekovski.ru</b><span>{date}</span></div>
</div></body></html>"""


def read_meta(path):
    text = path.read_text(encoding="utf-8")
    meta = {}
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta, text


def podbor_items(text):
    items = []
    cur = None
    for line in text.splitlines():
        m = re.match(r"^-?\s*title:\s*(.+)$", line.strip())
        if m:
            cur = {"title": m.group(1).strip()}
            items.append(cur)
            continue
        m = re.match(r"^(?:-?\s*)?(?:why|meta):\s*(.+)$", line.strip())
        if m and cur is not None:
            cur.setdefault("why", m.group(1).strip())
    return items


def photo_url(cover):
    url = cover if cover.startswith("/") else "/" + cover
    if url.startswith("/assets/"):
        url = url[len("/assets"):]
    local = ROOT / "static" / url.lstrip("/")
    if not local.exists():
        return ""
    mime = mimetypes.guess_type(str(local))[0] or "image/jpeg"
    return "data:%s;base64,%s" % (mime, base64.b64encode(local.read_bytes()).decode())


def render(slug, meta, items):
    cat = meta.get("category", "podborki")
    color = CAT_COLOR.get(cat, "#7FA8F7")
    title = meta.get("title", "").strip()
    size = 70 if len(title) <= 52 else (62 if len(title) <= 70 else 54)
    n = len(items)
    word = "пункт" if n % 10 == 1 and n % 100 != 11 else ("пункта" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "пунктов")
    rows = "".join(
        '<div class="row"><span class="num">%02d</span><span class="name">%s</span>%s</div>'
        % (i + 1, it["title"].rstrip("."), ('<span class="why">%s</span>' % it["why"]) if it.get("why") else "")
        for i, it in enumerate(items[:8])
    )
    date = ""
    dm = re.match(r"(\d{4})-(\d{2})-(\d{2})", meta.get("date", ""))
    if dm:
        months = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
                  "августа", "сентября", "октября", "ноября", "декабря"]
        date = "%d %s" % (int(dm.group(3)), months[int(dm.group(2)) - 1])
    html_doc = HTML.format(img=photo_url(meta.get("cover", "")), c=color,
                           cat=CAT_LABEL.get(cat, cat), title=title, size=size,
                           n=n, items_word=word, rows=rows, date=date,
                           fs=34 if n <= 6 else (30 if n <= 9 else 26),
                           gap=16 if n <= 8 else 12, sub=('' if not meta.get("summary") else
                                                         '<div class="sub">%s</div>' % meta["summary"][:140]))
    OUT.mkdir(exist_ok=True)
    page = OUT / ("%s.html" % slug)
    page.write_text(html_doc, encoding="utf-8")
    png = OUT / ("%s.png" % slug)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
                    "--allow-file-access-from-files",
                    "--user-data-dir=/tmp/ch_pinlist_%s" % slug[:10], "--hide-scrollbars",
                    "--virtual-time-budget=7000", "--window-size=1000,1500",
                    "--screenshot=%s" % png, page.as_uri()], check=True, capture_output=True)
    jpg = IMG / ("%s-pin.jpg" % slug)
    subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "82",
                    str(png), "--out", str(jpg)], check=True, capture_output=True)
    return jpg


def write_pin(path, text, slug):
    line = "pin: /assets/img/%s-pin.jpg" % slug
    if re.search(r"^pin:", text, re.M):
        text = re.sub(r"^pin:.*$", line, text, count=1, flags=re.M)
    else:
        if re.search(r"^cover:", text, re.M):
            text = re.sub(r"^(cover:.*)$", r"\1\n" + line, text, count=1, flags=re.M)
        else:
            text = text.replace("---\n\n", "---\n", 1)
            text = re.sub(r"^\n---\n", "\n---\n" + line + "\n", text, count=1)
    path.write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    f = ROOT / "content" / "posts" / (a.slug + ".md")
    if not f.exists():
        raise SystemExit("нет статьи: %s" % f)
    meta, text = read_meta(f)
    items = podbor_items(text)
    if not items:
        raise SystemExit("в %s нет списка (строки - title:) — это не подборка" % a.slug)
    jpg = render(a.slug, meta, items)
    write_pin(f, text, a.slug)
    print("пин-список:", jpg, jpg.stat().st_size // 1024, "КБ,", len(items), "пунктов")


if __name__ == "__main__":
    main()
