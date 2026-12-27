#!/usr/bin/env python3
"""Upscale images on CPU. No GPU or MLX needed.

Two engines, reported on a "MODE: ai" / "MODE: lanczos" line:

  ai       the small Real-ESRGAN model realesr-general-x4v3 through PyTorch (CPU), run 4x in
           tiles and then resized to the exact target size with Lanczos
  lanczos  plain Pillow Lanczos; used when PyTorch or the weights are missing, or the AI
           run fails (a "WARNING:" line says why). It never crashes because of the AI part.

Environment:
  MODEL_DIR                  folder with realesr-general-x4v3.pth (default <repo>/models, /app/models in Docker)
  AI_THREADS                 PyTorch threads (default: CPU count / WORKER_CONCURRENCY when that is set)
  AI_TILE / AI_TILE_PAD      tile size (default: --tile, 256) and context pixels around a tile (default 16)
  AI_MAX_MODEL_PIXELS        larger inputs are shrunk to this size before the model runs (default 4000000)
  CPU_AI_MAX_INPUT_PIXELS    inputs above this are rejected (default 16000000)

Input handling: EXIF orientation is applied first (the backend sizes the output from the rotated
dimensions). Only the first frame of an animated image is used ("NOTE:" line). Alpha (RGBA, LA, P with
transparency) is kept for PNG/WebP: RGB goes through the AI, alpha through Lanczos. JPEG output is
flattened onto white. CMYK and 16-bit images are converted to 8-bit RGB.

Prints machine-readable progress lines ("PROGRESS: 50") that the backend parses.
"""

import argparse
import math
import os
import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

Image.MAX_IMAGE_PIXELS = 500_000_000

WEIGHTS_NAME = "realesr-general-x4v3.pth"
MODEL_SCALE = 4
DEFAULT_MAX_INPUT_PIXELS = 16_000_000
DEFAULT_MAX_MODEL_PIXELS = 4_000_000


def print_progress(msg: str) -> None:
    print(msg)
    sys.stdout.flush()


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.environ.get(name, default)))
    except ValueError:
        return default


