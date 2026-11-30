#!/usr/bin/env python3
"""Статус индексации по всем URL из sitemap — параллельно, без subprocess.

    python3 tools/gsc_inspect_all.py             # добирает недостающие в cache/gsc_inspect_all.json
    python3 tools/gsc_inspect_all.py --summary   # сводка по собранному
    python3 tools/gsc_inspect_all.py --reset     # забыть прошлые ответы и начать заново
    python3 tools/gsc_inspect_all.py --workers 6 # сколько запросов держать одновременно

Нужен python с cryptography: путь к нему — /Users/user/.hermes/installs/*/environments/*/venv/bin/python3
(в фоне `python3` из PATH часто оказывается сборкой без cryptography, и все адреса падают в ERR).
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import gsc  # noqa: E402

OUT = ROOT / "cache" / "gsc_inspect_all.json"
LOCK = threading.Lock()
BAD = ("ERR", None, "ERR_QUOTA", "ERR_429")


def inspect(url: str) -> dict:
    d = gsc.api("POST", "/v1/urlInspection/index:inspect",
                {"inspectionUrl": url, "siteUrl": gsc.SITE, "languageCode": "ru-RU"},
                scope=gsc.SCOPES["inspect"])
    res = d.get("inspectionResult", {}).get("indexStatusResult", {})
    return {
        "coverage": res.get("coverageState", "?"),
        "verdict": res.get("verdict", "?"),
        "fetch": res.get("pageFetchState", ""),
        "last_crawl": res.get("lastCrawlTime", ""),
        "google_canonical": res.get("googleCanonical", ""),
    }


def save(done: dict) -> None:
    with LOCK:
        OUT.parent.mkdir(exist_ok=True)
        OUT.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    args = sys.argv[1:]
    done = {}
    if OUT.exists() and "--reset" not in args:
        done = json.loads(OUT.read_text(encoding="utf-8"))

    if "--summary" in args:
        from collections import Counter
        rows = [v for v in done.values() if v.get("coverage") not in ("ERR", None)]
        print(len(done), "адресов, из них с ответом:", len(rows))
        for k, n in Counter(v["coverage"] for v in rows).most_common():
            print(f"{n:4}  {k}")
        return 0

    workers = 6
    if "--workers" in args:
        workers = int(args[args.index("--workers") + 1])

    locs = re.findall(r"<loc>(.*?)</loc>",
                      (ROOT / "docs/sitemap.xml").read_text(encoding="utf-8"))
    queue = [u for u in locs if u not in done or done[u].get("coverage") in BAD]
    print("к проверке:", len(queue), "из", len(locs), flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(inspect, u): u for u in queue}
        for i, fut in enumerate(as_completed(futures), 1):
            url = futures[fut]
            try:
                done[url] = fut.result()
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                done[url] = {"coverage": "ERR_429" if ("quota" in msg.lower() or "429" in msg) else "ERR",
                             "verdict": "ERR", "error": msg[-200:]}
            if i % 25 == 0:
                save(done)
                print(i, "/", len(queue), flush=True)
    save(done)
    ok = sum(1 for v in done.values() if v.get("coverage") not in ("ERR", None))
    print("готово:", len(done), "записей, с ответом:", ok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
