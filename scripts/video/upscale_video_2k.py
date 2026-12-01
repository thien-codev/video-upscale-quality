#!/usr/bin/env python3
"""Upscale video to 2K (2560x1440) using AI upscaling to 1080p then Lanczos to 2K."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def get_video_dimensions(video_path: Path) -> tuple[int, int]:
    """Get video width and height using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json",
        str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    data = json.loads(result.stdout)
    if data.get("streams"):
        stream = data["streams"][0]
        return stream["width"], stream["height"]
    return 1920, 1080  # Default fallback


def upscale_to_2k(input_path: Path, output_path: Path, denoise_strength: float = 0.5) -> dict:
    """Upscale video to 2K (2560x1440) using two-step process."""

    print(f"🎬 Upscaling video to 2K (2560x1440)...")
    print(f"Input:  {input_path}")
    print(f"Output: {output_path}")
    print()

    try:
        # Step 1: AI upscale to 1080p (2x upscaling)
        print("Step 1/2: AI upscaling to 1080p...")
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as temp:
            temp_1080p = Path(temp.name)

        # Get the script directory
        script_dir = Path(__file__).parent
        upscale_script = script_dir / "upscale_video.py"

        cmd = [
            "python",
            str(upscale_script),
            str(input_path),
            "--device", "mps",
            "--tile", "256",
            "--denoise-strength", str(denoise_strength),
            "--crf", "18",
            "--preset", "veryfast",
            "--no-4k",
            "-o", str(temp_1080p),
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        if result.returncode != 0:
            temp_1080p.unlink(missing_ok=True)
            return {
                'success': False,
                'error': f"AI upscaling failed: {result.stderr}",
                'output_path': None,
            }

        print("✅ 1080p AI upscaling complete")
        print()
        print("Step 2/2: Lanczos upscaling to 2K...")

        # Detect video dimensions to handle portrait vs landscape
        width, height = get_video_dimensions(temp_1080p)
        is_portrait = height > width

        if is_portrait:
            # Portrait: scale to fit in 1440x2560
            scale_w, scale_h = 1440, 2560
            print(f"Portrait detected ({width}x{height}) -> scaling to 1440x2560")
        else:
            # Landscape: scale to fit in 2560x1440
            scale_w, scale_h = 2560, 1440
            print(f"Landscape detected ({width}x{height}) -> scaling to 2560x1440")

        # Step 2: Upscale to 2K using Lanczos while preserving aspect ratio and orientation
        vf = f"scale={scale_w}:{scale_h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={scale_w}:{scale_h}:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p"
        cmd = [
            "ffmpeg",
            "-i", str(temp_1080p),
            "-vf", vf,
            "-c:v", "hevc_videotoolbox",
            "-b:v", "80M",
            "-tag:v", "hvc1",
            "-c:a", "aac",
            "-movflags", "+faststart",
            "-metadata:s:v", "rotate=0",
            "-y",
            str(output_path),
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)

        # Clean up temp file
        temp_1080p.unlink(missing_ok=True)

        if result.returncode != 0:
            output_path.unlink(missing_ok=True)
            return {
                'success': False,
                'error': f"Lanczos upscaling failed: {result.stderr}",
                'output_path': None,
            }

        print(f"✅ 2K upscaling complete: {output_path}")

        return {
            'success': True,
            'output_path': str(output_path),
            'error': None,
        }

    except Exception as e:
        return {
            'success': False,
            'error': str(e),
            'output_path': None,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Upscale video to 2K (2560x1440) using AI + Lanczos",
    )
    parser.add_argument("input", type=Path, help="Input video file")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output path")
    parser.add_argument(
        "--denoise-strength",
        type=float,
        default=0.5,
        help="Denoise strength (0=max, 1=preserve noise)",
    )

    args = parser.parse_args(argv)

    input_path = args.input
    if not input_path.is_file():
        raise SystemExit(f"Video not found: {input_path}")

    output_path = args.output or input_path.with_stem(f"{input_path.stem}_2k")

    result = upscale_to_2k(input_path, output_path, args.denoise_strength)

    if not result['success']:
        print(f"❌ Error: {result['error']}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
