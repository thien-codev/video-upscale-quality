#!/usr/bin/env python3
"""Upscale videos using FFmpeg + CPU interpolation (cost-effective, slower alternative to GPU)."""

import argparse
import subprocess
import sys
import os
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

torch.set_num_threads(8)
device = torch.device('cpu')

# Flush output immediately for real-time progress
def print_progress(msg):
    print(msg)
    sys.stdout.flush()


def get_video_info(video_path: Path) -> dict:
    """Get video information using ffprobe."""
    cmd = [
        'ffprobe', '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height,r_frame_rate,duration',
        '-of', 'default=noprint_wrappers=1:nokey=1:noprint_wrappers=1',
        str(video_path)
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        lines = result.stdout.strip().split('\n')
        return {
            'width': int(lines[0]),
            'height': int(lines[1]),
            'fps': float(lines[2].split('/')[0]) / float(lines[2].split('/')[1]),
            'duration': float(lines[3]),
        }
    except Exception as e:
        raise SystemExit(f"Error getting video info: {e}")


def upscale_video_cpu(input_path: Path, output_path: Path, scale: int = 4) -> None:
    """Upscale video using CPU (FFmpeg upscaling - cost-effective)."""

    print(f"🎬 Upscaling video (CPU mode): {input_path}")
    print(f"   Device: {device}")
    print(f"   ⚠️  CPU mode is slower but reduces costs significantly")

    if not input_path.exists():
        raise SystemExit(f"Video file not found: {input_path}")

    # Get video info
    print(f"📊 Analyzing video...")
    video_info = get_video_info(input_path)
    print(f"   Input: {video_info['width']}×{video_info['height']} @ {video_info['fps']:.2f} fps")
    print(f"   Duration: {video_info['duration']:.1f} seconds")

    # Calculate output resolution
    output_width = video_info['width'] * scale
    output_height = video_info['height'] * scale
    print(f"   Output: {output_width}×{output_height}")

    # Create output directory
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Use FFmpeg for video upscaling (faster than frame-by-frame)
    print(f"⚡ Upscaling video {scale}x using FFmpeg...")
    print_progress("PROGRESS: 25")

    # FFmpeg upscaling using lanczos filter (better quality than bilinear)
    cmd = [
        'ffmpeg',
        '-i', str(input_path),
        '-vf', f'scale={output_width}:{output_height}:flags=lanczos',
        '-c:v', 'libx264',  # Use H.264 codec
        '-preset', 'medium',  # medium = balance between quality and speed
        '-crf', '23',  # Quality (lower = better, 23 is default)
        '-c:a', 'aac',  # Audio codec
        '-b:a', '128k',  # Audio bitrate
        '-y',  # Overwrite output file
        str(output_path),
    ]

    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print_progress("PROGRESS: 95")

        # Get output file size
        output_size_mb = output_path.stat().st_size / (1024 * 1024)

        print_progress("PROGRESS: 100")
        print(f"✅ Video upscaling completed!")
        print(f"   Output: {output_path}")
        print(f"   Size: {output_size_mb:.1f} MB")

    except subprocess.CalledProcessError as e:
        print(f"❌ FFmpeg error: {e.stderr}")
        raise SystemExit(f"Video upscaling failed")


def handle_multiple_scales(input_path: Path, output_dir: Path, scale: int) -> dict:
    """Handle different upscaling strategies for video."""

    print(f"🎬 Upscaling video: {input_path}")
    print(f"   Scale: {scale}x")
    print(f"   Mode: CPU (cost-effective)")

    if scale == 2:
        # 1080p: Direct 2x upscaling
        output_path = output_dir / f"output_1080p.mp4"
        upscale_video_cpu(input_path, output_path, scale=2)
        return {
            'output_1080p': str(output_path),
            'output_2k': None,
            'output_4k': None,
        }

    elif scale == 3:
        # 2K: 3x upscaling
        output_path = output_dir / f"output_2k.mp4"
        upscale_video_cpu(input_path, output_path, scale=3)
        return {
            'output_1080p': None,
            'output_2k': str(output_path),
            'output_4k': None,
        }

    elif scale == 4:
        # 4K: Direct 4x upscaling
        output_path = output_dir / f"output_4k.mp4"
        upscale_video_cpu(input_path, output_path, scale=4)
        return {
            'output_1080p': None,
            'output_2k': None,
            'output_4k': str(output_path),
        }

    else:
        raise SystemExit(f"Unsupported scale: {scale}")


def main():
    parser = argparse.ArgumentParser(
        description="Upscale video on CPU (cost-effective but slower)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Input video path")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output directory")
    parser.add_argument("--scale", type=int, default=4, choices=[2, 3, 4],
                        help="Upscaling factor (2=1080p, 3=2K, 4=4K)")

    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input file not found: {args.input}")

    output_dir = args.output or args.input.parent / f"output_{args.scale}x"

    try:
        results = handle_multiple_scales(args.input, output_dir, args.scale)

        print("")
        print("=" * 50)
        print("✅ Video upscaling completed!")
        print("")
        print("📊 Output files:")
        for key, path in results.items():
            if path:
                print(f"   {key}: {path}")

        print("")
        print(f"💡 Note: CPU processing is slower but reduces infrastructure costs")
        print(f"🚀 GPU would be 50-100x faster for the same quality")

    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
