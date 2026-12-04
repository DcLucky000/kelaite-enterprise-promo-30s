#!/usr/bin/env python3
"""Concatenate VO segments with planned silences and pad to exactly 30.00s."""
from __future__ import annotations
import json, subprocess
from pathlib import Path

BASE = Path("/workspace/liuyikun-portfolio/portfolio/kelaite-promo-30s")
AUDIO = BASE / "audio"
OUT = AUDIO / "narration-30s.wav"
PLAN = AUDIO / "timeline.json"

PRE = 0.40
GAP12 = 0.55
GAP23 = 0.65
GAP34 = 0.70
TOTAL = 30.0


def probe(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    )
    return float(out.decode().strip())


def run(cmd):
    print("+", " ".join(str(c) for c in cmd))
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    segs = [AUDIO / f"seg{i}.wav" for i in range(1, 5)]
    durs = [probe(p) for p in segs]
    print("seg durs", durs)
    t = PRE
    marks = {"pre": PRE}
    cues = []
    labels = [
        "企业要的，不是一套系统，是一套用得上的方法。",
        "从应用到数据，从实施到运维，柯莱特和大型企业并肩，把数字化落到生产、财务、物流和客户服务里。",
        "按需交付，以客户为中心。",
        "柯莱特，企业数字化的战略伙伴。",
    ]
    gaps = [GAP12, GAP23, GAP34]
    for i, (d, text) in enumerate(zip(durs, labels), 1):
        cues.append({"seg": i, "start": round(t, 3), "end": round(t + d, 3), "text": text})
        t += d
        if i < 4:
            t += gaps[i - 1]
    vo_end = t
    print("VO ends at", vo_end, "pad", TOTAL - vo_end)

    # build silence files
    silences = {
        "pre": PRE,
        "g12": GAP12,
        "g23": GAP23,
        "g34": GAP34,
        "post": max(0.05, TOTAL - vo_end),
    }
    sil_paths = {}
    for name, dur in silences.items():
        p = AUDIO / f"sil_{name}.wav"
        run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
            "-t", f"{dur:.3f}", "-c:a", "pcm_s16le", str(p),
        ])
        sil_paths[name] = p

    # concat: pre, s1, g12, s2, g23, s3, g34, s4, post
    order = [
        sil_paths["pre"], segs[0], sil_paths["g12"], segs[1],
        sil_paths["g23"], segs[2], sil_paths["g34"], segs[3], sil_paths["post"],
    ]
    lst = AUDIO / "concat.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in order))
    raw = AUDIO / "narration-raw.wav"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
        "-c:a", "pcm_s16le", str(raw),
    ])
    # loudnorm + exact 30s trim
    run([
        "ffmpeg", "-y", "-i", str(raw),
        "-af", "loudnorm=I=-16:LRA=11:TP=-1.5,atrim=0:30,apad=pad_dur=30,atrim=0:30",
        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
        str(OUT),
    ])
    print("out duration", probe(OUT))
    plan = {
        "cues": cues,
        "vo_end": vo_end,
        "total": TOTAL,
        "voice": "zh-CN-YunjianNeural",
        "rate": "-12%",
        "seg_durs": durs,
        "silences": silences,
    }
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2))
    print("wrote", OUT, PLAN)


if __name__ == "__main__":
    main()
