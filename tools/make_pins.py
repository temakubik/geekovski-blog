#!/usr/bin/env python3
"""Вертикальные пины 2:3 для Pinterest в светлой редакции GEEKOVSKI (5 шаблонов).

Пять шаблонов по брендбуку (Sofia Sans Extra Condensed + Golos Text,
#F1F4F9 / #FBFCFE / #214FBD + логотип #377BF0), рендер в 2× (2000×3000)
с даунсэмплингом LANCZOS до 1200×1800 без chroma-subsampling (4:4:4),
чтобы шрифты, рамки и логотип оставались идеально резкими без пикселей.

  python3 tools/make_pins.py                       # все статьи без pin
  python3 tools/make_pins.py --force               # пересобрать все
  python3 tools/make_pins.py --only gta            # по подстроке слага
  python3 tools/make_pins.py --only arc --template b --force

Шаблоны (--template):
  auto — автовыбор по типу материала и светлоте обложки (по умолчанию)
  a    — Журнальный сплит (универсальный: крупное фото + светлая карточка)
  b    — Кобальтовый постер + 3 факта из tldr (для 16:9 рендеров и новостей)
  c    — Светлый чек-лист (для подборок podbor: true)
  d    — Светлая витрина (для белых/светлых студийных кадров)
  e    — Баттл-карточка VS (для сравнений «X vs Y»)

Пишет static/img/<slug>-pin.jpg и вписывает `pin:` в content/posts/<slug>.md.
"""
from __future__ import annotations

import argparse
import base64
import html
import mimetypes
import pathlib
import re
import subprocess

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMG = ROOT / "static" / "img"
FONTS = ROOT / "static" / "fonts"
OUT = pathlib.Path("/tmp/pins")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

OUT_W, OUT_H = 1200, 1800
JPEG_QUALITY = 90
HTML = ""  # совместимость со старыми обёртками

CAT_LABEL = {
    "switch": "Nintendo Switch",
    "playstation": "PlayStation",
    "xbox": "Xbox",
    "pc": "PC-игры",
    "vr": "VR",
    "gadgets": "Гаджеты",
    "kino": "Кино",
    "serialy": "Сериалы",
    "ai": "AI",
    "podborki": "Подборки",
}
MONTHS = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]

_ASSET_CACHE: dict[str, str] = {}


def _b64_asset(path: pathlib.Path, mime: str | None = None) -> str:
    key = str(path)
    if key in _ASSET_CACHE:
        return _ASSET_CACHE[key]
    if not path.exists():
        return ""
    if mime is None:
        mime = mimetypes.guess_type(key)[0] or "application/octet-stream"
        if path.suffix == ".woff2":
            mime = "font/woff2"
        elif path.suffix == ".svg":
            mime = "image/svg+xml"
    val = f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"
    _ASSET_CACHE[key] = val
    return val


def _base_css() -> str:
    sofia = _b64_asset(FONTS / "SofiaSansExtraCondensed-Variable.woff2", "font/woff2")
    golos = _b64_asset(FONTS / "GolosText-Variable.woff2", "font/woff2")
    return f"""
@font-face {{
  font-family: 'Sofia Sans Extra Condensed';
  src: url('{sofia}') format('woff2');
  font-weight: 1 1000;
  font-style: normal;
}}
@font-face {{
  font-family: 'Golos Text';
  src: url('{golos}') format('woff2');
  font-weight: 400 900;
  font-style: normal;
}}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{
  width: 1000px;
  height: 1500px;
  overflow: hidden;
  font-family: 'Golos Text', -apple-system, sans-serif;
  background: #F1F4F9;
  color: #152B50;
  -webkit-font-smoothing: antialiased;
}}
"""


def read_post(path: pathlib.Path) -> tuple[dict[str, str], str, str]:
    text = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = text
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line and not line.lstrip().startswith("#"):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta, body, text


def local_cover_path(cover: str) -> pathlib.Path | None:
    rel = (cover or "").strip()
    if not rel:
        return None
    if rel.startswith("https://geekovski.ru"):
        rel = rel.split("geekovski.ru", 1)[1]
    rel = rel.lstrip("/")
    if rel.startswith("assets/"):
        rel = rel[len("assets/"):]
    p = ROOT / "static" / rel
    return p if p.exists() else None


def photo_url(cover: str) -> str:
    p = local_cover_path(cover)
    if p:
        return _b64_asset(p)
    return cover or ""


def is_bright_studio_cover(cover: str) -> bool:
    """True для светлых/белых студийных кадров (Apple, гаджеты на белом фоне)."""
    p = local_cover_path(cover)
    if not p:
        return False
    try:
        with Image.open(p) as im:
            rgb = im.convert("RGB").resize((32, 32))
            px = list(rgb.getdata())
            border = []
            for y in range(32):
                for x in range(32):
                    if y < 3 or y > 28 or x < 3 or x > 28:
                        r, g, b = px[y * 32 + x]
                        border.append((r + g + b) / 3.0)
            avg_border = sum(border) / max(len(border), 1)
            return avg_border >= 225.0
    except Exception:
        return False


