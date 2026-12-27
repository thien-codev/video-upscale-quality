#!/usr/bin/env python3
"""Upscale a video on CPU with FFmpeg (Lanczos). No GPU, MLX or PyTorch needed.

The output fits the target resolution for the scale (orientation aware):
    --scale 2 -> 1920x1080 (1080p)
    --scale 3 -> 2560x1440 (2K)
    --scale 4 -> 3840x2160 (4K)

Progress is printed to stdout as machine-readable lines the backend parses:
    PROGRESS: 42
    ETA: 17
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

TARGETS = {2: (1920, 1080), 3: (2560, 1440), 4: (3840, 2160)}
OUTPUT_NAMES = {2: "output_1080p.mp4", 3: "output_2k.mp4", 4: "output_4k.mp4"}


def emit(line: str) -> None:
    print(line)
    sys.stdout.flush()


def probe(video_path: Path) -> dict:
    """Return width, height, duration (s) and frame count (0 if unknown)."""
    cmd = [
        "ffprobe", "-v", "error", "-protocol_whitelist", "file",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,nb_frames,duration:format=duration",
        "-of", "json", str(video_path),
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    stream = data["streams"][0]
    duration = float(stream.get("duration") or data.get("format", {}).get("duration") or 0)
    try:
        frames = int(stream.get("nb_frames") or 0)
    except ValueError:
        frames = 0
    return {"width": int(stream["width"]), "height": int(stream["height"]),
            "duration": duration, "frames": frames}


def target_size(width: int, height: int, scale: int) -> tuple[int, int]:
    tw, th = TARGETS[scale]
    if height > width:  # portrait
        tw, th = th, tw
    elif height == width:  # square: fit the short side of the target
        tw = th
    return tw, th


def parse_size(text: str) -> tuple[int, int]:
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise SystemExit(f"--size must look like 3840x2160, got {text!r}")
    if w < 2 or h < 2 or w % 2 or h % 2:
        raise SystemExit("--size needs even numbers of at least 2 (yuv420p video)")
    return w, h


def upscale(input_path: Path, output_path: Path, scale: int, crf: int = 20, preset: str = "veryfast",
            size: tuple[int, int] | None = None) -> None:
    info = probe(input_path)
    # --size is the exact output (the backend computed it as source x scale, capped at 4K);
    # without it the old fixed targets per scale apply
    tw, th = size or target_size(info["width"], info["height"], scale)
    emit(f"Input: {info['width']}x{info['height']}, {info['duration']:.1f}s -> output {tw}x{th}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    vf = (f"scale={tw}:{th}:force_original_aspect_ratio=decrease:flags=lanczos,"
          f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p")
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostats", "-protocol_whitelist", "file",
        "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-progress", "pipe:1",
        "-y", str(output_path),
    ]
    emit("PROGRESS: 1")
    start = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    last_pct = 0
    total_us = info["duration"] * 1_000_000
    for line in proc.stdout:
        key, _, value = line.strip().partition("=")
        done = None
        if key == "frame" and info["frames"]:
            done = int(value or 0) / info["frames"]
        elif key in ("out_time_us", "out_time_ms") and total_us and not info["frames"]:
            try:
                done = int(value) / total_us
            except ValueError:
                done = None
        if done is None:
            continue
        pct = max(1, min(99, int(done * 100)))
        if pct > last_pct:
            last_pct = pct
            elapsed = time.time() - start
            emit(f"PROGRESS: {pct}")
            if done > 0:
                emit(f"ETA: {int(elapsed / done - elapsed)}")
    stderr = proc.stderr.read()
    if proc.wait() != 0:
        raise SystemExit(f"FFmpeg failed: {stderr.strip()[-2000:]}")
    emit("PROGRESS: 100")
    emit("ETA: 0")
    emit(f"Saved {output_path} ({output_path.stat().st_size / 1024 / 1024:.1f} MB) in {time.time() - start:.1f}s")


def main() -> int:
    parser = argparse.ArgumentParser(description="Upscale video on CPU (FFmpeg Lanczos)")
    parser.add_argument("input", type=Path, help="Input video path")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="Output file (.mp4) or directory (output_<res>.mp4 is written inside)")
    parser.add_argument("--scale", type=int, default=4, choices=[2, 3, 4],
                        help="2=1080p, 3=2K, 4=4K")
    parser.add_argument("--size", default=None, help="exact output size WxH (overrides the target of --scale)")
    parser.add_argument("--crf", type=int, default=20)
    parser.add_argument("--preset", default="veryfast")
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input file not found: {args.input}")

    out = args.output or args.input.parent / f"output_{args.scale}x"
    if out.suffix == "":
        out = out / OUTPUT_NAMES[args.scale]
    upscale(args.input, out, args.scale, crf=args.crf, preset=args.preset,
            size=parse_size(args.size) if args.size else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
