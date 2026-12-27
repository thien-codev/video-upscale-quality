#!/usr/bin/env python3
"""Upscale images using Real-ESRGAN MLX (4x upscaling)."""

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

# Flush output immediately for real-time progress
def print_progress(msg):
    print(msg)
    sys.stdout.flush()


def upscale_image(input_path: Path, output_path: Path, scale: int = 4, tile: int = 256, denoise_strength: float = 0.5, sharpening: float = 0.0, output_format: str = None,
                  size: tuple = None) -> None:
    """Upscale a single image using Real-ESRGAN MLX with optional sharpening.

    size (W, H) is the exact output the backend computed (source x scale, capped at 4K). The model
    pass is the smallest that reaches it (2x or 4x), then Lanczos fits it exactly."""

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

    if size:
        ratio = max(size[0] / img.size[0], size[1] / img.size[1])
        scale = 2 if ratio <= 2 else 4  # never run a bigger model pass than the target needs

    # Handle 8x as double upscaling (4x + 2x)
    if scale == 8:
        print(f"🔧 Loading Real-ESRGAN MLX (8x = 4x + 2x)...")
        print_progress("PROGRESS: 10")

        # First pass: 4x upscaling
        upsampler_4x = make_upsampler(
            "realesr-general-x4v3",
            denoise_strength=denoise_strength,
            tile=tile,
        )

        img_array = np.array(img)
        print(f"⚡ First pass: Upscaling 4x...")
        upscaled_4x_array, _ = upsampler_4x.enhance(img_array)
        print_progress("PROGRESS: 50")

        # Second pass: 2x upscaling on the 4x result
        upsampler_2x = make_upsampler(
            "RealESRGAN_x2plus",
            denoise_strength=denoise_strength,
            tile=tile,
        )

        print(f"⚡ Second pass: Upscaling 2x...")
        upscaled_array, _ = upsampler_2x.enhance(upscaled_4x_array)
        print_progress("PROGRESS: 75")

        upscaled_img = Image.fromarray(upscaled_array)
    else:
        # Initialize upscaler for 2x, 3x, or 4x
        print(f"🔧 Loading Real-ESRGAN MLX...")
        print_progress("PROGRESS: 10")
        if scale == 2:
            model_name = "RealESRGAN_x2plus"
        elif scale == 3:
            model_name = "realesr-general-x4v3"  # Use 4x model for 3x (will downscale after)
        else:  # scale == 4
            model_name = f"realesr-general-x{scale}v3"

        upsampler = make_upsampler(
            model_name,
            denoise_strength=denoise_strength,
            tile=tile,
        )

        # Convert PIL to numpy array (RGB)
        img_array = np.array(img)
        print_progress("PROGRESS: 25")

        # Upscale
        actual_scale = 4 if scale == 3 else scale
        print(f"⚡ Upscaling ({actual_scale}x)...")
        upscaled_array, _ = upsampler.enhance(img_array)
        print_progress("PROGRESS: 60")

        # Convert back to PIL
        upscaled_img = Image.fromarray(upscaled_array)

        # Downscale if 3x (use 4x model then downscale to 3x)
        if scale == 3:
            target_width = int(upscaled_img.size[0] * 0.75)
            target_height = int(upscaled_img.size[1] * 0.75)
            upscaled_img = upscaled_img.resize((target_width, target_height), Image.Resampling.LANCZOS)
            print(f"📉 Downscaled to 3x")

        print_progress("PROGRESS: 75")

    if size and upscaled_img.size != tuple(size):
        upscaled_img = upscaled_img.resize(tuple(size), Image.Resampling.LANCZOS)

    # Apply sharpening if requested (slider 0-100 → factor 1.0-2.0)
    if sharpening > 0:
        sharpening_factor = 1.0 + (sharpening / 100.0)
        print(f"🔆 Applying sharpening (factor: {sharpening_factor:.2f})...")
        enhancer = ImageEnhance.Sharpness(upscaled_img)
        upscaled_img = enhancer.enhance(sharpening_factor)

    print_progress("PROGRESS: 90")

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Determine format from output_format param or file extension
    fmt = output_format or output_path.suffix.lstrip('.').upper()
    if fmt.lower() in ['jpg', 'jpeg']:
        upscaled_img.save(output_path, format='JPEG', quality=95)
    elif fmt.lower() == 'png':
        upscaled_img.save(output_path, format='PNG')
    else:
        upscaled_img.save(output_path, quality=95)

    print_progress("PROGRESS: 100")

    print(f"✅ Output: {upscaled_img.size[0]}×{upscaled_img.size[1]} ({output_path.stat().st_size / 1024 / 1024:.1f} MB)")
    print(f"📁 Saved to: {output_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Upscale images with Real-ESRGAN MLX",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Input image (JPG, PNG, BMP, WEBP, etc.)")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output path (default: <input>_<scale>x.png)")
    parser.add_argument("--scale", type=int, default=4, choices=[2, 3, 4, 8], help="Upscale factor (2x, 3x, 4x, or 8x=4x+2x)")
    parser.add_argument("--tile", type=int, default=256, help="Tile size for processing")
    parser.add_argument("--denoise-strength", type=float, default=0.5, help="Denoise strength (0=max, 1=preserve noise)")
    parser.add_argument("--sharpening", type=float, default=0.0, help="Sharpening strength (0-100, 0=none, 100=max)")
    parser.add_argument("--output-format", type=str, default=None, help="Output format (jpg, png, webp, etc)")
    parser.add_argument("--size", type=str, default=None, help="Exact output size WxH (overrides --scale)")

    args = parser.parse_args(argv)

    input_path = args.input
    if not input_path.is_file():
        raise SystemExit(f"Image not found: {input_path}")

    output_path = args.output or input_path.with_stem(f"{input_path.stem}_{args.scale}x")

    upscale_image(input_path, output_path, args.scale, args.tile, args.denoise_strength, args.sharpening, args.output_format,
                  size=tuple(int(v) for v in args.size.lower().split('x')) if args.size else None)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
