#!/usr/bin/env python3
"""Скачать кадр с Wikimedia Commons по имени файла (Special:FilePath) в заданную ширину."""
import sys
import urllib.parse
import urllib.request

UA = {"User-Agent": "geekovski-blog/1.0 (editorial; geekovski@yandex.ru)"}


def grab(title, width, out):
    url = (
        "https://commons.wikimedia.org/wiki/Special:FilePath/"
        + urllib.parse.quote(title)
        + f"?width={width}"
    )
    req = urllib.request.Request(url, headers=UA)
    data = urllib.request.urlopen(req, timeout=120).read()
    open(out, "wb").write(data)
    print(out, len(data) // 1024, "KB", url)


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) != 3:
        sys.exit("usage: commons_get.py '<File name.jpg>' <width> <out>")
    grab(args[0], args[1], args[2])
