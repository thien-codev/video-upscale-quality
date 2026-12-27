"""Local AI processor implementations wrapping the scripts/ upscalers."""

import os
import sys
from pathlib import Path
from typing import Optional, Callable, Dict, Any
from PIL import Image
import logging

from .base import (
    ImageUpscaleProvider,
    VideoUpscaleProvider,
    ImageUpscaleConfig,
    VideoUpscaleConfig,
    ProcessorInfo,
    ProcessorCapabilities,
)
from ..config import get_settings
from .runner import run_command
from ..mediacheck import oriented_size

logger = logging.getLogger(__name__)

# Increase PIL's max image pixel limit for large upscaled images
Image.MAX_IMAGE_PIXELS = 500000000  # 500 megapixels

# CPU Mode Configuration
USE_CPU_MODE = os.getenv("UPSCALE_MODE", "gpu").lower() == "cpu"
if USE_CPU_MODE:
    logger.info("CPU mode enabled (Pillow/FFmpeg Lanczos)")
else:
    logger.info("GPU mode enabled (Real-ESRGAN MLX)")

IMAGE_TIMEOUT_SECONDS = 1800
VIDEO_TIMEOUT_SECONDS = 4 * 3600

# progress_callback(percent, eta_seconds_or_None)
ProgressCallback = Callable[..., None]
CancelCheck = Callable[[], bool]


def _failure(error: str, **extra) -> Dict[str, Any]:
    return {'success': False, 'error': error, 'cancelled': False, **extra}


class LocalImageUpscaler(ImageUpscaleProvider):
    """
    Local image upscaler.
    Uses Real-ESRGAN MLX (GPU) or Pillow Lanczos (CPU) based on UPSCALE_MODE.
    Wraps scripts/image/upscale_image.py or upscale_image_cpu.py
    """

    def __init__(self, scripts_dir: Path = Path("scripts")):
        self.scripts_dir = Path(scripts_dir)
        self.use_cpu = USE_CPU_MODE
        name = "upscale_image_cpu.py" if self.use_cpu else "upscale_image.py"
        self.script_path = self.scripts_dir / "image" / name
        if not self.script_path.exists():
            logger.warning(f"Image upscaler script not found: {self.script_path}")

    def upscale(
        self,
        input_path: Path,
        output_path: Path,
        config: ImageUpscaleConfig,
        progress_callback: Optional[ProgressCallback] = None,
        should_cancel: Optional[CancelCheck] = None,
    ) -> Dict[str, Any]:
        input_path = Path(input_path)
        output_path = Path(output_path)
        if not input_path.exists():
            return _failure(f'Input file not found: {input_path}', output_path=None)

        try:
            with Image.open(input_path) as img:
                input_resolution = oriented_size(img)
        except Exception as e:
            return _failure(f'Could not read the image: {e}', output_path=None)

        if self.use_cpu:
            limit = get_settings().cpu_ai_max_input_pixels
            if input_resolution[0] * input_resolution[1] > limit:
                return _failure(f'image_too_large: more than {limit // 1_000_000} megapixels', output_path=None)

        if progress_callback:
            progress_callback(0, None)

        cmd = [
            sys.executable, str(self.script_path), str(input_path),
            "-o", str(output_path),
            "--scale", str(config.scale_factor),
            "--tile", str(config.tile_size),
            "--denoise-strength", str(config.denoise_strength),
            "--sharpening", str(config.sharpening),
        ]
        if config.target_size:
            cmd.extend(["--size", f"{config.target_size[0]}x{config.target_size[1]}"])
        if self.use_cpu:
            cmd.extend(["--max-pixels", str(get_settings().cpu_ai_max_input_pixels)])
        output_fmt = config.output_format or output_path.suffix.lstrip('.')
        if output_fmt:
            cmd.extend(["--output-format", output_fmt])

        logger.info(f"Starting image upscaling: {' '.join(cmd)}")
        run = run_command(cmd, on_progress=progress_callback, should_cancel=should_cancel,
                          timeout=IMAGE_TIMEOUT_SECONDS)
        if run.cancelled:
            return {**_failure('Cancelled', output_path=None), 'cancelled': True}
        if run.timed_out:
            return _failure(f'Processing timeout (exceeded {IMAGE_TIMEOUT_SECONDS // 60} minutes)', output_path=None)
        if run.returncode != 0:
            return _failure(run.stderr or run.stdout or "Unknown error", output_path=None)
        if not output_path.exists():
            return _failure('Output file was not created', output_path=None)

        try:
            with Image.open(output_path) as out:
                output_resolution = out.size
        except Exception as e:
            return _failure(f'Failed to open output image: {e}', output_path=None)

        if progress_callback:
            progress_callback(100, 0)
        mode = None
        notes: list = []
        if self.use_cpu:
            for line in run.stdout.splitlines():
                if line.startswith("WARNING:"):
                    logger.warning(f"Image upscaler: {line}")
                elif line.startswith("NOTE:"):
                    notes.append(line.split(":", 1)[1].strip())
                elif line.startswith("MODE:"):
                    mode = line.split(":", 1)[1].strip()  # "ai" or "lanczos"
        logger.info(f"Image upscaling completed: {input_resolution} -> {output_resolution} "
                    f"in {run.duration_seconds:.1f}s mode={mode or 'n/a'} notes={notes}")
        return {
            'success': True,
            'output_path': str(output_path),
            'input_resolution': input_resolution,
            'output_resolution': output_resolution,
            'processing_time_seconds': run.duration_seconds,
            'mode': mode,
            'notes': notes,
            'error': None,
            'cancelled': False,
        }

    def get_capabilities(self) -> ProcessorInfo:
        return ProcessorInfo(
            name="Local Real-ESRGAN MLX (Image)" if not self.use_cpu else "Local Real-ESRGAN small / Lanczos CPU (Image)",
            supported_operations=[ProcessorCapabilities.UPSCALE, ProcessorCapabilities.DENOISE],
            supported_scales=[2, 4, 8],
            supported_formats={
                'input': ['jpg', 'jpeg', 'png', 'webp', 'bmp'],
                'output': ['png', 'jpg', 'webp'],
            },
            hardware_available=['cpu'] if self.use_cpu else ['mps'],
            is_available=self.script_path.exists(),
        )


