#!/usr/bin/env python3
"""Assemble Camelot / 柯莱特 30.00s 1920x1080 corporate promo."""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = Path("/workspace/liuyikun-portfolio/portfolio/kelaite-promo-30s")
CLIPS = BASE / "clips"
UI = BASE / "ui"
PREP = BASE / "assemble" / "prep"
QA = BASE / "frames" / "qa"
OUT = BASE / "柯莱特-企业宣传样片-30s.mp4"
AUDIO = BASE / "audio" / "narration-30s.wav"

W, H, FPS = 1920, 1080, 24
DURATION = 30.0
NFRAMES = int(DURATION * FPS)  # 720

FONT_SC_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_SC_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
SC_INDEX = 2  # Simplified Chinese face

PREP.mkdir(parents=True, exist_ok=True)
QA.mkdir(parents=True, exist_ok=True)


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd))
    subprocess.check_call(cmd, **kw)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def font(path, size, index=SC_INDEX):
    return ImageFont.truetype(path, size, index=index)


def load_rgb_still(path) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    return np.array(im)


def kenburns(img: np.ndarray, z: float, cx: float, cy: float) -> np.ndarray:
    h, w = img.shape[:2]
    z = max(1.0, z)
    zw, zh = w / z, h / z
    x0 = cx * w - zw / 2
    y0 = cy * h - zh / 2
    x0 = max(0, min(w - zw, x0))
    y0 = max(0, min(h - zh, y0))
    x1, y1 = x0 + zw, y0 + zh
    src = np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
    dst = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(img, M, (w, h), flags=cv2.INTER_LANCZOS4)


