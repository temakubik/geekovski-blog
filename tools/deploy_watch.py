#!/usr/bin/env python3
"""Дождаться итога деплоя и, если платформа не смогла его активировать, повторить.

Зачем: у ONREZA бывает внутренняя ошибка `LOCAL_RUNTIME_UNAVAILABLE` — сборка
проходит, а активация runtime падает через ~6 минут. Их же подсказка в панели:
«Изменения в проекте не требуются. Повторите деплой». Ручной повтор каждый раз
неудобен, поэтому повторяем автоматически, но с ограничением по числу попыток.

  python3 tools/deploy_watch.py                 # следить за последним деплоем
  python3 tools/deploy_watch.py --attempts 3    # до трёх повторов
  python3 tools/deploy_watch.py --commit 931fd782

Повтор делается через CLI (`nrz deploy --prod --skip-build`), то есть тем же
готовым артефактом, без пересборки и без нового коммита.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECT = "01a22150-acab-7581-8c6e-dfc1d281e901"
API = "https://api.onreza.ru"


def token() -> str:
    cfg = pathlib.Path.home() / ".config" / "nrz" / "config.json"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    ws = os.environ.get("NRZ_WORKSPACE") or data.get("default_workspace") or "nplx"
    return data["workspaces"][ws]["token"]


def deployments(limit: int = 5) -> list[dict]:
    """Список деплоев через CLI: прямой маршрут API не документирован и меняется."""
    env = dict(os.environ, NRZ_WORKSPACE=os.environ.get("NRZ_WORKSPACE", "nplx"), NRZ_JSON="1")
    last = ""
    for _ in range(3):
        out = subprocess.run(
            ["nrz", "deployments", "--project-id", PROJECT, "--limit", str(limit)],
            cwd=str(ROOT), env=env, capture_output=True, text=True, check=False,
        ).stdout
        raw = out[out.find("{"):]
        if raw:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                last = out[:200]
            else:
                if isinstance(data, list):
                    return data
                for key in ("deployments", "items", "data"):
                    if isinstance(data, dict) and isinstance(data.get(key), list):
                        return data[key]
                last = str(list(data)[:5])
        else:
            last = out[:200] or "(пусто)"
        time.sleep(5)
    raise SystemExit("не смог прочитать список деплоев: %s" % last)


def latest(commit: str | None = None) -> dict:
    for d in deployments(10):
        if commit is None or d["commitSha"].startswith(commit):
            return d
    raise SystemExit("деплой для коммита %s не найден" % commit)


def wait_terminal(dep: dict, timeout_min: float = 25) -> dict:
    deadline = time.time() + timeout_min * 60
    while time.time() < deadline:
        d = latest(dep["commitSha"])
        if d["status"] in ("live", "failed", "cancelled"):
            return d
        time.sleep(20)
    return latest(dep["commitSha"])


def redeploy(mode: str = "git") -> None:
    """Повтор публикации.

    git — пустой коммит и пуш: платформа собирает версию из GitHub, наш канал
    не участвует вообще (самый устойчивый путь, когда сеть до edge капризничает).
    cli — `nrz deploy` готовым артефактом, когда пуш в GitHub недоступен.
    """
    env = dict(os.environ, NRZ_WORKSPACE=os.environ.get("NRZ_WORKSPACE", "nplx"))
    if mode == "cli":
        cmd = ["nrz", "deploy", "--prod", "--skip-build", "--skip-install", "--no-log-upload"]
        print("  повтор через CLI: " + " ".join(cmd), flush=True)
        subprocess.run(cmd, cwd=str(ROOT), env=env, check=False)
        return
    print("  повтор через git: пустой коммит + push", flush=True)
    subprocess.run(["git", "commit", "--allow-empty", "-m", "deploy: retry (LOCAL_RUNTIME_UNAVAILABLE)"],
                   cwd=str(ROOT), check=False)
    subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=str(ROOT), check=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default=None, help="короткий SHA нужного деплоя")
    ap.add_argument("--attempts", type=int, default=2, help="сколько повторов разрешено")
    ap.add_argument("--retry-mode", choices=("git", "cli"), default="git",
                    help="git — пустой коммит и пуш, cli — заливка артефакта с машины")
    ap.add_argument("--timeout", type=float, default=25, help="минут на один деплой")
    a = ap.parse_args()

    dep = latest(a.commit)
    for attempt in range(a.attempts + 1):
        started = dt.datetime.now().strftime("%H:%M:%S")
        print("[%s] деплой %s — ждём (статус %s)"
              % (started, dep["commitSha"][:8], dep["status"]), flush=True)
        dep = wait_terminal(dep, a.timeout)
        print("[%s] итог: %s" % (dt.datetime.now().strftime("%H:%M:%S"), dep["status"]), flush=True)
        if dep["status"] == "live":
            print("доехало: %s" % dep.get("url") or "")
            return 0
        if attempt >= a.attempts:
            break
        print("  платформа не активировала версию — повторяем", flush=True)
        time.sleep(15)
        redeploy(a.retry_mode)
        time.sleep(20)
        dep = latest(None)

    print("деплой не доехал после %d попыток" % (a.attempts + 1), flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
