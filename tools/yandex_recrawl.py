#!/usr/bin/env python3
"""Отправка страниц на переобход в Яндекс.Вебмастер.

    python3 tools/yandex_recrawl.py --dry-run        # показать очередь, ничего не отправлять
    python3 tools/yandex_recrawl.py --limit 10       # отправить до 10 адресов
    python3 tools/yandex_recrawl.py --no-metrika     # без страниц из Яндекс.Метрики
    python3 tools/yandex_recrawl.py --no-hubs        # без приоритетных хабов
    python3 tools/yandex_recrawl.py --only 2026-11-24-2100-tarkov-unity-6

Берёт токен и host_id из ~/.hermes/profiles/geekovski/analytics.json (его пишет
tools/yandex_auth.py). Очередь формируется в порядке приоритета без дубликатов:
ключевые хабы → посещаемые страницы из Метрики → свежие статьи за 30 дней.

Про 504: API Вебмастера умеет отвечать 504 на recrawl/queue, пока остальные методы
работают. Скрипт делает три попытки с паузой; если не пробилось — печатает адреса
списком, чтобы отправить их кнопкой в кабинете.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
POSTS = ROOT / "content" / "posts"
DOCS = ROOT / "docs"
CONF = pathlib.Path.home() / ".hermes" / "profiles" / "geekovski" / "analytics.json"
SITE = "https://geekovski.ru"
ALLOWED_HOSTS = {"geekovski.ru", "www.geekovski.ru"}
API = "https://api.webmaster.yandex.net/v4/user/%s/hosts/%s"
METRIKA_API = "https://api-metrika.yandex.net/stat/v1/data"
SENT = ROOT / "content" / "yandex" / "recrawl.json"
SERVICE = re.compile(r"(?:^|/)(?:\d{4}-\d{2}-\d{2}-)?(?:otchet|vecher|utro|kalendar)$")

# Приоритетные хабы и разделы сайта (программная замена «Обхода по счётчикам»).
HUB_URLS = [
    "/",
    "/archive/",
    "/archive/2026-12/",
    "/archive/2026-11/",
    "/ai/",
    "/pc/",
    "/xbox/",
    "/playstation/",
    "/switch/",
    "/vr/",
    "/gadgets/",
    "/kino/",
    "/serialy/",
    "/calendar/",
    "/about.html",
    "/avtory/",
]


def conf() -> dict:
    if not CONF.exists():
        raise SystemExit("нет %s — сначала tools/yandex_auth.py" % CONF)
    return json.loads(CONF.read_text(encoding="utf-8"))


def _http_err_tail(exc: urllib.error.HTTPError, limit: int = 160) -> str:
    """Безопасно извлекает короткий фрагмент тела ответа при HTTPError."""
    try:
        raw = exc.read().decode("utf-8", "replace")
    except Exception:
        raw = ""
    return " ".join(raw.split())[:limit]


def call(token: str, url: str, payload: dict | None = None, method="GET"):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "OAuth " + token,
        "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode() or "{}")


def normalize_url(raw: str) -> str | None:
    """Приводит URL или путь к виду https://geekovski.ru/... без query и якоря."""
    s = (raw or "").strip()
    if not s:
        return None
    parts = urllib.parse.urlsplit(s)
    if parts.scheme or parts.netloc:
        if parts.netloc.lower() not in ALLOWED_HOSTS:
            return None
        path = parts.path or "/"
    else:
        path = parts.path
        if not path:
            return None
        if not path.startswith("/"):
            path = "/" + path
    # Отсеиваем явно битые строки из отчётов (например, фрагменты XML/HTML).
    if any(ch in path for ch in (" ", "<", ">", '"', "'")):
        return None
    return SITE + path


def _exists_in_docs(path: str) -> bool:
    """Проверяет, существует ли соответствующий HTML-файл в каталоге docs/."""
    rel = path.lstrip("/")
    if not rel:
        return (DOCS / "index.html").is_file()
    target = DOCS / rel
    if path.endswith("/"):
        return (target / "index.html").is_file()
    return target.is_file()