def _nbsp(s: str) -> str:
    """Приклеиваем короткие предлоги и союзы к следующему слову."""
    return re.sub(
        r"(?i)(^|[\s(«\"])(в|во|и|к|ко|на|о|об|от|по|с|со|у|а|не|ни|из|за|до|для|без)\s+",
        r"\1\2&nbsp;",
        s,
    )


def _clean(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s or "")
    s = s.replace("**", "").replace("__", "").replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def _trim(s: str, limit: int) -> str:
    s = _clean(s)
    if len(s) <= limit:
        return s
    # 1. Целое предложение до лимита
    m = re.search(r"^(.{35,}?[.!?])(?:\s|$)", s[: limit + 10])
    if m and len(m.group(1)) <= limit:
        return m.group(1)
    # 2. Законченная часть фразы по запятой / тире / скобке во второй половине лимита
    head = s[:limit]
    for sep in (". ", "; ", " — ", ", "):
        idx = head.rfind(sep)
        if idx >= int(limit * 0.55):
            return head[:idx].rstrip(",;:.-—– «\"(")
    cut = s[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:.-—– «\"(")
    return cut + "…"


def _esc_nbsp(s: str) -> str:
    return _nbsp(html.escape(s))


def _accent_title(title: str) -> str:
    """Делит заголовок на базовую часть и синий акцент."""
    title = _clean(title).rstrip(".")
    if ":" in title:
        left, right = title.split(":", 1)
        if len(right.strip()) >= 4:
            return f"{_esc_nbsp(left.strip())}: <span>{_esc_nbsp(right.strip())}</span>"
    words = title.split()
    if len(words) >= 4:
        split_at = max(2, len(words) - 2)
        return f"{_esc_nbsp(' '.join(words[:split_at]))} <span>{_esc_nbsp(' '.join(words[split_at:]))}</span>"
    return _esc_nbsp(title)


def _date_ru(slug: str, meta: dict[str, str]) -> str:
    for src in (meta.get("date", ""), slug):
        dm = re.match(r"(\d{4})-(\d{2})-(\d{2})", src)
        if dm:
            return f"{int(dm.group(3))} {MONTHS[int(dm.group(2)) - 1]}"
    return ""


def _tldr_items(meta: dict[str, str]) -> list[str]:
    raw = (meta.get("tldr") or "").strip()
    if not raw:
        return []
    return [_clean(p) for p in raw.split("|") if _clean(p)]


def _short_chips(meta: dict[str, str], body: str, limit: int = 3) -> list[str]:
    """Короткие чипы-зацепки из подзаголовков H2 или tldr."""
    chips: list[str] = []
    for h in re.findall(r"^##\s+(.+)$", body, re.M):
        c = _clean(h)
        c = re.split(r"[,:—–]", c)[0].strip()
        if 4 <= len(c) <= 30:
            chips.append(c)
        if len(chips) >= limit:
            break
    if len(chips) < limit:
        for t in _tldr_items(meta):
            frag = re.split(r"[,—–:(]", t)[0].strip()
            if 4 <= len(frag) <= 30 and frag not in chips:
                chips.append(frag)
            if len(chips) >= limit:
                break
    return chips[:limit]


