#!/usr/bin/env python3
"""Upscale images using Real-ESRGAN MLX (4x upscaling)."""

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def upscale_image(input_path: Path, output_path: Path, tile: int = 256, denoise_strength: float = 0.5) -> None:
    """Upscale a single image using Real-ESRGAN MLX."""

    print(f"🖼️  Upscaling image: {input_path}")

    # Load image
    try:
        img = Image.open(input_path)
        print(f"   Input: {img.size[0]}×{img.size[1]} ({img.mode})")
    except Exception as e:
        raise SystemExit(f"Error loading image: {e}")

    # Convert to RGB if necessary
    if img.mode != "RGB":
        img = img.convert("RGB")

    # Import MLX upscaler
    try:
        from realesrgan_mlx.pipeline_mlx import make_upsampler
    except ImportError as exc:
        raise SystemExit(
            "Real-ESRGAN MLX is not installed.\n"
            "Install with: python -m pip install -e ./realesrgan-mlx"
        ) from exc

    # Initialize upscaler
    print("🔧 Loading Real-ESRGAN MLX...")
    upsampler = make_upsampler(
        "realesr-general-x4v3",
        denoise_strength=denoise_strength,
        tile=tile,
    )

    # Convert PIL to numpy array (RGB)
    img_array = np.array(img)

    # Upscale
    print("⚡ Upscaling (4x)...")
    upscaled_array, _ = upsampler.enhance(img_array)

    # Convert back to PIL
    upscaled_img = Image.fromarray(upscaled_array)

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    upscaled_img.save(output_path, quality=95)

    print(f"✅ Output: {upscaled_img.size[0]}×{upscaled_img.size[1]} ({output_path.stat().st_size / 1024 / 1024:.1f} MB)")
    print(f"📁 Saved to: {output_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Upscale images with Real-ESRGAN MLX (4x upscaling)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Input image (JPG, PNG, BMP, WEBP, etc.)")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output path (default: <input>_4x.png)")
    parser.add_argument("--tile", type=int, default=256, help="Tile size for processing")
    parser.add_argument("--denoise-strength", type=float, default=0.5, help="Denoise strength (0=max, 1=preserve noise)")

    args = parser.parse_args(argv)

    input_path = args.input
    if not input_path.is_file():
        raise SystemExit(f"Image not found: {input_path}")

    output_path = args.output or input_path.with_stem(f"{input_path.stem}_4x")

    upscale_image(input_path, output_path, args.tile, args.denoise_strength)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