class LocalVideoUpscaler(VideoUpscaleProvider):
    """
    Local video upscaler.
    Uses Real-ESRGAN MLX (GPU) or FFmpeg Lanczos (CPU) based on UPSCALE_MODE.
    Wraps scripts/video/upscale_video.py or upscale_video_cpu.py
    """

    def __init__(self, scripts_dir: Path = Path("scripts")):
        self.scripts_dir = Path(scripts_dir)
        self.use_cpu = USE_CPU_MODE
        name = "upscale_video_cpu.py" if self.use_cpu else "upscale_video.py"
        self.script_path = self.scripts_dir / "video" / name
        if not self.script_path.exists():
            logger.warning(f"Video upscaler script not found: {self.script_path}")

    def upscale(
        self,
        input_path: Path,
        output_1080p: Optional[Path],
        output_4k: Optional[Path] = None,
        config: VideoUpscaleConfig = None,
        progress_callback: Optional[ProgressCallback] = None,
        output_2k: Optional[Path] = None,
        should_cancel: Optional[CancelCheck] = None,
    ) -> Dict[str, Any]:
        config = config or VideoUpscaleConfig(scale_factor=4)
        scale = int(config.scale_factor)
        input_path = Path(input_path)
        targets = {2: output_1080p, 3: output_2k, 4: output_4k}
        target = Path(targets[scale]) if targets.get(scale) else None
        if target is None and config.target_size:  # exact size requested: any output slot will do
            target = next((Path(p) for p in targets.values() if p), None)
        size_arg = f"{config.target_size[0]}x{config.target_size[1]}" if config.target_size else None
        empty = {'output_1080p': None, 'output_2k': None, 'output_4k': None}

        if not input_path.exists():
            return _failure(f'Input file not found: {input_path}', **empty)
        if target is None:
            return _failure(f'No output path for scale {scale}', **empty)
        if target.exists():
            target.unlink()  # avoid detecting a stale result

        if progress_callback:
            progress_callback(0, None)

        cmd = [sys.executable, str(self.script_path), str(input_path)]
        if self.use_cpu:
            cmd.extend(["--scale", str(scale), "-o", str(target)])
            if size_arg:
                cmd.extend(["--size", size_arg])
        elif size_arg:
            cmd.extend(["-o", str(target), "--target-size", size_arg])
        elif scale == 2:
            cmd.extend(["-o", str(target), "--no-4k"])
        elif scale == 4:
            cmd.extend(["--output-4k", str(target)])
        else:
            return _failure('2K video on GPU uses scripts/video/upscale_video_2k.py', **empty)

        logger.info(f"Starting video upscaling: {' '.join(cmd)}")
        run = run_command(cmd, on_progress=progress_callback, should_cancel=should_cancel,
                          timeout=VIDEO_TIMEOUT_SECONDS)
        if run.cancelled:
            return {**_failure('Cancelled', **empty), 'cancelled': True}
        if run.timed_out:
            return _failure('Processing timeout (exceeded 4 hours)', **empty)
        if run.returncode != 0:
            return _failure(run.stderr or run.stdout or "Unknown error", **empty)
        if not target.exists():
            label = {2: '1080p', 3: '2K', 4: '4K'}[scale]
            return _failure(f'{label} output file was not created', **empty)

        if progress_callback:
            progress_callback(100, 0)
        logger.info(f"Video upscaling completed in {run.duration_seconds:.1f}s ({len(run.progress_updates)} progress updates)")
        key = {2: 'output_1080p', 3: 'output_2k', 4: 'output_4k'}[scale]
        return {
            'success': True,
            **empty,
            key: str(target),
            'processing_time_seconds': run.duration_seconds,
            'progress_updates': run.progress_updates,
            'error': None,
            'cancelled': False,
        }

    def get_capabilities(self) -> ProcessorInfo:
        return ProcessorInfo(
            name="Local Real-ESRGAN MLX (Video)" if not self.use_cpu else "Local FFmpeg Lanczos CPU (Video)",
            supported_operations=[ProcessorCapabilities.UPSCALE, ProcessorCapabilities.DENOISE],
            supported_scales=[2, 3, 4],
            supported_formats={
                'input': ['mp4', 'mov', 'mkv', 'webm'],
                'output': ['mp4', 'mov', 'webm'],
            },
            hardware_available=['cpu'] if self.use_cpu else ['mps'],
            is_available=self.script_path.exists(),
        )
