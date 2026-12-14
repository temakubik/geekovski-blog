#!/usr/bin/env python3
"""Пин-список для подборки через gflow CLI (Google Flow, модель Nano Banana 3).

Почему gflow: он рисует кириллицу и нумерованный список целиком картинкой —
получается тот самый «сохраняемый список» для Pinterest, который иначе
приходится собирать из HTML-шаблона (tools/make_pin_list.py). Текст берётся
из тех же данных, что и у страницы подборки (content/posts/<slug>.md), так что
расхождений между статьёй и пином нет.

  python3 tools/gflow_pin.py --slug luchshie-igry-2026
  python3 tools/gflow_pin.py --slug luchshie-igry-2026 --from /tmp/raw.jpg   # без новой генерации
  python3 tools/gflow_pin.py --slug luchshie-igry-2026 --dry                 # только показать промпт

Что делает: собирает промпт → `gflow image t2i --model nano3 --aspect 9:16`
→ берёт картинку → режет по центру под 2:3 → 1000×1500 JPEG
(static/img/<slug>-pin.jpg) → вписывает `pin:` во frontmatter.

gflow должен быть залогинен: `gflow auth renew` (профиль temakubik).
Генерация платная (кредиты Flow), поэтому перед прогоном проверяй, что
промпт собирается правильно, ключом --dry.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "posts"
IMG = ROOT / "static" / "img"
TMP = ROOT / ".gflow-tmp"
GFLOW = shutil.which("gflow") or str(pathlib.Path.home() / ".local" / "bin" / "gflow")
MODEL = "nano3"
ASPECT = "9:16"

CAT_LABEL = {"switch": "Nintendo Switch", "playstation": "PlayStation", "xbox": "Xbox",
             "pc": "PC-игры", "vr": "VR", "gadgets": "Гаджеты", "kino": "Кино",
             "serialy": "Сериалы", "ai": "AI"}
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
          "августа", "сентября", "октября", "ноября", "декабря"]


def read_post(slug):
    path = POSTS / (slug + ".md")
    if not path.exists():
        raise SystemExit("нет файла: %s" % path)
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise SystemExit("%s: нет frontmatter" % slug)
    _, fm, body = text.split("---", 2)
    meta = {}
    for line in fm.splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    if meta.get("podbor", "").lower() not in ("true", "1", "yes", "да"):
        raise SystemExit("%s: не подборка (нет podbor: true)" % slug)
    items = []
    cur = None
    for line in body.splitlines():
        s = line.strip()
        m = re.match(r"^-?\s*title:\s*(.+)$", s)
        if m:
            cur = {"title": m.group(1).strip(), "why": ""}
            items.append(cur)
            continue
        m = re.match(r"^(?:-?\s*)?why:\s*(.+)$", s)
        if m and cur is not None:
            cur["why"] = m.group(1).strip()
    if not items:
        raise SystemExit("%s: в теле нет пунктов подборки (- title: …)" % slug)
    return path, meta, items, text


def build_prompt(meta, items, slug):
    """Промпт под шаблон T7-списка: тёмный фон, бренд, чип, заголовок, 01–NN."""
    cat = CAT_LABEL.get(meta.get("category", ""), meta.get("category", ""))
    title = meta.get("title", "").strip().rstrip(".")
    # в пин заголовок без хвоста «: 10 тайтлов, которые стоит пройти» —
    # число пунктов уже стоит в кикере, длинный хвост ломает перенос
    head = re.split(r":\s", title, maxsplit=1)[0].strip()
    n = len(items)
    word = ("пункт" if n % 10 == 1 and n % 100 != 11 else
            "пункта" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "пунктов")
    date = ""
    dm = re.match(r"(\d{4})-(\d{2})-(\d{2})", meta.get("date", ""))
    if dm:
        date = "%d %s" % (int(dm.group(3)), MONTHS[int(dm.group(2)) - 1])
    lines = []
    for i, it in enumerate(items, 1):
        lines.append("%02d %s" % (i, it["title"].strip()))
    total = len(items)
    shown = len(lines)
    listing = ", ".join(lines)
    return (
        "Вертикальный постер-пин для Pinterest 9:16, тёмный фон #0A0C0F, стильная "
        "журнальная инфографика. Вверху слева надпись «GEEKOVSKI» голубым капсом в "
        "разрядку. Справа вверху бирюзовая рамка-чип со словом «%s». Под ними "
        "мелкая серая строка «ПОДБОРКА · %d %s». Крупный заголовок в одну-две "
        "строки белым жирным наклонным шрифтом: «%s». Ниже — нумерованный список "
        "из %d строк, номера лаймового цвета, названия белым: %s. Внизу слева "
        "«geekovski.ru» голубым, справа «%s». Лёгкое затемнение по краям, "
        "лаймовое свечение в верхнем левом углу. Аккуратная сетка, много воздуха, "
        "все буквы кириллицы и латиницы чёткие, без орфографических ошибок, без "
        "лишних слов, без водяных знаков."
        % (cat, total, word, head, shown, listing, date)
    )


def generate(prompt, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*"):
        f.unlink()
    cmd = [GFLOW, "image", "t2i", "--model", MODEL, "--aspect", ASPECT,
           "-n", "1", "--out", str(out_dir), prompt]
    print("gflow: генерирую…")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit("gflow упал (код %d):\n%s\n%s" % (res.returncode, res.stdout[-2000:], res.stderr[-2000:]))
    files = sorted(p for p in out_dir.glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not files:
        raise SystemExit("gflow не создал файл:\n%s" % res.stdout[-2000:])
    return files[-1]


def _lanczos():
    """Pillow 10+ держит Resampling.LANCZOS, старые — Image.LANCZOS."""
    from PIL import Image
    resampling = getattr(Image, "Resampling", None)
    if resampling is not None:
        return resampling.LANCZOS
    return getattr(Image, "LANCZOS")


def to_pin(raw, slug):
    """Картинка gflow (9:16) → 1000×1500 JPEG без обрезки текста.

    Кадр gflow заполнен от края до края (бренд сверху, подвал снизу), поэтому
    резать его по центру нельзя — верх и низ улетают. Вместо этого вписываем по
    высоте и добираем боковые поля растяжкой крайних столбцов: фон там почти
    ровный тёмный, шов не виден.
    """
    from PIL import Image
    with Image.open(raw) as im:
        im = im.convert("RGB")
        w, h = im.size
        if h <= 0:
            raise SystemExit("битая картинка: %s" % raw)
        nw = int(round(w * 1500 / h))
        if nw >= 1000:
            # шире 2:3 — режем по центру по бокам
            im = im.resize((nw, 1500))
            left = (nw - 1000) // 2
            canvas = im.crop((left, 0, left + 1000, 1500))
        else:
            im = im.resize((nw, 1500), _lanczos())
            pad = (1000 - nw) // 2
            canvas = Image.new("RGB", (1000, 1500))
            left_strip = im.crop((0, 0, 1, 1500)).resize((pad, 1500))
            right_strip = im.crop((nw - 1, 0, nw, 1500)).resize((1000 - nw - pad, 1500))
            canvas.paste(left_strip, (0, 0))
            canvas.paste(right_strip, (pad + nw, 0))
            canvas.paste(im, (pad, 0))
        jpg = IMG / ("%s-pin.jpg" % slug)
        canvas.save(jpg, "JPEG", quality=86, optimize=True)
    return jpg


def write_pin(path, text, slug):
    line = "pin: /assets/img/%s-pin.jpg" % slug
    if re.search(r"^pin:", text, re.M):
        text = re.sub(r"^pin:.*$", line, text, count=1, flags=re.M)
    else:
        text = re.sub(r"^(cover:.*)$", r"\1\n" + line, text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--from", dest="raw", default=None, help="готовая картинка gflow, без новой генерации")
    ap.add_argument("--dry", action="store_true", help="только напечатать промпт")
    a = ap.parse_args()
    path, meta, items, text = read_post(a.slug)
    prompt = build_prompt(meta, items, a.slug)
    if a.dry:
        print(prompt)
        return
    raw = pathlib.Path(a.raw) if a.raw else generate(prompt, TMP / a.slug)
    jpg = to_pin(raw, a.slug)
    write_pin(path, text, a.slug)
    print("пин:", jpg, jpg.stat().st_size // 1024, "КБ,", len(items), "пунктов")


if __name__ == "__main__":
    main()
