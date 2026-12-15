#!/usr/bin/env python3
"""Upscale images using PyTorch CPU (cost-effective, slower alternative to GPU)."""

import argparse
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageEnhance, ImageFilter

# Flush output immediately for real-time progress
def print_progress(msg):
    print(msg)
    sys.stdout.flush()

# Force CPU mode
torch.set_num_threads(8)
device = torch.device('cpu')


def upscale_image_cpu(input_path: Path, output_path: Path, scale: int = 4, tile: int = 256,
                       denoise_strength: float = 0.5, sharpening: float = 0.0, output_format: str = None) -> None:
    """Upscale image using CPU (bilinear interpolation - cost-effective but lower quality)."""

    print(f"🖼️  Upscaling image (CPU mode): {input_path}")
    print(f"   Device: {device}")
    print(f"   ⚠️  CPU mode is slower but reduces costs")

    # Load image
    try:
        img = Image.open(input_path)
        print(f"   Input: {img.size[0]}×{img.size[1]} ({img.mode})")
    except Exception as e:
        raise SystemExit(f"Error loading image: {e}")

    # Convert to RGB if necessary
    if img.mode != "RGB":
        img = img.convert("RGB")

    # Handle 8x as double upscaling (4x + 2x)
    if scale == 8:
        print(f"🔧 CPU Upscaling: 8x = 4x + 2x (bilinear interpolation)...")
        print_progress("PROGRESS: 10")

        # First pass: 4x upscaling
        print(f"⚡ First pass: Upscaling 4x...")
        img_array = np.array(img)
        img_torch = torch.from_numpy(img_array).float().permute(2, 0, 1).unsqueeze(0) / 255.0
        img_torch = img_torch.to(device)

        upscaled_4x = F.interpolate(img_torch, scale_factor=4, mode='bilinear', align_corners=False)
        upscaled_4x_array = (upscaled_4x.squeeze(0).permute(1, 2, 0) * 255).clamp(0, 255).byte().cpu().numpy()
        upscaled_4x_img = Image.fromarray(upscaled_4x_array)
        print_progress("PROGRESS: 50")

        # Second pass: 2x upscaling
        print(f"⚡ Second pass: Upscaling 2x...")
        upscaled_4x_array = np.array(upscaled_4x_img)
        img_torch = torch.from_numpy(upscaled_4x_array).float().permute(2, 0, 1).unsqueeze(0) / 255.0
        img_torch = img_torch.to(device)

        upscaled_array = F.interpolate(img_torch, scale_factor=2, mode='bilinear', align_corners=False)
        upscaled_array = (upscaled_array.squeeze(0).permute(1, 2, 0) * 255).clamp(0, 255).byte().cpu().numpy()
        upscaled_img = Image.fromarray(upscaled_array)
        print_progress("PROGRESS: 75")

    else:
        # Initialize upscaler for 2x, 3x, or 4x using CPU
        print(f"🔧 CPU Upscaling: {scale}x (bilinear interpolation)...")
        print_progress("PROGRESS: 10")

        img_array = np.array(img)
        img_torch = torch.from_numpy(img_array).float().permute(2, 0, 1).unsqueeze(0) / 255.0
        img_torch = img_torch.to(device)

        print(f"⚡ Upscaling {scale}x...")
        upscaled = F.interpolate(img_torch, scale_factor=scale, mode='bilinear', align_corners=False)
        print_progress("PROGRESS: 50")

        upscaled_array = (upscaled.squeeze(0).permute(1, 2, 0) * 255).clamp(0, 255).byte().cpu().numpy()
        upscaled_img = Image.fromarray(upscaled_array)
        print_progress("PROGRESS: 75")

    # Apply denoising (simple Gaussian blur approximation)
    if denoise_strength > 0:
        print(f"🔧 Applying denoising ({denoise_strength})...")
        print_progress("PROGRESS: 85")
        # Simple denoising: blend with blurred version
        blur_img = upscaled_img.filter(ImageFilter.GaussianBlur(radius=2))
        alpha = denoise_strength
        upscaled_img = Image.blend(upscaled_img, blur_img, alpha)

    # Apply sharpening
    if sharpening > 0:
        print(f"🔆 Applying sharpening ({sharpening})...")
        enhancer = ImageEnhance.Sharpness(upscaled_img)
        sharpening_factor = 1.0 + (sharpening / 100.0)
        upscaled_img = enhancer.enhance(sharpening_factor)

    # Create output directory
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Save output image
    print_progress("PROGRESS: 95")

    # Determine format from output_format param or file extension
    fmt = output_format or output_path.suffix.lstrip('.').upper()
    if fmt.lower() in ['jpg', 'jpeg']:
        upscaled_img.save(output_path, format='JPEG', quality=95)
    elif fmt.lower() == 'png':
        upscaled_img.save(output_path, format='PNG')
    else:
        upscaled_img.save(output_path, quality=95)

    print_progress("PROGRESS: 100")
    output_resolution = upscaled_img.size
    print(f"✅ Output: {output_resolution[0]}×{output_resolution[1]}")
    print(f"📁 Saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Upscale image on CPU (cost-effective but slower)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Input image path")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output image path")
    parser.add_argument("--scale", type=int, default=4, choices=[2, 3, 4, 8], help="Upscaling factor (2x, 3x, 4x, or 8x)")
    parser.add_argument("--tile", type=int, default=256, help="Tile size (unused for CPU)")
    parser.add_argument("--denoise", type=float, default=0.5, help="Denoise strength (0.0-1.0)")
    parser.add_argument("--sharpening", type=float, default=0.0, help="Sharpening amount (0-100)")
    parser.add_argument("--output-format", type=str, default=None, help="Output format (jpg, png, webp, etc)")

    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input file not found: {args.input}")

    output_path = args.output or args.input.with_stem(f"{args.input.stem}_{args.scale}x_cpu")

    try:
        upscale_image_cpu(
            args.input,
            output_path,
            scale=args.scale,
            tile=args.tile,
            denoise_strength=args.denoise,
            sharpening=args.sharpening,
            output_format=args.output_format,
        )
        print("")
        print("⏱️  CPU Upscaling completed!")
        print(f"💡 Tip: GPU would be 50-100x faster for the same task")
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
