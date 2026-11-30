#!/usr/bin/env python3
"""Статистика постов сообщества ВК: просмотры, реакции, ER — в таблицу и CSV.

    python3 tools/vk_stats.py                  # последние 100 постов
    python3 tools/vk_stats.py --days 7         # только за неделю
    python3 tools/vk_stats.py --csv content/vk/stats.csv

Зачем: гипотезы форматов проверяются цифрами, а не ощущением. ВК отдаёт
просмотры (views), лайки, комментарии и репосты через wall.get — этого хватает,
чтобы сравнивать «карточка против карусели» и «хук-цифра против хук-вопроса».
Охваты (stats.get) требуют пользовательского ключа с правом stats — его нет.

ER считается как (лайки + комментарии + репосты) / просмотры × 100%.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
ENV = pathlib.Path.home() / ".hermes" / "profiles" / "geekovski" / ".env"
GROUP = 243393964


def token() -> str:
    if os.environ.get("VK_SERVICE_TOKEN"):
        return os.environ["VK_SERVICE_TOKEN"]
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if line.startswith("VK_SERVICE_TOKEN="):
                return line.split("=", 1)[1].strip()
    sys.exit("✗ нет VK_SERVICE_TOKEN в окружении или .env")


def api(method: str, **params):
    params.update({"access_token": token(), "v": "5.199"})
    url = "https://api.vk.com/method/%s?%s" % (method, urllib.parse.urlencode(params))
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.loads(r.read().decode())
    if "error" in data:
        sys.exit("✗ ВК: %s %s" % (data["error"].get("error_code"), data["error"].get("error_msg")))
    return data["response"]


def main() -> int:
    ap = argparse.ArgumentParser(description="Статистика постов ВК")
    ap.add_argument("--group", type=int, default=GROUP)
    ap.add_argument("--count", type=int, default=100)
    ap.add_argument("--days", type=int, default=0, help="только посты за N дней")
    ap.add_argument("--csv", default="", help="куда выгрузить таблицу")
    a = ap.parse_args()

    items, offset = [], 0
    while len(items) < a.count:
        batch = api("wall.get", owner_id=-a.group, count=min(100, a.count - len(items)), offset=offset)
        got = batch.get("items", [])
        items += got
        if len(got) < 100:
            break
        offset += 100
        time.sleep(0.34)

    if a.days:
        edge = time.time() - a.days * 86400
        items = [i for i in items if i["date"] >= edge]

    rows = []
    for p in items:
        views = (p.get("views") or {}).get("count", 0)
        likes = p.get("likes", {}).get("count", 0)
        comments = p.get("comments", {}).get("count", 0)
        reposts = p.get("reposts", {}).get("count", 0)
        er = (likes + comments + reposts) / views * 100 if views else 0.0
        rows.append({
            "id": p["id"],
            "дата": time.strftime("%d.%m %H:%M", time.localtime(p["date"])),
            "просмотры": views,
            "лайки": likes,
            "комменты": comments,
            "репосты": reposts,
            "ER%": round(er, 2),
            "фото": "да" if any(x.get("type") == "photo" for x in p.get("attachments", [])) else "нет",
            "текст": p.get("text", "").replace("\n", " ")[:60],
        })

    print("%-12s %9s %6s %5s %7s %5s %4s  %s" % ("дата", "просмотры", "лайки", "комм", "репосты", "ER%", "фото", "текст"))
    for r in rows:
        print("%-12s %9d %6d %5d %7d %5.2f %4s  %s" % (
            r["дата"], r["просмотры"], r["лайки"], r["комменты"], r["репосты"], r["ER%"], r["фото"], r["текст"]))

    if rows:
        n = len(rows)
        avg_views = sum(r["просмотры"] for r in rows) / n
        with_photo = [r for r in rows if r["фото"] == "да"]
        without = [r for r in rows if r["фото"] == "нет"]
        print("\nпостов: %d | средние просмотры: %.1f" % (n, avg_views))
        if with_photo and without:
            print("с фото: %d (ср. просмотров %.1f) | без фото: %d (ср. %.1f)" % (
                len(with_photo), sum(r["просмотры"] for r in with_photo) / len(with_photo),
                len(without), sum(r["просмотры"] for r in without) / len(without)))

    if a.csv:
        out = pathlib.Path(a.csv)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["id"])
            w.writeheader()
            w.writerows(rows)
        print("CSV: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
