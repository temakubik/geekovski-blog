#!/usr/bin/env python3
"""Поиск кадров на Wikimedia Commons (только поиск, ничего не качает)."""
import json
import urllib.parse
import urllib.request

UA = {"User-Agent": "geekovski-blog/1.0 (editorial; contact geekovski@yandex.ru)"}


def search(q, n=12):
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search"
        f"&gsrsearch={urllib.parse.quote('filetype:bitmap ' + q)}&gsrnamespace=6&gsrlimit={n}"
        "&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=1600"
    )
    req = urllib.request.Request(url, headers=UA)
    d = json.load(urllib.request.urlopen(req, timeout=40))
    rows = []
    for p in (d.get("query", {}).get("pages", {}) or {}).values():
        ii = p["imageinfo"][0]
        em = ii.get("extmetadata", {})
        rows.append(
            (
                f"{ii.get('width')}x{ii.get('height')}",
                em.get("LicenseShortName", {}).get("value"),
                p["title"],
                ii.get("descriptionurl"),
                ii.get("thumburl"),
                (em.get("Artist", {}) or {}).get("value", "")[:100],
            )
        )
    return rows


if __name__ == "__main__":
    import sys

    for q in sys.argv[1:]:
        print("==", q)
        for r in search(q):
            print(" | ".join(str(x) for x in r))
