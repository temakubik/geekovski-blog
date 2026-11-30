#!/usr/bin/env python3
"""Поиск спроса по темам: подсказки Яндекса и Google + конкуренция на YouTube.

    python3 tools/demand.py                        # встроенный список тем
    python3 tools/demand.py "дрон" "умный дом"     # свои темы
    python3 tools/demand.py --csv content/vk/demand.csv

Что считаем:
  suggest   — сколько подсказок даёт Яндекс и Google (широта спроса);
  yt_views  — медианные просмотры свежих видео по теме (есть ли спрос на видео);
  yt_hits   — сколько из 10 видео набрали больше 100 тыс. просмотров (виральность);
  score     — грубая сводка: спрос × виральность / конкуренция.

Wordstat API закрыт для OAuth-приложений (переехал в Yandex Cloud Search API),
поэтому здесь бесплатные сигналы: подсказки поиска и выдача YouTube.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import subprocess
import sys
import time
import urllib.parse
import urllib.request

SEEDS = [
    "нейросети", "chatgpt", "айфон", "samsung galaxy", "gta 6", "ps5", "xbox",
    "steam deck", "switch 2", "видеокарта", "rtx 5090", "дрон", "умный дом",
    "робот пылесос", "oled телевизор", "наушники", "vpn", "ноутбук для игр",
    "аниме", "марвел", "сериалы 2026", "кибербезопасность", "яндекс станция",
    "retro консоли", "инди игры",
]


def suggest(engine: str, q: str) -> list:
    if engine == "yandex":
        url = "https://suggest.yandex.ru/suggest-ff.cgi?" + urllib.parse.urlencode({"part": q, "uil": "ru"})
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read().decode("utf-8", "ignore")
        try:
            return json.loads(raw)[1]
        except Exception:
            return []
    url = "https://suggestqueries.google.com/complete/search?" + urllib.parse.urlencode(
        {"client": "firefox", "hl": "ru", "q": q})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read().decode("utf-8", "ignore")
    try:
        return json.loads(raw)[1]
    except Exception:
        return []


def youtube(q: str, n: int = 10) -> dict:
    cmd = ["yt-dlp", "--flat-playlist", "-J", "ytsearch%d:%s" % (n, q)]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=120, text=True).stdout
        data = json.loads(out)
    except Exception:
        return {"views": 0, "hits": 0, "n": 0}
    entries = data.get("entries") or []
    views = [e.get("view_count") or 0 for e in entries]
    if not views:
        return {"views": 0, "hits": 0, "n": 0}
    return {
        "views": int(statistics.median(views)),
        "hits": sum(1 for v in views if v > 100_000),
        "n": len(views),
        "top": max(views),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Спрос по темам")
    ap.add_argument("seeds", nargs="*", help="темы; по умолчанию встроенный список")
    ap.add_argument("--per", type=int, default=10, help="видео на тему")
    ap.add_argument("--sleep", type=float, default=1.0, help="пауза между темами, сек")
    ap.add_argument("--csv", default="")
    a = ap.parse_args()
    seeds = a.seeds or SEEDS

    rows = []
    for q in seeds:
        try:
            y = suggest("yandex", q)
            g = suggest("google", q)
        except Exception:
            y, g = [], []
        yt = youtube(q, a.per)
        # спрос: широта подсказок; виральность: сколько хитов; конкуренция: медиана просмотров
        score = (len(y) + len(g)) * (1 + yt["hits"]) / (1 + (yt["views"] / 50_000))
        rows.append({
            "тема": q,
            "suggest": len(y) + len(g),
            "yt_views": yt["views"],
            "yt_top": yt.get("top", 0),
            "yt_hits": yt["hits"],
            "score": round(score, 1),
            "новые": "; ".join((y + g)[:6]),
        })
        print("%-18s suggest=%-3d yt_med=%-8d hits=%-2d score=%.1f" % (
            q, len(y) + len(g), yt["views"], yt["hits"], score), flush=True)
        time.sleep(a.sleep)

    rows.sort(key=lambda r: -r["score"])
    print("\n=== по убыванию потенциала ===")
    for r in rows[:12]:
        print("%-18s score=%-6.1f yt_med=%-8d hits=%d  %s" % (r["тема"], r["score"], r["yt_views"], r["yt_hits"], r["новые"][:80]))

    if a.csv:
        import csv
        out = pathlib.Path(a.csv)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("\nCSV: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
