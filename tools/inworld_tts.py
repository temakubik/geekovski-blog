#!/usr/bin/env python3
"""Озвучка через Inworld TTS (русские голоса).

    python3 tools/inworld_tts.py voices                 # список русских голосов
    python3 tools/inworld_tts.py say --text "Привет" --voice Timofey --out /tmp/a.mp3
    python3 tools/inworld_tts.py say --file script.txt --voice Dmitry --out voice.mp3

Ключ берётся из INWORLD_API_KEY (окружение или ~/.hermes/profiles/geekovski/.env).
Получить: platform.inworld.ai → API keys. Ключ в репозиторий не попадает.

API: POST https://api.inworld.ai/tts/v1/voice  (Basic auth, до 2000 знаков за запрос).
Длинный текст режется по предложениям и склеивается в один mp3.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

ENV = pathlib.Path.home() / ".hermes" / "profiles" / "geekovski" / ".env"
BASE = "https://api.inworld.ai"
MODEL = "inworld-tts-2"
LIMIT = 1900
# Как произносим название канала: гико́вски, ударение на «о» (знак U+0301).
# Латиницу модель читает по-английски («джиковски»), поэтому подменяем на кириллицу.
BRAND = "гико́вски"


def normalize(text: str, brand: str = BRAND) -> str:
    import re as _re
    return _re.sub(r"(?i)\bgeekovski\b", brand, text)


def key() -> str:
    if os.environ.get("INWORLD_API_KEY"):
        return os.environ["INWORLD_API_KEY"].strip()
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("INWORLD_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("✗ нет INWORLD_API_KEY. Добавь строку в %s:\n  INWORLD_API_KEY=<ключ из platform.inworld.ai>" % ENV)


def call(path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method="POST" if data else "GET",
                                 headers={"Authorization": "Basic " + key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")[:300]
        if e.code in (401, 403):
            sys.exit("✗ Inworld отверг ключ (%d): %s" % (e.code, body))
        sys.exit("✗ Inworld вернул %d: %s" % (e.code, body))
    except urllib.error.URLError as e:
        sys.exit("✗ сеть: %s" % e)


def chunk(text: str) -> list:
    if len(text) <= LIMIT:
        return [text]
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?…])\s+", text):
        if len(cur) + len(sent) + 1 > LIMIT:
            if cur:
                parts.append(cur)
            cur = sent
        else:
            cur = (cur + " " + sent).strip()
    if cur:
        parts.append(cur)
    return parts


def synth(text: str, voice: str, model: str, rate: float = 1.0) -> tuple:
    out, chars = [], 0
    for piece in chunk(text):
        payload = {"text": piece, "voiceId": voice, "modelId": model}
        if abs(rate - 1.0) > 0.01:
            payload["audioConfig"] = {"speakingRate": rate}
        data = call("/tts/v1/voice", payload)
        if "audioContent" not in data:
            sys.exit("✗ в ответе нет audioContent: %s" % json.dumps(data)[:200])
        out.append(base64.b64decode(data["audioContent"]))
        chars += (data.get("usage") or {}).get("processedCharactersCount") or len(piece)
    return b"".join(out), chars


def main() -> int:
    ap = argparse.ArgumentParser(description="Inworld TTS")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("voices", help="список голосов")
    v.add_argument("--lang", default="ru", help="ISO 639-1, по умолчанию ru")

    s = sub.add_parser("say", help="озвучить текст")
    s.add_argument("--text", default="")
    s.add_argument("--file", default="")
    s.add_argument("--voice", default="Lev")
    s.add_argument("--model", default=MODEL)
    s.add_argument("--out", required=True)
    s.add_argument("--brand", default=BRAND, help="как произносить GEEKOVSKI")
    s.add_argument("--no-brand", action="store_true", help="не подменять название")
    s.add_argument("--rate", type=float, default=1.0, help="темп речи, 0.5–1.5 (1.0 — обычный)")

    a = ap.parse_args()

    if a.cmd == "voices":
        data = call("/tts/v1/voices?filter=language%3D" + a.lang)
        voices = data.get("voices", [])
        print("голосов (%s): %d" % (a.lang, len(voices)))
        for vo in sorted(voices, key=lambda x: x.get("voiceId", "")):
            print("  %-10s %s" % (vo.get("voiceId"), (vo.get("description") or "")[:70]))
        return 0

    text = a.text
    if a.file:
        text = pathlib.Path(a.file).read_text(encoding="utf-8")
    if not a.no_brand:
        text = normalize(text, a.brand)
    if not text.strip():
        sys.exit("✗ пустой текст")
    audio, chars = synth(text, a.voice, a.model, a.rate)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(audio)
    print("озвучено %d знаков голосом %s (%s) → %s (%.0f КБ)" % (
        chars, a.voice, a.model, out, out.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
