#!/usr/bin/env python3
"""Upscale images on CPU with Pillow (Lanczos). No GPU, MLX or PyTorch needed.

Prints machine-readable progress lines ("PROGRESS: 50") that the backend parses.
"""

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

Image.MAX_IMAGE_PIXELS = 500_000_000


def print_progress(msg: str) -> None:
    print(msg)
    sys.stdout.flush()


def upscale_image_cpu(input_path: Path, output_path: Path, scale: int = 4, tile: int = 256,
                      denoise_strength: float = 0.5, sharpening: float = 0.0,
                      output_format: str = None, size: tuple[int, int] | None = None) -> None:
    """Upscale an image with Lanczos resampling, then optional denoise and sharpening.

    denoise_strength follows the GPU script: 1.0 keeps the image as is, 0.0 is the
    strongest denoise.
    """
    print(f"Upscaling image (CPU mode): {input_path}")
    try:
        img = Image.open(input_path)
        print(f"   Input: {img.size[0]}x{img.size[1]} ({img.mode})")
    except Exception as e:
        raise SystemExit(f"Error loading image: {e}")

    if img.mode != "RGB":
        img = img.convert("RGB")
    print_progress("PROGRESS: 10")

    # --size is the exact output computed by the backend (source x scale, capped at 4K)
    target = size or (img.size[0] * scale, img.size[1] * scale)
    upscaled = img.resize(target, Image.LANCZOS)
    print_progress("PROGRESS: 70")

    # 1.0 = preserve detail, 0.0 = max denoise
    denoise_amount = max(0.0, min(1.0, 1.0 - float(denoise_strength)))
    if denoise_amount > 0:
        print(f"Applying denoise ({denoise_amount:.2f})")
        blurred = upscaled.filter(ImageFilter.GaussianBlur(radius=1.5))
        upscaled = Image.blend(upscaled, blurred, denoise_amount * 0.6)
    print_progress("PROGRESS: 85")

    if sharpening > 0:
        print(f"Applying sharpening ({sharpening})")
        upscaled = ImageEnhance.Sharpness(upscaled).enhance(1.0 + sharpening / 100.0)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    print_progress("PROGRESS: 95")

    fmt = (output_format or output_path.suffix.lstrip(".")).lower()
    if fmt in ("jpg", "jpeg"):
        upscaled.save(output_path, format="JPEG", quality=95)
    elif fmt == "png":
        upscaled.save(output_path, format="PNG")
    elif fmt == "webp":
        upscaled.save(output_path, format="WEBP", quality=95)
    else:
        upscaled.save(output_path)

    print_progress("PROGRESS: 100")
    print(f"Output: {upscaled.size[0]}x{upscaled.size[1]}")
    print(f"Saved to: {output_path}")


def parse_size(text: str) -> tuple[int, int]:
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise SystemExit(f"--size must look like 3840x2160, got {text!r}")
    if w < 1 or h < 1:
        raise SystemExit("--size must be positive")
    return w, h


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Upscale image on CPU (Lanczos)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Input image path")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output image path")
    parser.add_argument("--scale", type=int, default=4, choices=[2, 3, 4, 8], help="Upscaling factor")
    parser.add_argument("--tile", type=int, default=256, help="Tile size (unused on CPU)")
    # The backend sends --denoise-strength (same flag as the GPU script); --denoise is kept for old callers.
    parser.add_argument("--denoise-strength", "--denoise", dest="denoise", type=float, default=1.0,
                        help="Denoise strength: 1.0 keeps detail, 0.0 is the strongest denoise")
    parser.add_argument("--sharpening", type=float, default=0.0, help="Sharpening amount (0-100)")
    parser.add_argument("--output-format", type=str, default=None, help="Output format (jpg, png, webp)")
    parser.add_argument("--size", type=str, default=None, help="Exact output size WxH (overrides --scale)")
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input file not found: {args.input}")

    output_path = args.output or args.input.with_stem(f"{args.input.stem}_{args.scale}x_cpu")
    upscale_image_cpu(args.input, output_path, scale=args.scale, tile=args.tile,
                      denoise_strength=args.denoise, sharpening=args.sharpening,
                      output_format=args.output_format, size=parse_size(args.size) if args.size else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
