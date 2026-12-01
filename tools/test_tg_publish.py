#!/usr/bin/env python3
"""Проверка tools/tg_publish.py на локальной заглушке Bot API — без токена.

Поднимает HTTP-сервер, который притворяется api.telegram.org, и прогоняет
реальные сценарии публикатора: --check, отправку обложки multipart-ом,
антидубль по posted.json, постановку в очередь и --flush-queue.

    python3 tools/test_tg_publish.py

Проверяется код, а не права токена: настоящие права покажет только
`tg_publish.py --check` с живым токеном.
"""

import http.server
import json
import os
import pathlib
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
TG_DIR = ROOT / "content" / "tg"
BOT_ID = 777000111
CHAT_ID = -1001234567890
SLUG = "2026-11-30-2100-honor-x90-pro-max-13500-mah"  # любая статья с обложкой

seen = []


class Stub(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # сигнатура как у базового класса
        pass

    def do_POST(self):
        method = self.path.rsplit("/", 1)[-1]
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        info = {"method": method, "bytes": len(raw)}
        if method == "getMe":
            body = {"ok": True, "result": {"id": BOT_ID, "is_bot": True,
                                           "first_name": "GEEKOVSKI pub", "username": "geekovski_pub_bot"}}
        elif method == "getChat":
            body = {"ok": True, "result": {"id": CHAT_ID, "title": "GEEKOVSKI", "username": "geekovski"}}
        elif method == "getChatMember":
            body = {"ok": True, "result": {"status": "administrator", "can_post_messages": True}}
        elif method == "sendPhoto":
            info["photo_bytes"] = b"Content-Type: image/" in raw
            info["caption"] = b'name="caption"' in raw
            info["chat_id"] = b'name="chat_id"' in raw
            body = {"ok": True, "result": {"message_id": 101,
                                           "chat": {"id": CHAT_ID, "username": "geekovski"}}}
        elif method == "sendMessage":
            info["text"] = b'name="text"' in raw
            body = {"ok": True, "result": {"message_id": 102,
                                           "chat": {"id": CHAT_ID, "username": "geekovski"}}}
        else:
            body = {"ok": False, "error_code": 404, "description": "unknown method " + method}
        seen.append(info)
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def run(*args, env_extra=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "tg_publish.py"), *args],
                       capture_output=True, text=True, env=env, cwd=str(ROOT))
    return p.returncode, p.stdout + p.stderr


def check(name, ok, detail=""):
    print(("[ok]   " if ok else "[FAIL] ") + name + ((" — " + detail) if detail and not ok else ""))
    return ok


def main():
    if not (ROOT / "content" / "posts" / (SLUG + ".md")).exists():
        sys.exit("нет тестовой статьи %s.md — поменяй SLUG в шапке теста" % SLUG)

    srv = http.server.HTTPServer(("127.0.0.1", 0), Stub)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    env = {"TG_API_BASE": "http://127.0.0.1:%d" % port,
           "TG_CHANNEL_TOKEN": "TEST:token", "TG_CHANNEL_ID": "@geekovski"}
    results = []
    try:
        for f in ("posted.json", "queue.json"):
            (TG_DIR / f).unlink(missing_ok=True)

        code, out = run("--check", env_extra=env)
        results.append(check("--check: токен, канал и права", code == 0 and "права в порядке" in out, out))

        code, out = run("--slug", SLUG, "--post", env_extra=env)
        photo = next((s for s in seen if s["method"] == "sendPhoto"), {})
        results.append(check("публикация с обложкой (multipart)",
                             code == 0 and photo.get("photo_bytes") and photo.get("caption")
                             and photo.get("chat_id"), out))
        results.append(check("в ответ пошла ссылка t.me", "https://t.me/geekovski/101" in out, out))

        code, out = run("--slug", SLUG, "--post", env_extra=env)
        results.append(check("антидубль по posted.json", code != 0 and "уже опубликован" in out, out))

        code, out = run("--slug", SLUG, "--at", "2099-01-01 10:00", "--force", env_extra=env)
        queue = json.loads((TG_DIR / "queue.json").read_text()) if (TG_DIR / "queue.json").exists() else {}
        items = queue.get("items") or []
        results.append(check("--at кладёт в очередь", code == 0 and items
                             and items[0]["at"] == "2099-01-01 10:00", out))

        code, out = run("--flush-queue", env_extra=env)
        left = json.loads((TG_DIR / "queue.json").read_text()).get("items", [])
        results.append(check("flush не берёт незрелое", len(left) == 1 and "осталось в очереди: 1" in out, out))

        items[0]["at"] = "2000-01-01 00:00"
        (TG_DIR / "queue.json").write_text(json.dumps({"items": items}, ensure_ascii=False))
        code, out = run("--flush-queue", env_extra=env)
        left = json.loads((TG_DIR / "queue.json").read_text()).get("items", [])
        results.append(check("flush отправляет зрелое", code == 0 and not left and "отправлено: 1" in out, out))
    finally:
        # состояние теста не должно мешать настоящей публикации
        for f in ("posted.json", "queue.json"):
            (TG_DIR / f).unlink(missing_ok=True)
        srv.shutdown()

    print("\nметоды: " + ", ".join(s["method"] for s in seen))
    ok = all(results)
    print("\nИТОГ: " + ("все проверки прошли" if ok else "есть падения"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