def blend(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    t = max(0.0, min(1.0, t))
    if t <= 0:
        return a
    if t >= 1:
        return b
    return (a.astype(np.float32) * (1 - t) + b.astype(np.float32) * t).astype(np.uint8)


def prep_clip(src: Path, dst: Path, vf: str, duration: float):
    if dst.exists() and dst.stat().st_size > 1000:
        # still refresh if short
        pass
    run([
        "ffmpeg", "-y", "-i", str(src),
        "-t", f"{duration:.3f}",
        "-vf", vf,
        "-r", str(FPS), "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "14",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(dst),
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def frames_of(path: Path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open {path}")
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        fr = cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)
        if fr.shape[1] != W or fr.shape[0] != H:
            fr = cv2.resize(fr, (W, H), interpolation=cv2.INTER_LANCZOS4)
        yield fr
    cap.release()


def cache_frames(path: Path) -> list[np.ndarray]:
    return list(frames_of(path))


# --- subtitles ---
# absolute times aligned to audio timeline
SUBS = [
    (0.40, 3.55, "企业要的，不是一套系统"),
    (3.50, 6.232, "是一套用得上的方法"),
    (6.782, 10.85, "从应用到数据，从实施到运维"),
    (10.80, 13.55, "柯莱特和大型企业并肩"),
    (13.50, 18.374, "把数字化落到生产、财务、物流和客户服务里"),
    (19.024, 22.84, "按需交付，以客户为中心"),
    # last line lives on the end card; no burned subtitle
]


_font_cache = {}


def get_font(kind, size):
    key = (kind, size)
    if key not in _font_cache:
        path = FONT_SC_BOLD if kind == "bold" else FONT_SC_REG
        _font_cache[key] = font(path, size)
    return _font_cache[key]


def draw_subtitles(frame: np.ndarray, t: float) -> np.ndarray:
    # fade out after end card is in
    # dashboard and end card already carry typography; do not double-burn subtitles
    if t >= 18.00:
        return frame
    active = None
    for t0, t1, text in SUBS:
        if t0 - 0.12 <= t <= t1 + 0.12:
            # fade
            fade = 0.12
            if t < t0:
                a = ease((t - (t0 - fade)) / fade)
            elif t > t1:
                a = 1 - ease((t - t1) / fade)
            else:
                a = 1.0
            if a > 0:
                active = (text, a)
                break
    if not active:
        return frame
    text, alpha = active
    if alpha < 0.02:
        return frame

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    fnt = get_font("bold", 46)
    bbox = draw.textbbox((0, 0), text, font=fnt)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    # bottom scrim
    scrim_top = 900
    for y in range(scrim_top, H):
        p = (y - scrim_top) / (H - scrim_top)
        a = int(150 * (p ** 1.15) * alpha)
        draw.line([(0, y), (W, y)], fill=(16, 24, 36, a))
    x = (W - tw) // 2
    y = 980
    # slight shadow
    shadow = (0, 0, 0, int(180 * alpha))
    fill = (255, 255, 255, int(255 * alpha))
    draw.text((x + 2, y + 2), text, font=fnt, fill=shadow)
    draw.text((x, y), text, font=fnt, fill=fill)
    over = np.array(overlay)
    base = frame.copy()
    if base.dtype != np.uint8:
        base = np.clip(base, 0, 255).astype(np.uint8)
    rgb = over[..., :3].astype(np.float32)
    a = (over[..., 3:4].astype(np.float32) / 255.0)
    out = base.astype(np.float32) * (1 - a) + rgb * a
    return out.astype(np.uint8)


def grade(frame: np.ndarray, amount: float = 0.12) -> np.ndarray:
    """Mild contrast + cool shadow, keep it documentary."""
    f = frame.astype(np.float32)
    # lift mid contrast slightly
    f = (f - 128.0) * (1.0 + 0.06 * amount) + 128.0
    # cool the shadows a little (brand blue)
    luma = f.mean(axis=2, keepdims=True) / 255.0
    shadow = np.clip(1.0 - luma * 1.4, 0, 1)
    f[..., 0] = f[..., 0] - 2.0 * amount * shadow[..., 0]  # R down a touch
    f[..., 2] = f[..., 2] + 4.0 * amount * shadow[..., 0]  # B up a touch
    return np.clip(f, 0, 255).astype(np.uint8)


def write_video(frames_iter, n, path: Path):
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-i", str(AUDIO),
        "-map", "0:v:0", "-map", "1:a:0",
        "-t", f"{DURATION:.3f}",
        "-c:v", "libx264", "-preset", "slow", "-crf", "16",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(path),
    ]
    print(f"+ write {n} frames + audio -> {path}")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    count = 0
    for fr in frames_iter:
        if fr.dtype != np.uint8:
            fr = np.clip(fr, 0, 255).astype(np.uint8)
        if fr.shape[0] != H or fr.shape[1] != W:
            fr = cv2.resize(fr, (W, H), interpolation=cv2.INTER_LANCZOS4)
        proc.stdin.write(fr.tobytes())
        count += 1
    proc.stdin.close()
    err = proc.stderr.read()
    rc = proc.wait()
    if rc != 0:
        sys.stderr.write(err.decode("utf-8", "replace")[-3000:])
        raise RuntimeError(f"ffmpeg failed for {path}")
    print(f"  wrote {count} frames")
    if count != n:
        print(f"  WARNING expected {n} got {count}")


def main():
    # Prepare scaled clips (a little longer than used)
    # Towers: crop out the far-right building that may carry signage
    towers_src = CLIPS / "01-towers-morning.mp4"
    towers = PREP / "01-towers-1080.mp4"
    # source 1920x1056; keep left 1540 px (~80%) and full height, then fill 1920x1080
    prep_clip(
        towers_src, towers,
        "crop=1080:1056:80:0,scale=1920:1080:flags=lanczos,setsar=1",
        8.0,
    )
    meeting = PREP / "02-meeting-1080.mp4"
    prep_clip(
        CLIPS / "02-meeting-room.mp4", meeting,
        "scale=1920:1080:flags=lanczos:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1",
        8.0,
    )
    factory = PREP / "03-factory-1080.mp4"
    prep_clip(
        CLIPS / "03-factory-wide.mp4", factory,
        "scale=1920:1080:flags=lanczos:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1",
        8.0,
    )
    warehouse = PREP / "04-warehouse-1080.mp4"
    prep_clip(
        CLIPS / "04-warehouse-aisle.mp4", warehouse,
        "scale=1920:1080:flags=lanczos:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1",
        8.0,
    )

    print("caching frames...")
    vid = {
        "towers": cache_frames(towers),
        "meeting": cache_frames(meeting),
        "factory": cache_frames(factory),
        "warehouse": cache_frames(warehouse),
    }
    for k, v in vid.items():
        print(f"  {k}: {len(v)} frames")

    dash = load_rgb_still(UI / "dashboard.png")
    endc = load_rgb_still(UI / "endcard.png")

    def video_at(name, local_t, start_offset=0.15):
        frames = vid[name]
        idx = int(round((local_t + start_offset) * FPS))
        if idx < 0:
            idx = 0
        if idx >= len(frames):
            idx = len(frames) - 1
        return grade(frames[idx])

    def still_kb(img, local_t, dur, z0, z1):
        t = ease(local_t / max(0.001, dur))
        z = z0 + (z1 - z0) * t
        return kenburns(img, z, 0.5, 0.48)

    # segments: (name, t0, t1, renderer)
    # renderer(local_t, dur) -> frame
    segs = [
        ("towers", 0.00, 6.55, lambda lt, d: video_at("towers", lt, 0.10)),
        ("meeting", 6.30, 11.70, lambda lt, d: video_at("meeting", lt, 0.20)),
        ("factory", 11.45, 15.35, lambda lt, d: video_at("factory", lt, 0.20)),
        ("warehouse", 15.10, 18.30, lambda lt, d: video_at("warehouse", lt, 0.15)),
        ("dashboard", 18.05, 23.45, lambda lt, d: still_kb(dash, lt, d, 1.0, 1.04)),
        ("endcard", 23.20, 30.00, lambda lt, d: still_kb(endc, lt, d, 1.02, 1.0)),
    ]

    def composite_at(t: float) -> np.ndarray:
        layers = []
        for name, t0, t1, fn in segs:
            if t < t0 or t > t1:
                continue
            local = t - t0
            dur = t1 - t0
            fr = fn(local, dur)
            # edge fades for overlap
            fade = 0.25
            a = 1.0
            if t < t0 + fade:
                a = ease((t - t0) / fade)
            elif t > t1 - fade:
                a = 1 - ease((t - (t1 - fade)) / fade)
            layers.append((fr, a, name))
        if not layers:
            return np.zeros((H, W, 3), np.uint8)
        if len(layers) == 1:
            # if a is not 1 at the very start, fade from black
            fr, a, _ = layers[0]
            if a < 0.999 and t < 0.3:
                black = np.zeros_like(fr)
                return blend(black, fr, a)
            return fr
        # blend in list order (later on top)
        acc, a0, _ = layers[0]
        for fr, a, _ in layers[1:]:
            # later layer over earlier; use its own alpha
            acc = blend(acc, fr, a)
        return acc

    def gen():
        for i in range(NFRAMES):
            t = i / FPS
            fr = composite_at(t)
            fr = draw_subtitles(fr, t)
            if i % 24 == 0:
                print(f"  frame {i}/{NFRAMES} t={t:.2f}")
            # QA stills
            qa_times = {0, 12, 24, 48, 72, 96, 120, 144, 168, 192, 216, 240,
                        264, 288, 312, 336, 360, 384, 408, 432, 456, 480,
                        504, 528, 552, 576, 600, 624, 648, 672, 696, 719}
            if i in qa_times:
                Image.fromarray(fr).save(QA / f"t{i:04d}_{t:.2f}s.jpg", quality=90)
            yield fr

    write_video(gen(), NFRAMES, OUT)
    print("DONE", OUT)


if __name__ == "__main__":
    main()
