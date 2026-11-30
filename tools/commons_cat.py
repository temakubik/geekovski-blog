#!/usr/bin/env python3
"""Список файлов из категории Wikimedia Commons с лицензией и размером."""
import json
import sys

import urllib.parse
import urllib.request

UA = {"User-Agent": "geekovski-blog/1.0 (editorial; geekovski@yandex.ru)"}


def api(params):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=60))


def cat(category, limit=60):
    d = api(
        {
            "action": "query",
            "format": "json",
            "generator": "categorymembers",
            "gcmtitle": f"Category:{category}",
            "gcmtype": "file",
            "gcmlimit": limit,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size",
            "iiurlwidth": 1600,
        }
    )
    rows = []
    for p in (d.get("query", {}).get("pages", {}) or {}).values():
        if "imageinfo" not in p:
            continue
        ii = p["imageinfo"][0]
        em = ii.get("extmetadata", {})
        rows.append(
            {
                "title": p["title"],
                "size": (ii.get("width"), ii.get("height")),
                "lic": em.get("LicenseShortName", {}).get("value"),
                "artist": (em.get("Artist", {}) or {}).get("value", ""),
                "thumb": ii.get("thumburl"),
                "page": ii.get("descriptionurl"),
            }
        )
    rows.sort(key=lambda r: -(r["size"][0] or 0))
    return rows


if __name__ == "__main__":
    for c in sys.argv[1:]:
        print("==", c)
        for r in cat(c):
            w, h = r["size"]
            if w and w >= 1200:
                print(f"{w}x{h} | {r['lic']} | {r['title'][:80]} | {r['page']}")
