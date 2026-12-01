#!/usr/bin/env python3
"""Публикация статей GEEKOVSKI в Telegram-канал.

Работает через Bot API: бот добавлен в канал админом с правом публикации,
никаких браузерных сессий и входа в аккаунт автора. Статья живёт на сайте,
в канал уходит обложка + короткая подпись со ссылкой (не копия текста).

Примеры:
    # проверить токен, канал и права бота (ничего не публикует)
    python3 tools/tg_publish.py --check

    # посмотреть, что уйдёт в пост
    python3 tools/tg_publish.py --slug 2026-11-30-2100-honor-x90-pro-max-13500-mah --dry-run

    # опубликовать сейчас
    python3 tools/tg_publish.py --slug <slug> --post

    # поставить в очередь на 15 ноября, 10:00
    python3 tools/tg_publish.py --slug <slug> --at "2026-11-15 10:00"

    # разослать всё, что уже наступило (это дёргает крон)
    python3 tools/tg_publish.py --flush-queue

Ключи берутся из окружения, а в кроне — из профиля:
    TG_CHANNEL_TOKEN — токен бота из @BotFather
    TG_CHANNEL_ID    — @хэндл канала или числовой -100… id

У Bot API нет отложенной публикации (в отличие от VK publish_date), поэтому
--at кладёт пост в content/tg/queue.json, а --flush-queue отправляет то, чей
срок наступил. Крон вызывает --flush-queue каждые 5–10 минут.
"""

import argparse
import json
import mimetypes
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from typing import NoReturn, Optional

ROOT = pathlib.Path(__file__).resolve().parents[1]
POSTS = ROOT / "content" / "posts"
TG_DIR = ROOT / "content" / "tg"
STATE = TG_DIR / "posted.json"
QUEUE = TG_DIR / "queue.json"
SITE = "https://geekovski.ru"
# TG_API_BASE существует только для локальных тестов (заглушка вместо Bot API).
API_BASE = "https://api.telegram.org"
CAPTION_LIMIT = 1024
TEXT_LIMIT = 4096

CAT_TAGS = {
    "ai": ["нейросети", "ИИ"],
    "gadgets": ["гаджеты", "технологии"],
    "xbox": ["Xbox", "игры"],
    "switch": ["Nintendo", "игры"],
    "playstation": ["PlayStation", "игры"],
    "pc": ["PC", "игры"],
    "vr": ["VR"],
    "kino": ["кино"],
    "serialy": ["сериалы"],
}

# У дайджестов (утро/вечер/неделя/отчёт) рубрики в frontmatter нет — им
# достаётся свой тег, иначе пост уходит в канал вообще без хештегов.
DIGEST_TAG = "дайджест"

# Служебные латинские слова в заголовках — мусор в хештегах.
STOP_TAGS = {"the", "and", "for", "pro", "max", "vs", "new", "you", "app"}


def die(msg: str, code: int = 1) -> NoReturn:
    sys.stdout.flush()
    print(f"✗ {msg}", file=sys.stderr)
    sys.exit(code)


def load_profile_env():
    """Крон запускает скрипт в чистом окружении — добираем ключи из профиля."""
    path = pathlib.Path.home() / ".hermes" / "profiles" / "geekovski" / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip("'\"")
        if k and not os.environ.get(k):
            os.environ[k] = v


