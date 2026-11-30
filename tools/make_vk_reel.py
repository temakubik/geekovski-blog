#!/usr/bin/env python3
"""Ролик для ВК: фон (видео или фото) + пиксельные субтитры с эффектом набора + озвучка.

    python3 tools/make_vk_reel.py --slug retro --bg content/vk/reel/retro-bg.jpg \
        --scenes scenes.json --voice Lev

scenes.json: [{"text": "фраза субтитра", "voice": "что произносит голос (если отличается)"}]

Правила (брендбук, п.4):
  Baltica Pixel 13, белый текст на плашке #121B2C, черта #214FBD слева,
  плашка прижата к нижнему краю над зоной интерфейса ВК, компактная межстрочка.
Эффект набора: по 2 символа за кадр, курсор мигает.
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
INK_BG = (18, 27, 44)
ACCENT = (33, 79, 189)
WHITE = (255, 255, 255)
PIXEL = pathlib.Path("/Users/user/Library/Fonts/baltica-pixel-13_regular.otf")
FALLBACK = ROOT / "static" / "fonts" / "SofiaSansExtraCondensed-Variable.woff2"
SIZE, GAP = 64, 78
BOTTOM_MARGIN = 300      # плашка прижата к низу, над интерфейсом ВК
CHARS_PER_FRAME = 2


def font(size: int) -> ImageFont.FreeTypeFont:
    path = PIXEL if PIXEL.exists() else FALLBACK
    return ImageFont.truetype(str(path), size)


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


def tts(text: str, out: pathlib.Path, voice: str) -> float:
    mp3 = out.with_suffix(".mp3")
    subprocess.run([sys.executable, str(ROOT / "tools" / "inworld_tts.py"), "say",
                    "--text", text, "--voice", voice, "--out", str(mp3)], check=True)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(mp3),
                    "-ar", "44100", "-ac", "1", str(out)], check=True)
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "default=nw=1:nk=1", str(out)],
                                capture_output=True, text=True, check=True).stdout.strip())


def compose(bg_path: pathlib.Path, text: str, cursor_on: bool, out: pathlib.Path) -> None:
    img = Image.open(bg_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    veil = Image.new("RGB", (W, H), INK_BG)
    img = Image.blend(img, veil, 0.30)
    d = ImageDraw.Draw(img)
    f = font(SIZE)
    lines = wrap(d, text + ("|" if cursor_on else " "), f, W - 300)
    block = GAP * len(lines)
    top = H - BOTTOM_MARGIN - block
    pad = 26
    d.rectangle([48, top - pad, W - 48, top + block + pad - 18], fill=INK_BG)
    d.rectangle([72, top - pad, 84, top + block + pad - 18], fill=ACCENT)
    y = top
    for line in lines:
        d.text((124, y), line, font=f, fill=WHITE)
        y += GAP
    img.save(out, quality=92)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--bg", required=True, help="фон-изображение 1080×1920")
    ap.add_argument("--scenes", required=True, help="JSON со сценами")
    ap.add_argument("--voice", default="Lev")
    ap.add_argument("--out-dir", default="content/vk/video")
    a = ap.parse_args()

    scenes = json.loads(pathlib.Path(a.scenes).read_text(encoding="utf-8"))
    bg = pathlib.Path(a.bg)
    out_dir = ROOT / a.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="reel-"))

    segments, duration = [], 0.0
    for i, sc in enumerate(scenes, 1):
        spoken = sc.get("voice") or sc["text"]
        wav = work / ("a%02d.wav" % i)
        dur = tts(spoken, wav, a.voice)

        # кадры набора: 0 символов → весь текст, по CHARS_PER_FRAME за кадр
        steps = list(range(0, len(sc["text"]) + 1, CHARS_PER_FRAME))
        if steps[-1] != len(sc["text"]):
            steps.append(len(sc["text"]))
        png_dir = work / ("s%02d" % i)
        png_dir.mkdir()
        for j, cut in enumerate(steps):
            compose(bg, sc["text"][:cut], j % 8 < 6, png_dir / ("%03d.png" % j))
        typing_frames = len(steps)

        # сцена не короче озвучки: держим последний кадр с мигающим курсором
        total_frames = max(int(round(dur * FPS)), typing_frames + 12)
        last = png_dir / ("%03d.png" % (len(steps) - 1))
        seg_dir = work / ("v%02d" % i)
        seg_dir.mkdir()
        for j in range(total_frames):
            dst = seg_dir / ("f%05d.png" % j)
            src = png_dir / ("%03d.png" % j) if j < typing_frames else last
            dst.symlink_to(src)
        seg_video = work / ("v%02d.mp4" % i)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                        "-framerate", str(FPS), "-i", str(seg_dir / "f%05d.png"),
                        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                        "-pix_fmt", "yuv420p", str(seg_video)], check=True)
        segments.append((seg_video, wav, dur))
        duration += dur

    # склейка видео и аудио
    with (work / "vs.txt").open("w") as f:
        for v, _, _ in segments:
            f.write("file '%s'\n" % v)
    # аудио: каждая реплика подряд
    with (work / "as.txt").open("w") as f:
        for _, w_, _ in segments:
            f.write("file '%s'\n" % w_)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(work / "as.txt"), "-ar", "44100", "-ac", "1", str(work / "a.wav")], check=True)
    out = out_dir / ("%s.mp4" % a.slug)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                    "-f", "concat", "-safe", "0", "-i", str(work / "vs.txt"),
                    "-i", str(work / "a.wav"),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "21",
                    "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p", "-shortest", str(out)], check=True)
    for p in sorted(work.rglob("*"), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    work.rmdir()
    print("ролик: %s (%.1f с, %.0f КБ)" % (out.relative_to(ROOT), duration, out.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
