#!/usr/bin/env python3
"""Вертикальное видео для ВК (1080×1920) из текста: титры + русская озвучка.

    python3 tools/make_vk_video.py --slug demo --text "Первая фраза.||Вторая фраза.||Третья."

Каждая часть «||» — отдельный кадр: он висит столько, сколько длится его озвучка.
Озвучка — системный русский голос milena (say), без музыки: чужие треки в рекламе
нельзя, а стоковая музыка требует лицензии.

Выход: content/vk/video/<slug>.mp4 (H.264 + AAC, вертикаль под ленту и клипы).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
W, H = 1080, 1920
BG = (10, 12, 15)
ACCENT = (201, 242, 77)
TEXT = (245, 247, 250)
MUTED = (140, 150, 165)
FONT_BOLD = pathlib.Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")
FONT_REG = pathlib.Path("/System/Library/Fonts/Supplemental/Arial.ttf")
VOICE = "Milena"


def wrap(draw, text, font, max_width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        probe = (cur + " " + w).strip()
        if draw.textlength(probe, font=font) <= max_width:
            cur = probe
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def slide(text: str, path: pathlib.Path, index: int, total: int, bg: pathlib.Path = None) -> None:
    if bg and bg.exists():
        # фото под текстом: обрезаем по вертикали и гасим, чтобы белый текст читался
        src = Image.open(bg).convert("RGB")
        scale = max(W / src.width, H / src.height)
        src = src.resize((int(src.width * scale), int(src.height * scale)), Image.LANCZOS)
        left = (src.width - W) // 2
        top = min(int((src.height - H) * 0.35), src.height - H)
        img = src.crop((left, top, left + W, top + H))
        veil = Image.new("RGB", (W, H), BG)
        img = Image.blend(img, veil, 0.62)
    else:
        img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # верхняя плашка
    d.rectangle([0, 0, W, 8], fill=ACCENT)
    # бренд
    if FONT_BOLD.exists():
        f_brand = ImageFont.truetype(str(FONT_BOLD), 34)
        d.text((72, 96), "GEEKOVSKI", font=f_brand, fill=MUTED)

    size = 96 if len(text) < 90 else 78 if len(text) < 160 else 64
    font = ImageFont.truetype(str(FONT_BOLD), size)
    lines = wrap(d, text, font, W - 144)
    line_h = int(size * 1.22)
    block_h = line_h * len(lines)
    y = (H - block_h) // 2 + 40
    for line in lines:
        d.text((72, y), line, font=font, fill=TEXT)
        y += line_h

    # нижняя полоса: счётчик кадров и домен
    d.rectangle([0, H - 6, W, H], fill=ACCENT)
    if FONT_REG.exists():
        f_meta = ImageFont.truetype(str(FONT_REG), 32)
        d.text((72, H - 120), "geekovski.ru", font=f_meta, fill=MUTED)
        marks = "● " * total
        d.text((W - 72 - int(d.textlength(marks, font=f_meta)), H - 120), marks, font=f_meta, fill=ACCENT)
    img.save(path)


def tts(text: str, out: pathlib.Path, voice: str = "", engine: str = "inworld") -> float:
    if engine == "say":
        aiff = out.with_suffix(".aiff")
        subprocess.run(["say", "-v", VOICE, "-r", "185", "-o", str(aiff), text], check=True)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(aiff),
                        "-ar", "44100", "-ac", "1", str(out)], check=True)
    else:
        mp3 = out.with_suffix(".mp3")
        cmd = [sys.executable, str(ROOT / "tools" / "inworld_tts.py"), "say", "--text", text,
               "--voice", voice or "Timofey", "--out", str(mp3)]
        subprocess.run(cmd, check=True)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(mp3),
                        "-ar", "44100", "-ac", "1", str(out)], check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(out)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(dur)


def main() -> int:
    ap = argparse.ArgumentParser(description="Вертикальное видео из текста")
    ap.add_argument("--slug", required=True)
    ap.add_argument("--text", required=True, help="кадры через ||")
    ap.add_argument("--out-dir", default="content/vk/video")
    ap.add_argument("--img", default="", help="кадр-подложка (jpg/png)")
    ap.add_argument("--engine", default="inworld", choices=["inworld", "say", "none"], help="озвучка")
    ap.add_argument("--voice", default="Timofey", help="голос Inworld (Timofey, Dmitry, Arkady…)")
    a = ap.parse_args()

    scenes = [s.strip() for s in a.text.split("||") if s.strip()]
    if not scenes:
        sys.exit("✗ пустой текст")

    out_dir = ROOT / a.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="vkvideo-"))
    parts, concat_lines, audio_parts = [], [], []

    for i, text in enumerate(scenes, 1):
        wav = work / ("a%02d.wav" % i)
        if a.engine == "none":
            dur = max(2.2, len(text) * 0.055)
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi",
                            "-i", "anullsrc=r=44100:cl=mono", "-t", "%.2f" % dur, str(wav)], check=True)
        else:
            dur = tts(text, wav, a.voice, a.engine)
        png = work / ("s%02d.png" % i)
        slide(text, png, i, len(scenes), pathlib.Path(a.img) if a.img else None)
        parts.append((png, dur + 0.35))
        audio_parts.append(wav)
        concat_lines.append("file '%s'\nduration %.3f" % (png, dur + 0.35))

    concat_lines.append("file '%s'" % parts[-1][0])
    (work / "list.txt").write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    with (work / "audio.txt").open("w", encoding="utf-8") as f:
        for w in audio_parts:
            f.write("file '%s'\n" % w)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat",
                    "-safe", "0", "-i", str(work / "audio.txt"), "-c", "copy", str(work / "audio.wav")],
                   check=False)
    # concat копированием для wav часто не работает — собираем перекодированием
    if not (work / "audio.wav").exists() or (work / "audio.wav").stat().st_size < 1000:
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat",
                        "-safe", "0", "-i", str(work / "audio.txt"), "-ar", "44100", "-ac", "1",
                        str(work / "audio.wav")], check=True)

    out = out_dir / ("%s.mp4" % a.slug)
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
        "-i", str(work / "audio.wav"),
        "-vf", "scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=0x0A0C0F,fps=30,format=yuv420p" % (W, H, W, H),
        "-c:v", "libx264", "-preset", "medium", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k", "-shortest", str(out),
    ], check=True)

    for f in work.glob("*"):
        f.unlink()
    work.rmdir()
    size = out.stat().st_size / 1024
    print("видео: %s (%.0f КБ, кадров %d)" % (out.relative_to(ROOT), size, len(scenes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
