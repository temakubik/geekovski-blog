#!/usr/bin/env python3
"""Выполнить JS в уже запущенном Chrome через CDP и (опционально) снять скриншот.

  python3 tools/cdp_do.py --port 9337 --js 'document.title'
  python3 tools/cdp_do.py --port 9337 --js '[...document.querySelectorAll("a")].map(a=>a.textContent)' --shot /tmp/x.png

Нужен для панелей, где маршруты SPA не открываются прямым URL и приходится кликать.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import urllib.request

import websockets


def page_ws(port: int) -> str:
    data = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=10))
    for t in data:
        if t.get("type") == "page":
            return t["webSocketDebuggerUrl"]
    raise SystemExit("нет открытой страницы")


async def run(ws_url: str, expr: str, shot: str | None, wait: float) -> None:
    async with websockets.connect(ws_url, max_size=128 * 1024 * 1024) as ws:
        mid = 0

        async def cmd(method, **params):
            nonlocal mid
            mid += 1
            await ws.send(json.dumps({"id": mid, "method": method, "params": params}))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == mid:
                    if "error" in msg:
                        raise SystemExit("CDP error: %s" % msg["error"])
                    return msg.get("result", {})

        if expr:
            res = await cmd("Runtime.evaluate", expression=expr, returnByValue=True,
                            awaitPromise=True)
            value = res.get("result", {}).get("value")
            print(json.dumps(value, ensure_ascii=False, indent=1) if isinstance(value, (dict, list)) else value)
        if shot:
            await asyncio.sleep(wait)
            res = await cmd("Page.captureScreenshot", format="png")
            open(shot, "wb").write(base64.b64decode(res["data"]))
            print("saved", shot)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9337)
    ap.add_argument("--js", default="")
    ap.add_argument("--shot", default=None)
    ap.add_argument("--wait", type=float, default=2.0)
    a = ap.parse_args()
    asyncio.run(run(page_ws(a.port), a.js, a.shot, a.wait))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