def sitemap_url_set() -> set[str]:
    """Читает docs/sitemap.xml (если есть) и возвращает множество URL из <loc>."""
    sm = DOCS / "sitemap.xml"
    if not sm.exists():
        return set()
    try:
        root = ET.parse(sm).getroot()
    except ET.ParseError:
        return set()
    urls: set[str] = set()
    for elem in root.iter():
        # Берём только <loc> из пространства имён sitemap, исключая <image:loc>.
        if elem.tag in ("loc", "{http://www.sitemaps.org/schemas/sitemap/0.9}loc") and elem.text:
            norm = normalize_url(elem.text)
            if norm:
                urls.add(norm)
    return urls


def metrika_urls(
    token: str | None,
    counter_id: int | str | None,
    allowed_urls: set[str],
    days: int = 14,
) -> list[str]:
    """Возвращает топ посещаемых URL из Яндекс.Метрики за последние days дней."""
    if not token or not counter_id:
        print("предупреждение: в analytics.json нет metrika_token/counter_id — Метрика пропущена")
        return []
    to = dt.date.today()
    frm = to - dt.timedelta(days=max(days - 1, 0))
    params = urllib.parse.urlencode({
        "ids": counter_id,
        "metrics": "ym:pv:pageviews",
        "dimensions": "ym:pv:URLPathFull",
        "sort": "-ym:pv:pageviews",
        "limit": 100,
        "date1": frm.isoformat(),
        "date2": to.isoformat(),
    })
    req = urllib.request.Request(
        f"{METRIKA_API}?{params}",
        headers={"Authorization": "OAuth " + token},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        tail = _http_err_tail(exc, 120)
        print("предупреждение: Метрика ответила HTTP %s%s" % (exc.code, f" ({tail})" if tail else ""))
        return []
    except Exception as exc:
        print("предупреждение: не удалось опросить Метрику (%s)" % str(exc)[:80])
        return []

    result: list[str] = []
    seen: set[str] = set()
    for row in data.get("data") or []:
        dims = row.get("dimensions") or []
        if not dims:
            continue
        raw_path = dims[0].get("name") or ""
        norm = normalize_url(raw_path)
        if not norm or norm in seen:
            continue
        if allowed_urls:
            if norm not in allowed_urls:
                continue
        else:
            path = urllib.parse.urlsplit(norm).path or "/"
            if not _exists_in_docs(path):
                continue
        seen.add(norm)
        result.append(norm)
    return result


def _has_sitemap(data: dict, target_url: str) -> bool:
    """Проверяет, присутствует ли sitemap.xml в ответе Вебмастера."""
    for item in data.get("sitemaps") or []:
        if isinstance(item, dict):
            sm_url = item.get("sitemap_url") or item.get("url") or ""
        else:
            sm_url = str(item)
        if sm_url == target_url or sm_url.rstrip("/").endswith("/sitemap.xml"):
            return True
    return False


def ensure_sitemap(token: str, uid: str, hid: str, dry_run: bool = False) -> str:
    """Проверяет наличие sitemap.xml в Вебмастере и добавляет его при отсутствии.

    Проверяет оба эндпоинта: /user-added-sitemaps и /sitemaps. При dry_run=True
    изменяющий POST не выполняется.
    """
    base = API % (uid, hid)
    target_sm = SITE + "/sitemap.xml"
    errors: list[str] = []
    for ep in ("/user-added-sitemaps", "/sitemaps"):
        try:
            _, cur = call(token, base + ep)
            if _has_sitemap(cur, target_sm):
                return "sitemap уже в кабинете"
        except urllib.error.HTTPError as exc:
            tail = _http_err_tail(exc)
            errors.append(f"{ep}: HTTP {exc.code}" + (f" ({tail})" if tail else ""))
        except Exception as exc:
            errors.append(f"{ep}: {str(exc)[:60]}")

    if dry_run:
        if errors and len(errors) == 2:
            return "sitemap не проверен (dry-run): " + "; ".join(errors)
        return "sitemap отсутствует в кабинете (dry-run: POST пропущен)"

    try:
        status, _ = call(token, base + "/user-added-sitemaps", {"url": target_sm}, method="POST")
        return "sitemap добавлен (HTTP %s)" % status
    except urllib.error.HTTPError as exc:
        tail = _http_err_tail(exc)
        suffix = f" ({tail})" if tail else ""
        if exc.code in (502, 503, 504):
            return "sitemap не добавился: Яндекс отдаёт HTTP %s%s" % (exc.code, suffix)
        return "sitemap: HTTP %s%s" % (exc.code, suffix)
    except Exception as exc:
        return "sitemap: %s" % str(exc)[:80]


def sent_state() -> dict:
    if SENT.exists():
        try:
            return json.loads(SENT.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


def save_state(d: dict) -> None:
    SENT.parent.mkdir(parents=True, exist_ok=True)
    SENT.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def state_key(url: str) -> str:
    """Ключ для recrawl.json: slug для корневой статьи <slug>.html, иначе путь."""
    path = urllib.parse.urlsplit(url).path or "/"
    m = re.fullmatch(r"/([^/]+)\.html", path)
    if m and path != "/about.html":
        return m.group(1)
    return path


def _is_sent(url: str, done: dict) -> bool:
    """Проверяет, есть ли URL в истории отправок (по URL, пути или slug статьи)."""
    path = urllib.parse.urlsplit(url).path or "/"
    if url in done or path in done:
        return True
    m = re.fullmatch(r"/([^/]+)\.html", path)
    return bool(m and m.group(1) in done)


def frontmatter(path: pathlib.Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---"):
        return {}
    try:
        meta = {}
        for line in raw.split("---", 2)[1].splitlines():
            if ":" in line and not line.lstrip().startswith("#"):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        return meta
    except IndexError:
        return {}


def _recent_post_urls(days: int = 30) -> list[str]:
    """Возвращает полные URL свежих статей из content/posts/ от новых к старым."""
    today = dt.date.today()
    items: list[tuple[dt.date, str]] = []
    for path in sorted(POSTS.glob("*.md"), reverse=True):
        meta = frontmatter(path)
        slug = meta.get("slug") or path.stem
        if SERVICE.search(slug):
            continue
        if (meta.get("draft", "").lower() == "true"
                or meta.get("status") == "draft"
                or meta.get("kind") in ("digest", "calendar")):
            continue
        if not (DOCS / (slug + ".html")).exists():
            continue
        stamp = meta.get("date", "")
        try:
            when = dt.date.fromisoformat(stamp[:10])
        except ValueError:
            continue
        if (today - when).days > days:
            continue
        items.append((when, f"{SITE}/{slug}.html"))
    items.sort(reverse=True)
    return [url for _, url in items]


def queue(
    limit: int,
    *,
    use_hubs: bool = True,
    use_metrika: bool = True,
    metrika_token: str | None = None,
    counter_id: int | str | None = None,
    metrika_days: int = 14,
) -> list[str]:
    """Собирает очередь полных URL: хабы → Метрика → свежие статьи за 30 дней."""
    if use_metrika and metrika_token is None and counter_id is None and CONF.exists():
        try:
            cfg = json.loads(CONF.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
        metrika_token = cfg.get("metrika_token", "")
        counter_id = cfg.get("counter_id", "")

    done = sent_state()
    allowed_urls = sitemap_url_set()
    urls: list[str] = []
    seen: set[str] = set()

    def add(raw_url: str | None) -> None:
        norm = normalize_url(raw_url or "")
        if not norm or norm in seen or _is_sent(norm, done):
            return
        seen.add(norm)
        urls.append(norm)

    if use_hubs:
        for hub in HUB_URLS:
            hub_url = SITE + hub
            if (allowed_urls and hub_url in allowed_urls) or _exists_in_docs(hub):
                add(hub_url)

    if use_metrika:
        for u in metrika_urls(metrika_token, counter_id, allowed_urls, days=metrika_days):
            add(u)

    for u in _recent_post_urls(days=30):
        add(u)

    return urls[:max(limit, 0)]


def resolve_only(raw_items: list[str]) -> list[str]:
    """Преобразует аргументы --only (слаги, пути, URL) в уникальный список полных URL."""
    urls: list[str] = []
    seen: set[str] = set()
    for raw in raw_items:
        s = raw.strip()
        if not s:
            continue
        if s.startswith(("http://", "https://")) or s.startswith("/") or "/" in s:
            norm = normalize_url(s)
        elif s.endswith(".html"):
            norm = normalize_url("/" + s)
        elif (DOCS / (s + ".html")).is_file():
            norm = f"{SITE}/{s}.html"
        elif (DOCS / s / "index.html").is_file():
            norm = f"{SITE}/{s}/"
        else:
            norm = f"{SITE}/{s}.html"
        if not norm:
            raise SystemExit("некорректный адрес в --only: %s" % raw)
        if norm not in seen:
            seen.add(norm)
            urls.append(norm)
    return urls


def main() -> int:
    ap = argparse.ArgumentParser(description="Переобход страниц в Яндексе")
    ap.add_argument("--limit", type=int, default=10, help="сколько адресов отправить")
    ap.add_argument("--only", nargs="*", help="конкретные слаги, пути или URL")
    ap.add_argument("--no-metrika", action="store_true", help="не добавлять страницы из Яндекс.Метрики")
    ap.add_argument("--no-hubs", action="store_true", help="не добавлять приоритетные хабы")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    c = conf()
    token = c.get("webmaster_token")
    uid, hid = c.get("user_id"), c.get("host_id")
    if not (token and uid and hid):
        raise SystemExit("в analytics.json нет user_id/host_id — перезапусти tools/yandex_auth.py")

    # sitemap проверяем всегда (в --dry-run — только чтение без POST).
    print(ensure_sitemap(token, str(uid), hid, dry_run=a.dry_run))

    if a.only:
        urls = resolve_only(a.only)
    else:
        urls = queue(
            a.limit,
            use_hubs=not a.no_hubs,
            use_metrika=not a.no_metrika,
            metrika_token=c.get("metrika_token") or "",
            counter_id=c.get("counter_id") or "",
        )

    if not urls:
        print("очередь пуста: всё свежее уже отправлено")
        return 0

    print("к отправке: %d" % len(urls))
    for u in urls:
        print("  " + u)
    if a.dry_run:
        return 0

    state = sent_state()
    ok = 0
    already = 0
    try:
        _, q = call(token, API % (uid, hid) + "/recrawl/quota")
        rest = q.get("quota_remainder")
        print("квота на сегодня: %s" % rest)
        if isinstance(rest, int) and rest < len(urls):
            urls = urls[:rest]
            print("обрезаю до квоты: %d" % len(urls))
    except Exception as exc:
        print("квоту не спросил: %s" % exc)

    failed = []
    for u in urls:
        key = state_key(u)
        for attempt in (1, 2, 3):
            try:
                status, body = call(token, API % (uid, hid) + "/recrawl/queue",
                                    {"url": u}, method="POST")
                state[key] = {"at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                              "task": body.get("task_id"), "status": status}
                print("✓ %s" % key)
                ok += 1
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    print("лимит исчерпан, останавливаюсь")
                    save_state(state)
                    return 0
                if exc.code == 409:
                    # URL уже поставлен в очередь (URL_ALREADY_ADDED) — сохраняем без повторов.
                    state[key] = {"at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                  "task": None, "status": 409}
                    print("• %s (уже в очереди, HTTP 409)" % key)
                    already += 1
                    break
                if attempt == 3:
                    tail = _http_err_tail(exc, 100)
                    why = f"HTTP {exc.code}" + (f": {tail}" if tail else "")
                    failed.append((u, why))
                else:
                    time.sleep(2 * attempt)
            except Exception as exc:
                if attempt == 3:
                    failed.append((u, str(exc)[:80]))
                else:
                    time.sleep(2 * attempt)
        time.sleep(1)

    save_state(state)
    summary = "\nотправлено: %d" % ok
    if already:
        summary += " · уже в очереди (409): %d" % already
    print(summary)
    if failed:
        print("не пробилось (%d) — эти адреса отправь кнопкой в кабинете:" % len(failed))
        for u, why in failed:
            print("  %s  (%s)" % (u, why))
        print("  кабинет: https://webmaster.yandex.ru/site/indexing/reindex/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
