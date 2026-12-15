#!/usr/bin/env python3
"""Пин-список для подборки через gflow CLI (Google Flow, модель Nano Banana 3).

Почему gflow: он рисует кириллицу и нумерованный список целиком картинкой —
получается тот самый «сохраняемый список» для Pinterest, который иначе
приходится собирать из HTML-шаблона (tools/make_pin_list.py). Текст берётся
из тех же данных, что и у страницы подборки (content/posts/<slug>.md), так что
расхождений между статьёй и пином нет.

  python3 tools/gflow_pin.py --slug luchshie-igry-2026
  python3 tools/gflow_pin.py --slug luchshie-igry-2026 --style art
  python3 tools/gflow_pin.py --slug luchshie-serialy-novyj-god --style print --ru \\
      --no-write --out /tmp/pin_print.jpg
  python3 tools/gflow_pin.py --slug luchshie-igry-2026 --from /tmp/raw.jpg   # без генерации
  python3 tools/gflow_pin.py --slug luchshie-igry-2026 --dry                 # только промпт

Стили (--style):
  plain  — тёмная однотонная подложка #0A0C0F, лаймовое свечение (базовый)
  art    — атмосферный кинематографичный фон по теме подборки, тёмная вуаль
  neon   — тёмный tech-фон с неоновыми градиентными пятнами и стеклянными карточками
  print  — светлая журнальная вёрстка: кремовая бумага, чёрная типографика, красный акцент
  flat   — плоский плакатный постер: цветные блоки-строки, максимальный контраст

--ru — для картинки брать русские названия из строки `ru:` пункта подборки
(в самой статье остаётся оригинальное название).

Что делает: собирает промпт → `gflow image t2i --model nano3 --aspect 9:16`
→ берёт картинку → вписывает 9:16 в 1000×1500 без обрезки текста JPEG
(static/img/<slug>-pin.jpg или --out) → вписывает `pin:` во frontmatter.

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

# Описание каждого стиля: scene — фон, brand/chip/title/nums/names/foot — роли
# цвета и шрифта в разметке. Всё, что не описано, берётся из общего скелета.
STYLES = {
    "plain": {
        "scene": "Тёмный однотонный фон #0A0C0F, лёгкое лаймовое свечение в верхнем левом углу, аккуратная сетка, много воздуха.",
        "brand": "голубым капсом в разрядку",
        "chip": "бирюзовая рамка-чип",
        "title": "белым жирным наклонным шрифтом",
        "nums": "лаймового цвета",
        "names": "белым",
        "foot": "«geekovski.ru» голубым",
    },
    "art": {
        "scene": "Атмосферный кинематографичный фон во весь кадр по теме подборки — тёмная размытая сцена, слегка уходящая в чёрный по краям, поверх неё тёмная полупрозрачная вуаль.",
        "brand": "голубым капсом в разрядку",
        "chip": "бирюзовая рамка-чип",
        "title": "белым очень толстым шрифтом без засечек",
        "nums": "яркого лаймового цвета",
        "names": "белым жирным шрифтом без засечек",
        "foot": "«geekovski.ru» голубым",
    },
    "neon": {
        "scene": "Тёмный фон #070A12 с мягкими неоновыми градиентными пятнами бирюзового, лаймового и фиолетового цвета, полупрозрачные стеклянные карточки, современный tech-стиль, лёгкое свечение вокруг цифр.",
        "brand": "белым капсом в разрядку",
        "chip": "неоновая бирюзовая рамка-чип со свечением",
        "title": "белым очень толстым шрифтом без засечек с лёгким неоновым свечением",
        "nums": "светящегося бирюзового цвета",
        "names": "белым жирным шрифтом без засечек",
        "foot": "«geekovski.ru» бирюзовым",
    },
    "print": {
        "scene": "Светлый фон — тёплая кремовая бумага с едва заметной фактурой, журнальная обложка, тонкие чёрные линии-разделители. Тёмный текст на светлой бумаге.",
        "brand": "чёрным капсом в разрядку",
        "chip": "красная плашка-чип",
        "title": "чёрным жирным конденсированным шрифтом",
        "nums": "красного цвета",
        "names": "чёрным жирным шрифтом",
        "foot": "«geekovski.ru» чёрным",
    },
    "flat": {
        "scene": "Плоский графический постер в швейцарском стиле: каждая строка списка лежит на своей широкой цветной плашке — чёрной, ярко-жёлтой, красной, бирюзовой, белой, — резкие блоки, максимальный контраст, никаких градиентов и фотографий.",
        "brand": "чёрным капсом в разрядку",
        "chip": "белая плашка-чип с чёрной рамкой",
        "title": "белым очень толстым плакатным шрифтом на чёрном блоке",
        "nums": "белого цвета на цветной плашке",
        "names": "чёрным или белым жирным шрифтом по цвету плашки",
        "foot": "«geekovski.ru» чёрным",
    },
}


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
            cur = {"title": m.group(1).strip(), "why": "", "ru": ""}
            items.append(cur)
            continue
        m = re.match(r"^(?:-?\s*)?([a-z]+):\s*(.+)$", s)
        if m and cur is not None and m.group(1) in ("why", "ru", "meta", "slug", "url"):
            cur[m.group(1)] = m.group(2).strip()
    if not items:
        raise SystemExit("%s: в теле нет пунктов подборки (- title: …)" % slug)
    return path, meta, items, text


def _clean_name(name):
    return name.replace("«", "").replace("»", "").replace('"', "").strip()


def build_prompt(meta, items, slug, style="plain", ru=False):
    """Промпт под шаблон T7-списка: бренд, чип, заголовок, 01–NN."""
    if style not in STYLES:
        raise SystemExit("неизвестный стиль: %s" % style)
    st = STYLES[style]
    cat = CAT_LABEL.get(meta.get("category", ""), meta.get("category", ""))
    title = meta.get("title", "").strip().rstrip(".")
    # в пин заголовок без хвоста «: 10 тайтлов, которые стоит пройти» —
    # число пунктов уже стоит в кикере, длинный хвост ломает перенос
    head = re.split(r":\s", title, maxsplit=1)[0].strip()
    date = ""
    dm = re.match(r"(\d{4})-(\d{2})-(\d{2})", meta.get("date", ""))
    if dm:
        date = "%d %s" % (int(dm.group(3)), MONTHS[int(dm.group(2)) - 1])
    lines = []
    for i, it in enumerate(items, 1):
        name = (it.get("ru") if ru and it.get("ru") else it["title"])
        lines.append("%02d %s" % (i, _clean_name(name)))
    shown = len(lines)
    listing = ", ".join(lines)
    return (
        "Вертикальный постер-пин для Pinterest 9:16, %s "
        "Вверху слева надпись-бренд «GEEKOVSKI», %s. Справа вверху %s со словом «%s». "
        "Огромный заголовок в одну-две строки, %s: «%s». Ниже — плотный нумерованный "
        "список из %d строк: номера %s, названия %s: %s. Внизу слева %s, справа «%s». "
        "Весь текст очень крупный, занимает почти всю ширину кадра и читается на "
        "маленьком превью телефона; буквы кириллицы и латиницы чёткие, без "
        "орфографических ошибок; никаких лишних слов и подписей, без водяных знаков."
        % (st["scene"], st["brand"], st["chip"], cat, st["title"], head,
           shown, st["nums"], st["names"], listing, st["foot"], date)
    )


def generate(prompt, out_dir, project=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*"):
        f.unlink()
    cmd = [GFLOW, "image", "t2i", "--model", MODEL, "--aspect", ASPECT,
           "-n", "1", "--out", str(out_dir)]
    if project:
        # 2026-12-15: новый интерфейс Flow убрал старую кнопку «новый проект»,
        # gflow 0.118 падает с UiSelectorDriftError на её поиске, поэтому
        # переиспользуем существующий проект вместо создания.
        cmd += ["--project", project]
    cmd.append(prompt)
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


def to_pin(raw, out_jpg):
    """Картинка gflow (9:16) → 1000×1500 JPEG без обрезки текста.

    Кадр gflow заполнен от края до края (бренд сверху, подвал снизу), поэтому
    резать его по центру нельзя — верх и низ улетают. Вместо этого вписываем по
    высоте и добираем боковые поля растяжкой крайних столбцов: фон там почти
    ровный, шов не виден.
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
        out_jpg = pathlib.Path(out_jpg)
        canvas.save(out_jpg, "JPEG", quality=88, optimize=True)
    return out_jpg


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
    ap.add_argument("--style", default="plain", choices=sorted(STYLES),
                    help="визуальный стиль пина")
    ap.add_argument("--ru", action="store_true",
                    help="для картинки брать русские названия из поля ru: пунктов")
    ap.add_argument("--out", default=None, help="куда положить пин (по умолчанию static/img/<slug>-pin.jpg)")
    ap.add_argument("--no-write", action="store_true", help="не править pin: во frontmatter")
    ap.add_argument("--project", default=None,
                    help="id существующего Flow-проекта (иначе gflow создаёт новый)")
    a = ap.parse_args()
    path, meta, items, text = read_post(a.slug)
    prompt = build_prompt(meta, items, a.slug, a.style, a.ru)
    if a.dry:
        print(prompt)
        return
    raw = pathlib.Path(a.raw) if a.raw else generate(prompt, TMP / a.slug, a.project)
    out = pathlib.Path(a.out) if a.out else IMG / ("%s-pin.jpg" % a.slug)
    jpg = to_pin(raw, out)
    if not a.no_write:
        write_pin(path, text, a.slug)
    print("пин:", jpg, jpg.stat().st_size // 1024, "КБ,", len(items), "пунктов")


if __name__ == "__main__":
    main()