def default_threads() -> int:
    try:
        cpus = len(os.sched_getaffinity(0))
    except AttributeError:
        cpus = os.cpu_count() or 1
    if os.environ.get("WORKER_CONCURRENCY"):
        return max(1, cpus // _env_int("WORKER_CONCURRENCY", 1))
    return cpus


def _to_uint8_rgb_or_rgba(img: Image.Image) -> Image.Image:
    """Return an 8-bit RGB or RGBA image for any input mode."""
    import numpy as np
    mode = img.mode
    if mode in ("I;16", "I;16L", "I;16B", "I", "F"):
        arr = np.asarray(img).astype(np.float64)
        peak = float(arr.max()) if arr.size else 0.0
        if peak > 255:  # 16-bit data: scale the full range, not just clip it
            arr = arr * (255.0 / (65535.0 if peak <= 65535 else peak))
        return Image.fromarray(np.clip(np.rint(arr), 0, 255).astype(np.uint8), "L").convert("RGB")
    if mode == "P":
        return img.convert("RGBA" if "transparency" in img.info else "RGB")
    if mode in ("RGBA", "RGB"):
        return img
    if mode in ("LA", "PA", "La", "RGBa") or (mode == "L" and "transparency" in img.info):
        return img.convert("RGBA")
    return img.convert("RGB")  # L, 1, CMYK, YCbCr, LAB, HSV


def load_image(path: Path, max_pixels: int) -> tuple[Image.Image, Image.Image | None]:
    """Open an image safely. Returns (8-bit RGB, alpha channel or None), EXIF-rotated, first frame."""
    try:
        img = Image.open(path)
    except Image.DecompressionBombError as e:
        raise SystemExit(f"image_too_large: {e}")
    except Exception as e:
        raise SystemExit(f"Error loading image: {e}")
    print(f"   Input: {img.size[0]}x{img.size[1]} ({img.mode})")
    if img.size[0] * img.size[1] > max_pixels:  # before any decode or convert
        raise SystemExit(f"image_too_large: {img.size[0]}x{img.size[1]} is more than {max_pixels // 1_000_000} megapixels")
    try:
        frames = getattr(img, "n_frames", 1)
        if frames > 1:
            img.seek(0)
            print(f"NOTE: animated image with {frames} frames; only the first frame is upscaled")
        img.load()
        img = ImageOps.exif_transpose(img)
        img = _to_uint8_rgb_or_rgba(img)
    except Image.DecompressionBombError as e:
        raise SystemExit(f"image_too_large: {e}")
    except Exception as e:
        raise SystemExit(f"Error loading image: {e}")
    if img.mode == "RGBA":
        alpha = img.getchannel("A")
        return img.convert("RGB"), alpha
    return img, None


def model_dir() -> Path:
    env = os.environ.get("MODEL_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[2] / "models"


def model_input_size(width: int, height: int, target: tuple[int, int], max_pixels: int) -> tuple[int, int]:
    """Size fed to the 4x model. Normally the source itself; a huge source is shrunk to
    max_pixels, but never so far that 4x the result would be smaller than the target."""
    if width * height <= max_pixels:
        return width, height
    f = math.sqrt(max_pixels / (width * height))
    need_w, need_h = math.ceil(target[0] / MODEL_SCALE), math.ceil(target[1] / MODEL_SCALE)
    return min(width, max(need_w, round(width * f))), min(height, max(need_h, round(height * f)))


def upscale_with_ai(img: Image.Image, target: tuple[int, int], tile: int = 256) -> Image.Image | None:
    """Run the 4x model and resize to target. Returns None (after a WARNING line) when the AI
    engine cannot be used for any reason."""
    weights = model_dir() / WEIGHTS_NAME
    if not weights.is_file():
        print(f"WARNING: AI weights not found at {weights}; using Lanczos")
        return None
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import numpy as np
        import realesrgan_compact as engine
    except Exception as e:  # ImportError when torch is not installed
        print(f"WARNING: PyTorch is not available ({e}); using Lanczos")
        return None
    try:
        model = engine.load_model(weights, _env_int("AI_THREADS", default_threads()))
        in_w, in_h = model_input_size(img.size[0], img.size[1], target,
                                      _env_int("AI_MAX_MODEL_PIXELS", DEFAULT_MAX_MODEL_PIXELS))
        src = img if (in_w, in_h) == img.size else img.resize((in_w, in_h), Image.LANCZOS)
        if src is not img:
            print(f"   Large input: model runs on {in_w}x{in_h}")
        arr = np.asarray(src, dtype=np.uint8)

        def on_tile(done: int, total: int) -> None:
            print_progress(f"PROGRESS: {10 + int(60 * done / total)}")

        out = engine.upscale_array(model, arr, tile=_env_int("AI_TILE", tile, 32),
                                   pad=_env_int("AI_TILE_PAD", 16, 0), on_tile=on_tile)
        del arr
        result = Image.fromarray(out)
        del out
        return result if result.size == target else result.resize(target, Image.LANCZOS)
    except Exception as e:  # includes MemoryError and torch RuntimeError
        print(f"WARNING: AI upscaling failed ({type(e).__name__}: {e}); using Lanczos")
        return None


def upscale_image_cpu(input_path: Path, output_path: Path, scale: int = 4, tile: int = 256,
                      denoise_strength: float = 0.5, sharpening: float = 0.0,
                      output_format: str = None, size: tuple[int, int] | None = None,
                      max_input_pixels: int | None = None) -> None:
    """Upscale an image with Lanczos resampling, then optional denoise and sharpening.

    denoise_strength follows the GPU script: 1.0 keeps the image as is, 0.0 is the
    strongest denoise.
    """
    print(f"Upscaling image (CPU mode): {input_path}")
    limit = max_input_pixels or _env_int("CPU_AI_MAX_INPUT_PIXELS", DEFAULT_MAX_INPUT_PIXELS)
    img, alpha = load_image(input_path, limit)
    print_progress("PROGRESS: 10")

    # --size is the exact output computed by the backend (EXIF-rotated source x scale, capped at 4K)
    target = size or (img.size[0] * scale, img.size[1] * scale)

    upscaled = upscale_with_ai(img, target, tile)
    if upscaled is None:
        print("MODE: lanczos")
        upscaled = img.resize(target, Image.LANCZOS)
    else:
        print("MODE: ai")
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
    if alpha is not None:
        alpha = alpha.resize(upscaled.size, Image.LANCZOS)
        if fmt in ("png", "webp"):
            print("NOTE: transparency kept")
            upscaled.putalpha(alpha)
        else:
            print("NOTE: transparency flattened onto white")
            white = Image.new("RGB", upscaled.size, (255, 255, 255))
            white.paste(upscaled, mask=alpha)
            upscaled = white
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
        description="Upscale image on CPU (Real-ESRGAN small model, Lanczos fallback)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="Input image path")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output image path")
    parser.add_argument("--scale", type=int, default=4, choices=[2, 3, 4, 8], help="Upscaling factor")
    parser.add_argument("--tile", type=int, default=256, help="AI tile size (env AI_TILE overrides)")
    # The backend sends --denoise-strength (same flag as the GPU script); --denoise is kept for old callers.
    parser.add_argument("--denoise-strength", "--denoise", dest="denoise", type=float, default=1.0,
                        help="Denoise strength: 1.0 keeps detail, 0.0 is the strongest denoise")
    parser.add_argument("--sharpening", type=float, default=0.0, help="Sharpening amount (0-100)")
    parser.add_argument("--output-format", type=str, default=None, help="Output format (jpg, png, webp)")
    parser.add_argument("--size", type=str, default=None, help="Exact output size WxH (overrides --scale)")
    parser.add_argument("--max-pixels", type=int, default=None,
                        help="Reject inputs with more pixels (default env CPU_AI_MAX_INPUT_PIXELS or 16000000)")
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input file not found: {args.input}")

    output_path = args.output or args.input.with_stem(f"{args.input.stem}_{args.scale}x_cpu")
    upscale_image_cpu(args.input, output_path, scale=args.scale, tile=args.tile,
                      denoise_strength=args.denoise, sharpening=args.sharpening,
                      output_format=args.output_format, size=parse_size(args.size) if args.size else None,
                      max_input_pixels=args.max_pixels)
    return 0


if __name__ == "__main__":
    sys.exit(main())