def parse_frontmatter(path: pathlib.Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    meta = {}
    if raw.startswith("---"):
        try:
            _, fm, _ = raw.split("---", 2)
        except ValueError:
            die(f"битый frontmatter: {path}")
        for line in fm.strip().splitlines():
            if ":" not in line or line.lstrip().startswith("#"):
                continue
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    meta.setdefault("slug", path.stem)
    return meta


def first_sentence(text: str, limit: int = 240) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    m = re.search(r"^(.{40,%d}?[.!?…])(\s|$)" % limit, text)
    return m.group(1) if m else text[:limit].rstrip()


def esc(text: str) -> str:
    """Экранирование под parse_mode=HTML: Telegram не прощает голые < и &."""
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def hashtags(meta: dict) -> str:
    """Теги: рубрика + имя бренда из заголовка.

    Бренд берём ОДНИМ токеном, первым латинским: «Stellar Blade на Switch 2»
    иначе рассыпается в #Stellar #Blade, а это мусорные теги. Тегов всего до
    четырёх — Telegram не поощряет гирлянды.
    """
    cat = (meta.get("category") or "").strip().lower()
    tags = list(CAT_TAGS.get(cat, [DIGEST_TAG]))
    for word in re.findall(r"[A-Za-z][A-Za-z0-9&]{1,15}", meta.get("title", "")):
        if word.lower() in STOP_TAGS:
            continue
        tag = word.replace("&", "")
        if tag and tag not in tags:
            tags.append(tag)
            break
    out = []
    for t in tags[:4]:
        t = re.sub(r"\s+", "", t)
        if t and f"#{t}" not in out:
            out.append(f"#{t}")
    return " ".join(out)


def article_url(meta: dict) -> str:
    canonical = meta.get("canonical") or meta.get("url")
    return canonical or f"{SITE}/{meta['slug']}.html"


def cover_file(meta: dict):
    """Локальный файл обложки.

    В frontmatter cover пишется как URL-путь сайта (`/assets/img/x.jpg`), а
    исходники лежат в `static/img/x.jpg` (сборка раскладывает их в
    `docs/assets/img`). Отсюда несколько кандидатов, иначе blurb с сайта
    уходит не файлом, а ссылкой.
    """
    cover = (meta.get("cover") or "").strip()
    if not cover:
        return None
    p = pathlib.Path(cover)
    if p.is_absolute() and p.exists():
        return p
    rel = cover.lstrip("/")
    stripped = re.sub(r"^assets/", "", rel)
    for cand in (ROOT / "static" / rel, ROOT / "static" / stripped,
                 ROOT / "docs" / rel, ROOT / "docs" / stripped):
        if cand.exists():
            return cand
    return None


def cover_url(meta: dict) -> str:
    cover = (meta.get("cover") or "").strip()
    if not cover:
        return ""
    return cover if cover.startswith("http") else SITE + cover


def build_caption(meta: dict) -> str:
    """Короткий пост: заголовок, первая мысль, три тезиса, ссылка, хештеги."""
    title = meta.get("title", "").strip()
    summary = first_sentence(meta.get("summary", ""))
    tldr = [p.strip() for p in meta.get("tldr", "").split("|") if p.strip()]
    url = article_url(meta)
    tags = hashtags(meta)

    def render(bullets: int) -> str:
        parts = []
        if title:
            parts.append(f"<b>{esc(title)}</b>")
        if summary:
            parts.append(esc(summary))
        if bullets and tldr:
            bullets_text = "\n".join("• " + esc(p) for p in tldr[:bullets])
            if bullets_text:
                parts.append(bullets_text)
        parts.append(f'<a href="{esc(url)}">Читать целиком на geekovski.ru</a>')
        if tags:
            parts.append(esc(tags))
        return re.sub(r"\n{3,}", "\n\n", "\n\n".join(parts)).strip()

    # Подпись к фото — максимум 1024 символа. Сначала режем тезисы, потом
    # (крайний случай) текст уходит отдельным сообщением — см. main().
    for bullets in (3, 2, 1, 0):
        caption = render(bullets)
        if len(caption) <= CAPTION_LIMIT:
            return caption
    return render(0)[:CAPTION_LIMIT].rstrip()


def build_full_text(meta: dict) -> str:
    """Полный текст поста для отправки сообщением (когда подпись не влезла)."""
    title = esc(meta.get("title", "").strip())
    summary = esc(meta.get("summary", "").strip())
    tldr = [p.strip() for p in meta.get("tldr", "").split("|") if p.strip()]
    url = article_url(meta)
    tags = hashtags(meta)
    parts = [f"<b>{title}</b>" if title else ""]
    if summary:
        parts.append(summary)
    if tldr:
        parts.append("\n".join("• " + esc(p) for p in tldr[:5]).rstrip())
    parts.append(f'<a href="{esc(url)}">Читать целиком на geekovski.ru</a>')
    if tags:
        tags = esc(tags)
    parts.append(tags)
    return "\n\n".join(x for x in parts if x)[:TEXT_LIMIT]


# В репозитории живёт Python 3.9 (сборка сайта), поэтому Optional, а не `dict | None`.
def api(method: str, token: str, fields: Optional[dict] = None, files: Optional[dict] = None):
    """Вызов Bot API. files = {'photo': pathlib.Path} → multipart, иначе JSON."""
    base = os.environ.get("TG_API_BASE", API_BASE)
    url = f"{base}/bot{token}/{method}"
    if files:
        boundary = "----geekovski" + uuid.uuid4().hex
        body = bytearray()
        for k, v in (fields or {}).items():
            body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        for k, path in files.items():
            ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; "
                     f"filename=\"{path.name}\"\r\nContent-Type: {ctype}\r\n\r\n").encode()
            body += path.read_bytes() + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(url, data=bytes(body), headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "geekovski-blog/1.0 (+https://geekovski.ru)",
        })
    else:
        data = urllib.parse.urlencode({k: v for k, v in (fields or {}).items() if v is not None}).encode()
        req = urllib.request.Request(url, data=data, headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "geekovski-blog/1.0 (+https://geekovski.ru)",
        })

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            raw = e.read().decode(errors="ignore")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"ok": False, "description": raw[:300], "error_code": e.code}
            # 429 — лимит запросов: ждём столько, сколько просят, и повторяем.
            if payload.get("error_code") == 429 and attempt < 2:
                time.sleep(int(payload.get("parameters", {}).get("retry_after", 5)) + 1)
                continue
            return payload
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            return {"ok": False, "description": f"сеть: {e}", "error_code": -1}
    return {"ok": False, "description": "запрос не выполнен", "error_code": -1}