def podbor_items(body: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for line in body.splitlines():
        s = line.strip()
        m = re.match(r"^-?\s*title:\s*(.+)$", s)
        if m:
            cur = {"title": _clean(m.group(1)), "meta": "", "why": ""}
            items.append(cur)
            continue
        m = re.match(r"^(?:-?\s*)?(meta|why|ru):\s*(.+)$", s)
        if m and cur is not None:
            cur[m.group(1)] = _clean(m.group(2))
    return items


def _parse_vs_data(title: str, meta: dict[str, str], body: str) -> dict | None:
    """Достаёт две колонки для шаблона E (VS)."""
    pin_vs = (meta.get("pin_vs") or "").strip()
    if "||" in pin_vs:
        sides = []
        for raw_side in pin_vs.split("||")[:2]:
            parts = [p.strip() for p in raw_side.split("|")]
            name = parts[0] if len(parts) > 0 else ""
            badge = parts[1] if len(parts) > 1 else ""
            stats = []
            for row in (parts[2].split(";") if len(parts) > 2 else []):
                if ":" in row:
                    k, v = row.split(":", 1)
                    stats.append((k.strip(), v.strip()))
            sides.append({"name": name, "badge": badge, "stats": stats[:4]})
        if len(sides) == 2 and all(s["name"] and s["stats"] for s in sides):
            return {"left": sides[0], "right": sides[1]}

    tbl = re.findall(r"^\|(.+)\|\s*$", body, re.M)
    if len(tbl) >= 4:
        headers = [_clean(c) for c in tbl[0].split("|")]
        if len(headers) >= 3 and re.match(r"^\s*[-:|\s]+$", tbl[1]):
            rows = []
            for r in tbl[2:6]:
                cols = [_clean(c) for c in r.split("|")]
                if len(cols) >= 3:
                    rows.append((cols[0], cols[1], cols[2]))
            if len(rows) >= 3:
                return {
                    "left": {
                        "name": headers[1],
                        "badge": "Вариант 1",
                        "stats": [(_trim(r[1], 24), _trim(r[0], 54)) for r in rows[:4]],
                    },
                    "right": {
                        "name": headers[2],
                        "badge": "Вариант 2",
                        "stats": [(_trim(r[2], 24), _trim(r[0], 54)) for r in rows[:4]],
                    },
                }

    m_vs = re.search(r"([A-Za-zА-Яа-я0-9 .+-]{3,24})\s+(?:vs|VS|или)\s+([A-Za-zА-Яа-я0-9 .+-]{3,24})", _clean(title))
    if m_vs:
        tldr = _tldr_items(meta)
        if len(tldr) >= 2:
            return {
                "left": {
                    "name": m_vs.group(1).strip(),
                    "badge": "Вариант 1",
                    "stats": [(_trim(t, 22), "") for t in tldr[:3]],
                },
                "right": {
                    "name": m_vs.group(2).strip(),
                    "badge": "Вариант 2",
                    "stats": [(_trim(t, 22), "") for t in tldr[:3]],
                },
            }
    return None


def pick_template(slug: str, meta: dict[str, str], body: str, forced: str | None) -> str:
    if forced and forced != "auto":
        return forced
    fm_tpl = (meta.get("pin_template") or "").strip().lower()
    if fm_tpl in ("a", "b", "c", "d", "e"):
        return fm_tpl
    if meta.get("podbor", "").lower() in ("true", "1", "yes", "да") and podbor_items(body):
        return "c"
    if is_bright_studio_cover(meta.get("cover", "")):
        return "d"
    title = _clean(meta.get("title", ""))
    if (meta.get("pin_vs") or re.search(r"\bvs\b", title, re.I)) and _parse_vs_data(title, meta, body):
        return "e"
    tldr = _tldr_items(meta)
    cat = meta.get("category", "")
    if len(tldr) >= 3 and (cat in ("ai", "pc", "gadgets") or re.search(r"куда|почему|что\s+(?:меня|нов|дела)|патч|инструкц", title, re.I)):
        return "b"
    return "a"


def _title_size(title: str, base: int = 92) -> int:
    n = len(_clean(title))
    if n <= 32:
        return base
    if n <= 48:
        return int(base * 0.90)
    if n <= 66:
        return int(base * 0.80)
    return int(base * 0.70)


def render_a(slug: str, meta: dict[str, str], body: str) -> str:
    """Концепт А: Журнальный сплит (Editorial Light Split)."""
    cat = meta.get("category", "ai")
    cat_label = CAT_LABEL.get(cat, cat)
    title = _clean(meta.get("title", "")).rstrip(".")
    size = _title_size(title, 94)
    lead = _trim(meta.get("summary", ""), 165)
    date = _date_ru(slug, meta)
    chips = _short_chips(meta, body, 3)
    chips_html = "".join(f'<div class="mini-chip">{html.escape(c)}</div>' for c in chips)
    kicker = "Гид редакции · Факты и цены" if re.search(r"гид|лучши|подбор", title, re.I) else "Разбор редакции"
    cta = "Открыть гид →" if re.search(r"гид|лучши|подбор|как\s", title, re.I) else "Читать разбор →"
    logo = _b64_asset(IMG / "geekovski-logo-color.svg", "image/svg+xml")
    img = photo_url(meta.get("cover", ""))

    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><style>{_base_css()}
.pin {{ width:1000px; height:1500px; position:relative; background:#F1F4F9; display:flex; flex-direction:column; }}
.hero {{ position:relative; flex:1; min-height:640px; width:100%; overflow:hidden; background:#dce7ff; }}
.hero__img {{
  width:100%; height:100%; object-fit:cover; object-position:center 35%;
  filter:brightness(1.12) contrast(1.04) saturate(1.12);
}}
.hero__top-veil {{
  position:absolute; inset:0 0 auto 0; height:190px;
  background:linear-gradient(180deg, rgba(241,244,249,.36) 0%, rgba(241,244,249,0) 100%);
}}
.topbar {{
  position:absolute; top:42px; left:44px; right:44px;
  display:flex; align-items:center; justify-content:space-between; z-index:3;
}}
.brand-pill {{
  background:#FFFFFF; padding:12px 20px; border-radius:16px;
  box-shadow:0 8px 24px rgba(21,43,80,.18); display:flex; align-items:center;
}}
.brand-pill img {{ height:40px; width:auto; display:block; }}
.cat-pill {{
  background:#214FBD; color:#FFFFFF; padding:14px 24px; border-radius:14px;
  font-size:21px; font-weight:700; letter-spacing:.08em; text-transform:uppercase;
  box-shadow:0 8px 24px rgba(33,79,189,.34);
}}
.sticker {{
  position:absolute; left:44px; bottom:70px; z-index:3;
  background:#FFFFFF; color:#152B50; padding:11px 20px; border-radius:12px;
  font-size:21px; font-weight:700; letter-spacing:.04em; text-transform:uppercase;
  box-shadow:0 10px 28px rgba(21,43,80,.22);
  display:inline-flex; align-items:center; gap:10px;
}}
.sticker__dot {{ width:11px; height:11px; border-radius:50%; background:#214FBD; }}
.card {{
  position:relative; z-index:4; margin:-42px 28px 28px; flex:none;
  background:#FBFCFE; border:1px solid #C1CCDF; overflow:hidden;
  border-radius:22px; padding:42px 46px 34px;
  display:flex; flex-direction:column;
  box-shadow:0 18px 48px rgba(21,43,80,.10);
}}
.card::before {{
  content:""; position:absolute; top:0; left:0; right:0; height:8px; background:#214FBD;
}}
.kicker {{
  display:inline-flex; align-self:flex-start;
  background:#DCE7FF; color:#214FBD; padding:8px 16px; border-radius:8px;
  font-size:20px; font-weight:700; letter-spacing:.06em; text-transform:uppercase;
  margin-bottom:18px;
}}
h1 {{
  font-family:'Sofia Sans Extra Condensed', sans-serif;
  font-weight:800; font-size:{size}px; line-height:1.01; letter-spacing:-0.015em;
  color:#152B50; text-transform:uppercase; margin-bottom:16px;
}}
h1 span {{ color:#214FBD; }}
.lead {{
  font-size:28px; line-height:1.4; color:#4A5D7B; font-weight:500; max-width:830px;
}}
.chips {{ display:flex; flex-wrap:wrap; gap:10px; margin-top:22px; }}
.mini-chip {{
  background:#F1F4F9; border:1.5px solid #C1CCDF; color:#152B50;
  padding:10px 18px; border-radius:12px; font-size:20px; font-weight:700;
}}
.foot {{
  margin-top:26px; padding-top:22px; border-top:1.5px solid #C1CCDF;
  display:flex; align-items:center; justify-content:space-between;
}}
.url {{ font-size:24px; font-weight:700; color:#4A5D7B; letter-spacing:.02em; }}
.cta {{
  background:#214FBD; color:#FFFFFF; padding:17px 30px; border-radius:14px;
  font-size:23px; font-weight:700; letter-spacing:.02em;
  box-shadow:0 8px 20px rgba(33,79,189,.28);
}}
</style></head><body>
<div class="pin">
  <div class="hero">
    <img class="hero__img" src="{img}">
    <div class="hero__top-veil"></div>
    <div class="topbar">
      <div class="brand-pill"><img src="{logo}"></div>
      <div class="cat-pill">{html.escape(cat_label)}</div>
    </div>
    <div class="sticker"><span class="sticker__dot"></span>{html.escape(date or 'GEEKOVSKI')}</div>
  </div>
  <div class="card">
    <div class="kicker">{html.escape(kicker)}</div>
    <h1>{_accent_title(title)}</h1>
    <div class="lead">{_esc_nbsp(lead)}</div>
    {f'<div class="chips">{chips_html}</div>' if chips_html else ''}
    <div class="foot">
      <div class="url">geekovski.ru</div>
      <div class="cta">{cta}</div>
    </div>
  </div>
</div></body></html>"""


def render_b(slug: str, meta: dict[str, str], body: str) -> str:
    """Концепт Б: Кобальтовый постер + 16:9 без обрезки + 3 факта."""
    cat = meta.get("category", "ai")
    cat_label = CAT_LABEL.get(cat, cat)
    title = _clean(meta.get("title", "")).rstrip(".")
    size = _title_size(title, 92)
    date = _date_ru(slug, meta)
    facts = [_trim(f, 175) for f in _tldr_items(meta)[:3]]
    if not facts:
        facts = [_trim(meta.get("summary", ""), 175)]
    facts_html = "".join(
        f'<div class="fact"><span class="fact__num">{i}</span><span>{_esc_nbsp(f)}</span></div>'
        for i, f in enumerate(facts, 1)
    )
    logo = _b64_asset(IMG / "geekovski-logo-color.svg", "image/svg+xml")
    img = photo_url(meta.get("cover", ""))

    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><style>{_base_css()}
.pin {{ width:1000px; height:1500px; background:#F1F4F9; display:flex; flex-direction:column; }}
.header {{
  background:linear-gradient(135deg, #214FBD 0%, #377BF0 100%);
  padding:32px 52px; display:flex; align-items:center; justify-content:space-between;
}}
.header__brand {{
  background:#FFFFFF; padding:10px 18px; border-radius:14px; display:flex; align-items:center;
}}
.header__brand img {{ height:36px; display:block; }}
.header__tag {{
  background:rgba(255,255,255,.20); border:1.5px solid rgba(255,255,255,.6);
  color:#FFFFFF; padding:11px 22px; border-radius:12px;
  font-size:20px; font-weight:700; letter-spacing:.08em; text-transform:uppercase;
}}
.head-block {{ padding:36px 52px 28px; background:#FBFCFE; border-bottom:1.5px solid #C1CCDF; }}
.badge {{
  display:inline-block; background:#DCE7FF; color:#214FBD;
  padding:8px 16px; border-radius:8px; font-size:20px; font-weight:700;
  letter-spacing:.06em; text-transform:uppercase; margin-bottom:14px;
}}
h1 {{
  font-family:'Sofia Sans Extra Condensed', sans-serif;
  font-weight:800; font-size:{size}px; line-height:1.0; letter-spacing:-0.015em;
  color:#152B50; text-transform:uppercase;
}}
h1 span {{ color:#214FBD; }}
.media-wrap {{ padding:26px 52px 0; }}
.media-frame {{
  width:100%; height:504px; border-radius:20px; overflow:hidden;
  border:2px solid #C1CCDF; box-shadow:0 16px 36px rgba(21,43,80,.14);
  background:#152B50;
}}
.media-frame img {{
  width:100%; height:100%; object-fit:cover; object-position:center;
  filter:brightness(1.18) contrast(1.04) saturate(1.12);
}}
.tldr-box {{
  margin:24px 52px 32px; flex:1;
  background:#FFFFFF; border:1.5px solid #C1CCDF; border-radius:20px;
  padding:28px 34px 26px; display:flex; flex-direction:column;
  box-shadow:0 10px 28px rgba(21,43,80,.06);
}}
.tldr-title {{
  font-size:19px; font-weight:700; letter-spacing:.08em; text-transform:uppercase;
  color:#214FBD; margin-bottom:18px;
}}
.fact {{
  display:flex; align-items:flex-start; gap:16px;
  font-size:23px; line-height:1.32; font-weight:600; color:#152B50;
  margin-bottom:14px;
}}
.fact__num {{
  flex:0 0 38px; height:38px; border-radius:10px;
  background:#DCE7FF; color:#214FBD; font-size:20px; font-weight:800;
  display:flex; align-items:center; justify-content:center; margin-top:2px;
}}
.foot {{
  margin-top:auto; padding-top:20px; border-top:1.5px solid #C1CCDF;
  display:flex; align-items:center; justify-content:space-between;
}}
.url {{ font-size:24px; font-weight:700; color:#4A5D7B; }}
.cta {{
  background:#214FBD; color:#FFFFFF; padding:16px 28px; border-radius:12px;
  font-size:22px; font-weight:700;
}}
</style></head><body>
<div class="pin">
  <div class="header">
    <div class="header__brand"><img src="{logo}"></div>
    <div class="header__tag">{html.escape(cat_label)}</div>
  </div>
  <div class="head-block">
    <div class="badge">{html.escape((date + ' · ') if date else '')}Главное в разборе</div>
    <h1>{_accent_title(title)}</h1>
  </div>
  <div class="media-wrap">
    <div class="media-frame"><img src="{img}"></div>
  </div>
  <div class="tldr-box">
    <div class="tldr-title">Коротко о главном</div>
    {facts_html}
    <div class="foot">
      <div class="url">geekovski.ru</div>
      <div class="cta">Читать полностью →</div>
    </div>
  </div>
</div></body></html>"""


def render_c(slug: str, meta: dict[str, str], body: str) -> str:
    """Концепт В: Светлый чек-лист / Сохранялка для подборок."""
    items = podbor_items(body)
    if not items:
        return render_a(slug, meta, body)
    total = len(items)
    shown = items[:8]
    left_count = max(0, total - len(shown))
    title = _clean(meta.get("title", "")).rstrip(".")
    head = re.split(r":\s", title, maxsplit=1)[0].strip()
    size = _title_size(head, 90)
    raw_sub = _clean(meta.get("summary", ""))
    if ":" in raw_sub and len(raw_sub.split(":", 1)[0]) >= 28:
        raw_sub = raw_sub.split(":", 1)[0].strip()
    sub = _trim(raw_sub, 90)
    logo = _b64_asset(IMG / "geekovski-logo-color.svg", "image/svg+xml")
    img = photo_url(meta.get("cover", ""))

    rows = ""
    for i, it in enumerate(shown, 1):
        name = _trim(it.get("title", ""), 34)
        tag = _trim(it.get("meta") or it.get("why") or "", 30)
        if "·" in tag:
            tag = tag.split("·", 1)[0].strip()
        tag = tag.replace("Xbox Series", "Xbox")
        rows += (
            f'<div class="row"><div class="num">{i:02d}</div>'
            f'<div class="name">{html.escape(name)}</div>'
            + (f'<div class="meta">{html.escape(tag)}</div>' if tag else "")
            + "</div>"
        )

    teaser_title = (
        f"+ ещё {left_count} и подробный разбор" if left_count > 0
        else "Даты, оценки и где смотреть / играть"
    )
    row_pad = 24 if len(shown) >= 8 else (28 if len(shown) >= 6 else 34)

    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><style>{_base_css()}
.pin {{ width:1000px; height:1500px; background:#FBFCFE; display:flex; flex-direction:column; }}
.top-banner {{
  background:linear-gradient(135deg, #214FBD 0%, #377BF0 100%);
  padding:44px 52px 46px; display:flex; gap:30px; align-items:center;
}}
.top-left {{ flex:1; }}
.top-meta {{ display:flex; align-items:center; gap:14px; margin-bottom:20px; }}
.brand-pill {{ background:#FFFFFF; padding:9px 16px; border-radius:12px; display:inline-flex; }}
.brand-pill img {{ height:34px; display:block; }}
.count-pill {{
  background:#FFFFFF; color:#214FBD; padding:10px 18px; border-radius:10px;
  font-size:21px; font-weight:800; letter-spacing:.05em; text-transform:uppercase;
}}
h1 {{
  font-family:'Sofia Sans Extra Condensed', sans-serif;
  font-weight:800; font-size:{size}px; line-height:0.98; color:#FFFFFF;
  text-transform:uppercase; letter-spacing:-0.015em;
}}
.sub-top {{
  margin-top:14px; font-size:24px; color:#DCE7FF; font-weight:500; line-height:1.3;
}}
.thumb {{
  flex:0 0 232px; height:290px; border-radius:18px; overflow:hidden;
  border:4px solid #FFFFFF; box-shadow:0 16px 36px rgba(18,27,44,.28);
  transform:rotate(2deg);
}}
.thumb img {{ width:100%; height:100%; object-fit:cover; filter:brightness(1.1) saturate(1.15); }}
.list-wrap {{
  padding:26px 52px 34px; flex:1; display:flex; flex-direction:column; justify-content:space-between;
  background:#FBFCFE;
}}
.rows {{ display:flex; flex-direction:column; }}
.row {{
  display:flex; align-items:center; gap:18px;
  padding:{row_pad}px 0; border-bottom:1.5px solid #C1CCDF;
}}
.row:last-of-type {{ border-bottom:0; }}
.num {{
  flex:0 0 54px; height:54px; border-radius:14px;
  background:#DCE7FF; color:#214FBD;
  font-size:24px; font-weight:800; display:flex; align-items:center; justify-content:center;
}}
.name {{
  flex:1; min-width:0; font-size:31px; font-weight:700; color:#152B50;
  letter-spacing:-0.01em; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
}}
.meta {{
  font-size:19px; font-weight:600; color:#4A5D7B;
  background:#F1F4F9; border:1px solid #C1CCDF; padding:8px 14px; border-radius:10px;
  white-space:nowrap;
}}
.teaser-bar {{
  margin-top:auto; background:#DCE7FF; border:2px solid #214FBD; border-radius:18px;
  padding:22px 28px; display:flex; align-items:center; justify-content:space-between;
}}
.teaser-bar b {{ font-size:24px; font-weight:700; color:#152B50; display:block; }}
.teaser-bar span {{ font-size:20px; color:#214FBD; font-weight:600; }}
.teaser-go {{
  background:#214FBD; color:#FFFFFF; padding:16px 26px; border-radius:12px;
  font-size:22px; font-weight:700; white-space:nowrap;
}}
</style></head><body>
<div class="pin">
  <div class="top-banner">
    <div class="top-left">
      <div class="top-meta">
        <div class="brand-pill"><img src="{logo}"></div>
        <div class="count-pill">Топ {total}</div>
      </div>
      <h1>{_esc_nbsp(head)}</h1>
      <div class="sub-top">{_esc_nbsp(sub)}</div>
    </div>
    <div class="thumb"><img src="{img}"></div>
  </div>
  <div class="list-wrap">
    <div class="rows">{rows}</div>
    <div class="teaser-bar">
      <div>
        <b>{html.escape(teaser_title)}</b>
        <span>Сохрани пин · geekovski.ru</span>
      </div>
      <div class="teaser-go">Весь список →</div>
    </div>
  </div>
</div></body></html>"""


def render_d(slug: str, meta: dict[str, str], body: str) -> str:
    """Концепт Г: Светлая витрина (Bright Magazine Cover) — для светлых кадров."""
    cat = meta.get("category", "gadgets")
    cat_label = CAT_LABEL.get(cat, cat)
    title = _clean(meta.get("title", "")).rstrip(".")
    size = _title_size(title, 92)
    desc = _trim(meta.get("summary", ""), 165)
    date = _date_ru(slug, meta)
    pills = _short_chips(meta, body, 3)
    pills_html = "".join(f'<div class="pill">{html.escape(p)}</div>' for p in pills)
    logo = _b64_asset(IMG / "geekovski-logo-color.svg", "image/svg+xml")
    img = photo_url(meta.get("cover", ""))

    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><style>{_base_css()}
.pin {{ width:1000px; height:1500px; background:#FFFFFF; display:flex; flex-direction:column; }}
.top {{
  padding:42px 52px 18px; display:flex; align-items:center; justify-content:space-between;
}}
.top img {{ height:42px; display:block; }}
.cat {{
  background:#DCE7FF; color:#214FBD; padding:12px 22px; border-radius:12px;
  font-size:20px; font-weight:700; letter-spacing:.08em; text-transform:uppercase;
}}
.stage {{
  flex:1; min-height:540px; width:100%; display:flex; align-items:center; justify-content:center;
  padding:16px 36px; background:#FFFFFF;
}}
.stage img {{ width:100%; height:100%; object-fit:contain; }}
.content {{
  flex:none; background:#F1F4F9; border-top:1.5px solid #C1CCDF;
  padding:40px 52px 38px; display:flex; flex-direction:column;
}}
.hook {{
  display:inline-flex; align-self:flex-start;
  background:#214FBD; color:#FFFFFF; padding:9px 18px; border-radius:10px;
  font-size:20px; font-weight:700; letter-spacing:.06em; text-transform:uppercase;
  margin-bottom:18px;
}}
h1 {{
  font-family:'Sofia Sans Extra Condensed', sans-serif;
  font-weight:800; font-size:{size}px; line-height:1.0; color:#152B50;
  text-transform:uppercase; letter-spacing:-0.015em; margin-bottom:18px;
}}
h1 span {{ color:#214FBD; }}
.desc {{ font-size:29px; line-height:1.4; color:#4A5D7B; font-weight:500; }}
.pills {{ display:flex; flex-wrap:wrap; gap:10px; margin-top:24px; }}
.pill {{
  background:#FFFFFF; border:1.5px solid #C1CCDF; color:#152B50;
  padding:12px 20px; border-radius:12px; font-size:21px; font-weight:700;
}}
.bottom-bar {{
  background:#214FBD; color:#FFFFFF; padding:26px 52px;
  display:flex; align-items:center; justify-content:space-between;
  font-size:24px; font-weight:700; letter-spacing:.02em;
}}
.bottom-bar .go {{
  background:#FFFFFF; color:#214FBD; padding:12px 24px; border-radius:10px; font-size:22px; font-weight:800;
}}
</style></head><body>
<div class="pin">
  <div class="top">
    <img src="{logo}">
    <div class="cat">{html.escape(cat_label)}</div>
  </div>
  <div class="stage"><img src="{img}"></div>
  <div class="content">
    <div class="hook">{html.escape((date + ' · ') if date else '')}Разбор редакции</div>
    <h1>{_accent_title(title)}</h1>
    <div class="desc">{_esc_nbsp(desc)}</div>
    {f'<div class="pills">{pills_html}</div>' if pills_html else ''}
  </div>
  <div class="bottom-bar">
    <span>Полный разбор и детали</span>
    <span class="go">geekovski.ru →</span>
  </div>
</div></body></html>"""


def render_e(slug: str, meta: dict[str, str], body: str) -> str:
    """Концепт Д: Баттл-карточка VS для сравнений."""
    cat = meta.get("category", "ai")
    cat_label = CAT_LABEL.get(cat, cat)
    title = _clean(meta.get("title", "")).rstrip(".")
    vs = _parse_vs_data(title, meta, body)
    if not vs:
        return render_b(slug, meta, body)
    size = _title_size(title, 88)
    logo = _b64_asset(IMG / "geekovski-logo-light.svg", "image/svg+xml")
    img = photo_url(meta.get("cover", ""))

    def col_html(side: dict, win: bool) -> str:
        stats = "".join(
            f'<div class="stat"><b>{html.escape(k)}</b><span>{html.escape(v)}</span></div>'
            for k, v in side["stats"]
        )
        cls = "col col--win" if win else "col"
        return (
            f'<div class="{cls}"><div class="col__badge">{html.escape(side["badge"])}</div>'
            f'<h2>{html.escape(side["name"])}</h2>{stats}</div>'
        )

    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><style>{_base_css()}
.pin {{ width:1000px; height:1500px; background:#F1F4F9; padding:42px 48px; display:flex; flex-direction:column; }}
.top {{ display:flex; align-items:center; justify-content:space-between; margin-bottom:22px; }}
.top img {{ height:40px; display:block; }}
.tag {{
  background:#214FBD; color:#FFFFFF; padding:11px 22px; border-radius:12px;
  font-size:20px; font-weight:700; letter-spacing:.08em; text-transform:uppercase;
}}
h1 {{
  font-family:'Sofia Sans Extra Condensed', sans-serif;
  font-weight:800; font-size:{size}px; line-height:1.0; color:#152B50;
  text-transform:uppercase; letter-spacing:-0.015em; margin-bottom:20px;
}}
h1 span {{ color:#214FBD; }}
.art {{
  flex:1; min-height:360px; width:100%; border-radius:20px; overflow:hidden;
  border:1.5px solid #C1CCDF; margin-bottom:22px;
  box-shadow:0 14px 32px rgba(21,43,80,.14);
}}
.art img {{
  width:100%; height:100%; object-fit:cover; object-position:center 48%;
  filter:brightness(1.22) contrast(1.06) saturate(1.14);
}}
.vs-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:20px; flex:none; }}
.col {{
  background:#FBFCFE; border:1.5px solid #C1CCDF; border-radius:20px;
  padding:24px 24px 20px; display:flex; flex-direction:column;
}}
.col--win {{
  background:#FFFFFF; border:3px solid #214FBD;
  box-shadow:0 14px 34px rgba(33,79,189,.12);
}}
.col__badge {{
  align-self:flex-start; background:#DCE7FF; color:#152B50;
  padding:7px 14px; border-radius:8px; font-size:18px; font-weight:700;
  letter-spacing:.05em; text-transform:uppercase; margin-bottom:12px;
}}
.col--win .col__badge {{ background:#214FBD; color:#FFFFFF; }}
.col h2 {{
  font-family:'Sofia Sans Extra Condensed', sans-serif;
  font-size:54px; font-weight:800; line-height:1.0; color:#152B50;
  text-transform:uppercase; margin-bottom:14px;
}}
.stat {{ padding:13px 0; border-top:1px solid #C1CCDF; }}
.stat b {{ display:block; font-size:27px; color:#152B50; font-weight:800; margin-bottom:2px; }}
.col--win .stat b {{ color:#214FBD; }}
.stat span {{ font-size:20px; color:#4A5D7B; font-weight:500; }}
.cta-bar {{
  margin-top:22px; background:#214FBD; color:#FFFFFF; border-radius:18px;
  padding:22px 30px; display:flex; align-items:center; justify-content:space-between;
  font-size:23px; font-weight:700;
  box-shadow:0 10px 24px rgba(33,79,189,.25);
}}
.cta-bar .url {{ background:#FFFFFF; color:#214FBD; padding:10px 20px; border-radius:10px; font-weight:800; }}
</style></head><body>
<div class="pin">
  <div class="top">
    <img src="{logo}">
    <div class="tag">{html.escape(cat_label)} · Сравнение</div>
  </div>
  <h1>{_accent_title(title)}</h1>
  <div class="art"><img src="{img}"></div>
  <div class="vs-grid">
    {col_html(vs['left'], False)}
    {col_html(vs['right'], True)}
  </div>
  <div class="cta-bar">
    <span>Таблица и полный разбор →</span>
    <span class="url">geekovski.ru</span>
  </div>
</div></body></html>"""


RENDERERS = {
    "a": render_a,
    "b": render_b,
    "c": render_c,
    "d": render_d,
    "e": render_e,
}


def render(slug: str, meta: dict[str, str], body: str = "", template: str = "auto",
           out_jpg: pathlib.Path | None = None) -> pathlib.Path:
    tpl = pick_template(slug, meta, body, template)
    html_doc = RENDERERS[tpl](slug, meta, body)
    OUT.mkdir(exist_ok=True)
    page = OUT / f"{slug}.html"
    page.write_text(html_doc, encoding="utf-8")
    png = OUT / f"{slug}.png"
    subprocess.run(
        [
            CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
            "--allow-file-access-from-files",
            "--force-device-scale-factor=2",
            f"--user-data-dir=/tmp/ch_pin2_{slug[:10]}", "--hide-scrollbars",
            "--virtual-time-budget=4000", "--window-size=1000,1500",
            f"--screenshot={png}", page.as_uri(),
        ],
        check=True, capture_output=True,
    )
    jpg = out_jpg or (IMG / f"{slug}-pin.jpg")
    jpg.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(png) as im:
        rgb = im.convert("RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
        rgb.save(jpg, "JPEG", quality=JPEG_QUALITY, subsampling=0, optimize=True)
    return jpg


def write_pin(path: pathlib.Path, text: str, slug: str) -> None:
    line = f"pin: /assets/img/{slug}-pin.jpg"
    if re.search(r"^pin:", text, re.M):
        text = re.sub(r"^pin:.*$", line, text, count=1, flags=re.M)
    elif re.search(r"^cover:", text, re.M):
        text = re.sub(r"^(cover:.*)$", r"\1\n" + line, text, count=1, flags=re.M)
    else:
        text = text.replace("---\n\n", "---\n", 1)
        text = re.sub(r"^\n---\n", "\n---\n" + line + "\n", text, count=1)
    path.write_text(text, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--template", default="auto", choices=["auto", "a", "b", "c", "d", "e"])
    ap.add_argument("--out", default=None, help="явный путь JPG (для одного файла)")
    ap.add_argument("--no-write", action="store_true", help="не менять pin: во frontmatter")
    a = ap.parse_args()
    IMG.mkdir(parents=True, exist_ok=True)
    made = 0
    for f in sorted((ROOT / "content" / "posts").glob("*.md")):
        slug = f.stem
        if a.only and a.only not in slug:
            continue
        meta, body, text = read_post(f)
        if meta.get("kind") in ("digest", "calendar"):
            continue
        if not meta.get("cover"):
            print("нет cover, пропуск:", slug)
            continue
        target = pathlib.Path(a.out) if a.out else (IMG / f"{slug}-pin.jpg")
        if target.exists() and not a.force:
            if not meta.get("pin") and not a.no_write:
                write_pin(f, text, slug)
            continue
        tpl = pick_template(slug, meta, body, a.template)
        jpg = render(slug, meta, body, tpl, target)
        if not a.no_write:
            write_pin(f, text, slug)
        made += 1
        print(f"pin [{tpl}]:", slug, jpg.stat().st_size // 1024, "КБ")
    print("сделано:", made)


if __name__ == "__main__":
    main()
