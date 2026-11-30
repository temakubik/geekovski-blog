#!/usr/bin/env python3
"""Ролик для ВК: живой фон + пиксельные субтитры с эффектом набора + озвучка.

    python3 tools/make_vk_reel.py --slug retro --bg content/vk/reel/retro-bg.mp4 \
        --scenes scenes.json --voice Lev

Фон — видео (mp4) или картинка. Видео зацикливается и кропится в вертикаль 1080×1920,
субтитры кладутся сверху прозрачным оверлеем (кадры с альфой): фон не пересчитывается,
ролик собирается быстро, движение сохраняется.

scenes.json: [{"text": "надпись", "voice": "что произносит голос, если отличается"}]

Правила (брендбук, п.4): Baltica Pixel 13, белый текст на плашке #121B2C,
черта #214FBD слева, плашка прижата к низу над зоной интерфейса ВК.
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


def overlay(text: str, cursor_on: bool, out: pathlib.Path) -> None:
    """Кадр с прозрачным фоном: только плашка и текст."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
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
    img.save(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--bg", required=True, help="видео или картинка-фон")
    ap.add_argument("--scenes", required=True, help="JSON со сценами")
    ap.add_argument("--voice", default="Lev")
    ap.add_argument("--out-dir", default="content/vk/video")
    a = ap.parse_args()

    scenes = json.loads(pathlib.Path(a.scenes).read_text(encoding="utf-8"))
    bg = pathlib.Path(a.bg)
    if not bg.exists():
        sys.exit("✗ нет фона: %s" % bg)
    out_dir = ROOT / a.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="reel-"))
    frames = work / "ov"
    frames.mkdir()

    # 1. озвучка и раскладка кадров оверлея
    audios, total_frames = [], 0
    for i, sc in enumerate(scenes, 1):
        wav = work / ("a%02d.wav" % i)
        dur = tts(sc.get("voice") or sc["text"], wav, a.voice)
        audios.append(wav)

        text = sc["text"]
        steps = list(range(0, len(text) + 1, CHARS_PER_FRAME))
        if steps[-1] != len(text):
            steps.append(len(text))
        total = max(int(round(dur * FPS)), len(steps) + 12)

        for j in range(total):
            cut = steps[j] if j < len(steps) else len(text)
            cursor = True if j < len(steps) else (j % 8 < 6)
            overlay(text[:cut], cursor, frames / ("%05d.png" % total_frames))
            total_frames += 1

    total_sec = total_frames / FPS

    # 2. аудио: реплики подряд
    with (work / "as.txt").open("w") as f:
        for w_ in audios:
            f.write("file '%s'\n" % w_)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(work / "as.txt"), "-ar", "44100", "-ac", "1", str(work / "a.wav")], check=True)

    # 3. фон + оверлей
    out = out_dir / ("%s.mp4" % a.slug)
    graph = ("[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1[bg];"
             "[bg][1:v]overlay=0:0:format=auto[v]" % (W, H, W, H))
    if bg.suffix.lower() in (".mp4", ".mov", ".webm"):
        cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
               "-stream_loop", "-1", "-i", str(bg),
               "-framerate", str(FPS), "-i", str(frames / "%05d.png"),
               "-i", str(work / "a.wav"),
               "-filter_complex", graph, "-map", "[v]", "-map", "2:a",
               "-t", "%.3f" % total_sec, "-r", str(FPS),
               "-c:v", "libx264", "-preset", "medium", "-crf", "21",
               "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p", str(out)]
    else:
        cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
               "-loop", "1", "-i", str(bg),
               "-framerate", str(FPS), "-i", str(frames / "%05d.png"),
               "-i", str(work / "a.wav"),
               "-filter_complex", graph, "-map", "[v]", "-map", "2:a",
               "-t", "%.3f" % total_sec, "-r", str(FPS),
               "-c:v", "libx264", "-preset", "medium", "-crf", "21",
               "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p", str(out)]
    subprocess.run(cmd, check=True)

    for p in sorted(work.rglob("*"), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    work.rmdir()
    print("ролик: %s (%.1f с, %d кадров, %.0f КБ)" % (
        out.relative_to(ROOT), total_sec, total_frames, out.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