def explain_error(payload: dict) -> str:
    code = payload.get("error_code")
    desc = payload.get("description", "")
    hints = {
        400: "чаще всего: неверный TG_CHANNEL_ID, бот не добавлен в канал, "
             "или подпись длиннее лимита",
        401: "токен не принят: скопирован с ошибкой или отозван через @BotFather",
        403: "бот в канале, но без прав: нужен админ с правом «Публикация сообщений» "
             "(для фото — ещё и «Редактирование»/«Отправка медиа»)",
        404: "бот не найден по токену",
        429: "лимиты Bot API: повтор безопасен, но не чаще retry_after",
    }
    hint = hints.get(code, "")
    return f"Telegram API {code}: {desc}" + (f"\n→ {hint}" if hint else "")


def load_json(path: pathlib.Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_json(path: pathlib.Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def credentials(args) -> tuple:
    token = args.token or os.environ.get("TG_CHANNEL_TOKEN", "")
    chat = args.chat or os.environ.get("TG_CHANNEL_ID", "")
    if not token:
        die("нет токена: задай TG_CHANNEL_TOKEN в ~/.hermes/profiles/geekovski/.env или передай --token")
    if not chat:
        die("нет канала: задай TG_CHANNEL_ID (@хэндл или -100…) или передай --chat")
    return token, chat


def send(token: str, chat: str, text: str, photo=None):
    """Фото + подпись, либо просто сообщение. Возвращает dict ответа Bot API.

    photo может быть pathlib.Path (грузим файл multipart) или строкой-URL
    (Telegram скачает обложку сам, лимит 5 МБ).
    """
    fields = {"chat_id": chat, "parse_mode": "HTML"}
    if photo:
        fields["caption"] = text
        if isinstance(photo, str):
            fields["photo"] = photo
            return api("sendPhoto", token, fields=fields)
        return api("sendPhoto", token, fields=fields, files={"photo": photo})
    fields["text"] = text
    fields["disable_web_page_preview"] = "true"
    return api("sendMessage", token, fields=fields)


def do_check(token: str, chat: str):
    me = api("getMe", token)
    if not me.get("ok"):
        die(explain_error(me))
    bot = me["result"]
    print(f"— бот: @{bot.get('username')} ({bot.get('first_name')})")

    info = api("getChat", token, fields={"chat_id": chat})
    if not info.get("ok"):
        die(explain_error(info) + "\n→ канал должен существовать, а бот — быть в нём участником")
    c = info["result"]
    print(f"— канал: {c.get('title')} · @{c.get('username') or '—'} · id {c.get('id')}")

    member = api("getChatMember", token, fields={"chat_id": chat, "user_id": bot["id"]})
    if not member.get("ok"):
        die(explain_error(member))
    m = member["result"]
    status = m.get("status")
    rights = m.get("can_post_messages")
    print(f"— статус бота в канале: {status} · право публикации: {rights}")
    if status not in ("administrator", "creator") or rights is False:
        die("бот не может публиковать: сделай его админом канала с правом «Публикация сообщений»")
    print("\n✓ токен, канал и права в порядке — можно постить (`--slug <slug> --post`)")


def queue_add(item: dict):
    q = load_json(QUEUE)
    q.setdefault("items", [])
    q["items"] = [x for x in q["items"] if x["slug"] != item["slug"]]
    q["items"].append(item)
    q["items"].sort(key=lambda x: x["at"])
    save_json(QUEUE, q)


def flush_queue(token: str, chat: str):
    q = load_json(QUEUE)
    items = q.get("items", [])
    if not items:
        print("очередь пуста")
        return 0
    now = datetime.now()
    state = load_json(STATE)
    left, sent = [], 0
    for item in items:
        due = datetime.strptime(item["at"], "%Y-%m-%d %H:%M")
        if due > now:
            left.append(item)
            continue
        photo = pathlib.Path(item["photo"]) if item.get("photo") else None
        if photo and not photo.exists():
            photo = None
        res = send(token, chat or item["chat"], item["text"], photo)
        if not res.get("ok"):
            sys.stderr.write(f"✗ {item['slug']}: {explain_error(res)}\n")
            left.append(item)  # не теряем: попробуем на следующем тике
            continue
        msg = res["result"]
        chat_info = msg.get("chat") or {}
        state[item["slug"]] = {
            "message_id": msg.get("message_id"),
            "chat": chat_info.get("username") or str(chat_info.get("id")),
            "url": f"https://t.me/{chat_info.get('username')}/{msg.get('message_id')}"
            if chat_info.get("username") else "",
            "article": item.get("url"),
            "published_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "text": item["text"],
        }
        sent += 1
        print(f"✓ отправлено: {item['slug']}")
    save_json(STATE, state)
    save_json(QUEUE, {"items": left})
    print(f"итого отправлено: {sent}, осталось в очереди: {len(left)}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Публикация статьи GEEKOVSKI в Telegram-канал")
    ap.add_argument("--slug", help="слаг статьи из content/posts (без .md)")
    ap.add_argument("--post", action="store_true", help="реально отправить в канал")
    ap.add_argument("--dry-run", action="store_true", help="только показать пост и параметры")
    ap.add_argument("--at", help='отложить до "2026-11-15 10:00" (МСК): пост уйдёт в очередь')
    ap.add_argument("--text-file", help="txt с готовой подписью (перебивает автогенерацию)")
    ap.add_argument("--no-photo", action="store_true", help="отправить без обложки")
    ap.add_argument("--url", help="переопределить ссылку на статью")
    ap.add_argument("--chat", help="канал (по умолчанию TG_CHANNEL_ID)")
    ap.add_argument("--token", help="токен бота (по умолчанию TG_CHANNEL_TOKEN)")
    ap.add_argument("--force", action="store_true", help="публиковать, даже если слаг уже в posted.json")
    ap.add_argument("--check", action="store_true", help="проверить токен, канал и права бота")
    ap.add_argument("--flush-queue", action="store_true", help="отправить всё, что уже наступило в очереди")
    args = ap.parse_args()

    load_profile_env()
    if args.check:
        token, chat = credentials(args)
        do_check(token, chat)
        return 0
    if args.flush_queue:
        token = args.token or os.environ.get("TG_CHANNEL_TOKEN", "")
        if not token:
            die("нет токена: задай TG_CHANNEL_TOKEN в ~/.hermes/profiles/geekovski/.env")
        return flush_queue(token, args.chat or os.environ.get("TG_CHANNEL_ID", ""))

    if not args.slug:
        die("нужен --slug (или --check / --flush-queue)")

    path = POSTS / f"{args.slug}.md"
    if not path.exists():
        die(f"нет файла статьи: {path}")
    meta = parse_frontmatter(path)
    if args.url:
        meta["canonical"] = args.url

    slug = meta["slug"]
    url = article_url(meta)
    caption = build_caption(meta)
    if args.text_file:
        caption = pathlib.Path(args.text_file).read_text(encoding="utf-8").strip()

    photo = None if args.no_photo else cover_file(meta)
    photo_url = "" if args.no_photo else cover_url(meta)
    if photo is None and photo_url and not args.no_photo and args.post:
        # Обложки нет локально — отдаём URL, Telegram скачает сам (лимит 5 МБ).
        image_ref = photo_url
    elif photo is not None:
        image_ref = photo
    else:
        image_ref = None

    state = load_json(STATE)
    if slug in state and not args.force and not args.dry_run and not args.at:
        done = state[slug]
        die(f"«{slug}» уже опубликован {done.get('published_at')}: {done.get('url', '')}\n"
            "нужно продублировать — добавь --force")

    print(f"— пост в Telegram: {slug}")
    print(f"— ссылка на статью: {url}")
    print(f"— обложка: {photo if photo else (photo_url or 'нет')}")
    print(f"— длина подписи: {len(caption)} символов (лимит {CAPTION_LIMIT})")
    if args.at:
        print(f"— отложено до: {args.at} МСК")
    print("\n" + "=" * 60)
    print(caption)
    print("=" * 60 + "\n")

    if args.dry_run or not (args.post or args.at):
        print("dry-run: в Telegram ничего не отправлено. Для публикации добавь --post")
        return 0

    token, chat = credentials(args)

    if args.at:
        try:
            datetime.strptime(args.at, "%Y-%m-%d %H:%M")
        except ValueError:
            die('формат --at: "2026-11-15 10:00"')
        queue_add({
            "slug": slug, "text": caption, "url": url, "chat": chat,
            "photo": str(photo) if photo else "", "at": args.at,
            "added_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        print(f"→ в очереди до {args.at} МСК. Отправку делает `--flush-queue` (крон).")
        return 0

    # Длинный пост: подпись обрезана — текст уходит отдельным сообщением после фото.
    over = len(build_full_text(meta)) > len(caption) + 20 and len(caption) >= CAPTION_LIMIT - 5

    res = send(token, chat, caption, image_ref)
    if not res.get("ok"):
        die(explain_error(res))
    msg = res["result"]
    username = msg.get("chat", {}).get("username")
    link = f"https://t.me/{username}/{msg['message_id']}" if username else ""
    print(("Опубликовано: " if not args.at else "Отложено: ") + (link or f"message_id {msg['message_id']}"))

    if over:
        full = build_full_text(meta)
        res2 = api("sendMessage", token, fields={
            "chat_id": chat, "text": full, "parse_mode": "HTML",
            "disable_web_page_preview": "true",
            "reply_to_message_id": msg["message_id"],
        })
        if not res2.get("ok"):
            sys.stderr.write("✗ полный текст не ушёл: " + explain_error(res2) + "\n")

    state[slug] = {
        "message_id": msg.get("message_id"),
        "chat": username or str(msg.get("chat", {}).get("id")),
        "url": link,
        "article": url,
        "published_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "text": caption,
    }
    save_json(STATE, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
