#!/usr/bin/env python3
"""Ролик для ВК: смена кадров + «печатная машинка» без дёрганья + озвучка Inworld.

Каждый кадр — отдельная сцена со своим фоном (видео или фото) и текстом.
Текст печатается по буквам на ПРОЗРАЧНОМ оверлее, плашка фиксирована,
поэтому при наборе ничего не скачет (раньше высота плашки зависела от числа
перенесённых строк — это и давало прыжки).

    python3 tools/make_vk_story.py --slug retro --scenes reel.json --speed 0.88

reel.json:
{
  "voice": "Lev",
  "speed": 0.9,
  "scenes": [
    {"bg": "content/vk/reel/bg1.mp4", "text": "набираемый текст", "voice": "что говорит голос"}
  ]
}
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
FPS = 30
INK_BG = (18, 27, 44, 235)
ACCENT = (33, 79, 189, 255)
WHITE = (255, 255, 255, 255)
PIXEL = pathlib.Path("/Users/user/Library/Fonts/baltica-pixel-13_regular.otf")
FALLBACK = ROOT / "static" / "fonts" / "SofiaSansExtraCondensed-Variable.woff2"
SIZE, GAP = 64, 78
PLATE_BOTTOM = H - 300          # нижний край плашки
PLATE_PAD_X, PLATE_PAD_TOP, PLATE_PAD_BOT = 48, 26, 18
TEXT_X = 124
MAX_CHARS_PER_FRAME = 1.6       # базовая скорость набора, символов за кадр


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(PIXEL if PIXEL.exists() else FALLBACK), size)


def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        probe = (cur + " " + w).strip()
        if d.textlength(probe, font=f) <= width:
            cur = probe
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def tts(text: str, out: pathlib.Path, voice: str, rate: float) -> float:
    mp3 = out.with_suffix(".mp3")
    subprocess.run([sys.executable, str(ROOT / "tools" / "inworld_tts.py"), "say",
                    "--text", text, "--voice", voice, "--rate", str(rate),
                    "--out", str(mp3)], check=True)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(mp3),
                    "-ar", "44100", "-ac", "1", str(out)], check=True)
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "default=nw=1:nk=1", str(out)],
                                capture_output=True, text=True, check=True).stdout.strip())


def overlay(full_text: str, shown: int, cursor_on: bool, out: pathlib.Path) -> None:
    """Плашка фиксированной высоты по полному тексту + столько букв, сколько набрано."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(SIZE)
    all_lines = wrap(d, full_text, f, W - 300)
    block_h = GAP * len(all_lines)
    top = PLATE_BOTTOM - block_h - PLATE_PAD_BOT
    d.rectangle([PLATE_PAD_X, top - PLATE_PAD_TOP, W - PLATE_PAD_X, PLATE_BOTTOM], fill=INK_BG)
    d.rectangle([72, top - PLATE_PAD_TOP, 84, PLATE_BOTTOM], fill=ACCENT)

    # раскладка видимого текста по уже посчитанным строкам — без пере-переноса
    remaining, y = shown, top
    for line in all_lines:
        if remaining <= 0:
            break
        d.text((TEXT_X, y), line[:remaining], font=f, fill=WHITE)
        remaining -= len(line)
        y += GAP
    if cursor_on:
        last_i = max(0, min(len(all_lines) - 1, (top + GAP * len(all_lines) - y) // GAP and 0))
        vis = 0
        for li, line in enumerate(all_lines):
            take = min(max(shown - vis, 0), len(line))
            if take < len(line):
                x = TEXT_X + d.textlength(line[:take], font=f)
                d.rectangle([x + 4, top + GAP * li + 6, x + 4 + 18, top + GAP * li + SIZE + 4], fill=ACCENT)
                break
            vis += len(line)
    img.save(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--scenes", required=True)
    ap.add_argument("--out-dir", default="content/vk/video")
    a = ap.parse_args()

    data = json.loads(pathlib.Path(a.scenes).read_text(encoding="utf-8"))
    scenes = data["scenes"]
    voice = data.get("voice", "Lev")
    rate = float(data.get("speed", 0.88))

    out_dir = ROOT / a.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="story-"))
    ov = work / "ov"
    ov.mkdir()

    audios, frame_plan, idx = [], [], 0
    for i, sc in enumerate(scenes, 1):
        if isinstance(sc["bg"], list):
            bg, bgs = sc["bg"][0], sc["bg"]
        else:
            bg, bgs = sc["bg"], [sc["bg"]]
        for b in bgs:
            if not (ROOT / b).exists():
                sys.exit("✗ нет фона: %s" % b)

        wav = work / ("a%02d.wav" % i)
        dur = tts(sc.get("voice") or sc["text"], wav, voice, rate)
        audios.append(wav)

        text = sc["text"]
        type_frames = max(1, int(len(text) / MAX_CHARS_PER_FRAME))
        total = max(int(round(dur * FPS)), type_frames + 10)
        per_letter = type_frames / max(1, len(text))

        for j in range(total):
            shown = min(len(text), int(j / per_letter)) if j < type_frames else len(text)
            cursor = (j % 8 < 6)
            overlay(text, shown, cursor, ov / ("%05d.png" % idx))
            idx += 1
        frame_plan.append((bgs, total))

    total_frames = sum(t for _, t in frame_plan)
    total_sec = total_frames / FPS

    with (work / "as.txt").open("w") as f:
        for w_ in audios:
            f.write("file '%s'\n" % w_)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(work / "as.txt"), "-ar", "44100", "-ac", "1", str(work / "a.wav")], check=True)

    # фон: каждый кадр — свой источник, кроп в вертикаль; видео зацикливается на свою длину
    inputs, filters, concat_in = [], [], []
    n = 0
    pos = 0
    for i, (bgs, frames) in enumerate(frame_plan, 1):
        length = frames / FPS
        seg_path = work / ("b%02d.mp4" % i)
        bg = ROOT / bgs[0]
        graph = "[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d[v]" % (
            W, H, W, H, FPS)
        if bg.suffix.lower() in (".mp4", ".mov", ".webm"):
            cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-stream_loop", "-1", "-i", str(bg),
                   "-filter_complex", graph, "-map", "[v]", "-t", "%.3f" % length,
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(seg_path)]
        else:
            cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-loop", "1", "-i", str(bg),
                   "-filter_complex", graph, "-map", "[v]", "-t", "%.3f" % length,
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(seg_path)]
        subprocess.run(cmd, check=True)
        concat_in.append(seg_path)
        pos += frames

    with (work / "vs.txt").open("w") as f:
        for p in concat_in:
            f.write("file '%s'\n" % p)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(work / "vs.txt"), "-c", "copy", str(work / "bg.mp4")], check=True)

    out = out_dir / ("%s.mp4" % a.slug)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                    "-i", str(work / "bg.mp4"), "-framerate", str(FPS), "-i", str(ov / "%05d.png"),
                    "-i", str(work / "a.wav"),
                    "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto[v]",
                    "-map", "[v]", "-map", "2:a", "-t", "%.3f" % total_sec, "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                    "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(out)], check=True)

    for p in sorted(work.rglob("*"), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    work.rmdir()
    print("ролик: %s (%.1f с, сцен %d, %.1f МБ)" % (
        out.relative_to(ROOT), total_sec, len(scenes), out.stat().st_size / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main())
