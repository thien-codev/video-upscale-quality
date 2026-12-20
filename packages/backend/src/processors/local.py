"""Local AI processor implementations wrapping existing scripts."""

import subprocess
import sys
import time
import os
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

logger = logging.getLogger(__name__)

# Increase PIL's max image pixel limit for large upscaled images
Image.MAX_IMAGE_PIXELS = 500000000  # 500 megapixels

# CPU Mode Configuration
USE_CPU_MODE = os.getenv("UPSCALE_MODE", "gpu").lower() == "cpu"
if USE_CPU_MODE:
    logger.info("🖥️  CPU MODE ENABLED - Using cost-effective upscaling")
else:
    logger.info("🎮 GPU MODE ENABLED - Using accelerated upscaling")


class LocalImageUpscaler(ImageUpscaleProvider):
    """
    Local image upscaler.
    Uses Real-ESRGAN MLX (GPU) or PyTorch CPU based on UPSCALE_MODE env var.
    Wraps scripts/image/upscale_image.py or upscale_image_cpu.py
    """

    def __init__(self, scripts_dir: Path = Path("scripts")):
        """
        Initialize image upscaler.

        Args:
            scripts_dir: Path to scripts directory containing upscale_image.py
        """
        self.scripts_dir = Path(scripts_dir)
        self.use_cpu = USE_CPU_MODE

        if self.use_cpu:
            self.script_path = self.scripts_dir / "image" / "upscale_image_cpu.py"
            logger.info("🖥️  Using CPU mode for image upscaling")
        else:
            self.script_path = self.scripts_dir / "image" / "upscale_image.py"
            logger.info("🎮 Using GPU mode for image upscaling")

        if not self.script_path.exists():
            logger.warning(f"Image upscaler script not found: {self.script_path}")

    def upscale(
        self,
        input_path: Path,
        output_path: Path,
        config: ImageUpscaleConfig,
        progress_callback: Optional[Callable[[int], None]] = None,
    ) -> Dict[str, Any]:
        """
        Upscale an image using Real-ESRGAN MLX.

        Returns progress updates and final result.
        """
        input_path = Path(input_path)
        output_path = Path(output_path)

        # Validate input file
        if not input_path.exists():
            return {
                'success': False,
                'error': f'Input file not found: {input_path}',
                'output_path': None,
            }

        try:
            # Get input image info
            input_img = Image.open(input_path)
            input_resolution = input_img.size  # (width, height)

            # Publish initial progress
            if progress_callback:
                progress_callback(0)

            # Prepare command
            # Get output format from config if available
            output_fmt = getattr(config, 'output_format', output_path.suffix.lstrip('.'))

            cmd = [
                sys.executable,
                str(self.script_path),
                str(input_path),
                "-o", str(output_path),
                "--scale", str(config.scale_factor),
                "--tile", str(config.tile_size),
                "--denoise-strength", str(config.denoise_strength),
                "--sharpening", str(config.sharpening),
            ]

            # Add output format if available
            if output_fmt:
                cmd.extend(["--output-format", output_fmt])

            logger.info(f"Starting image upscaling: {' '.join(cmd)}")
            start_time = time.time()

            # Execute upscaler with real progress tracking
            try:
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )

                stdout_lines = []
                stderr_lines = []

                # Read stdout in real-time and parse progress
                while True:
                    line = process.stdout.readline()
                    if not line:
                        break

                    stdout_lines.append(line)
                    logger.info(f"Upscaler: {line.rstrip()}")

                    # Parse PROGRESS: X from output
                    if "PROGRESS:" in line:
                        try:
                            progress_val = int(line.split("PROGRESS:")[-1].strip())
                            if progress_callback:
                                progress_callback(progress_val)
                                logger.info(f"Progress: {progress_val}%")
                        except (ValueError, IndexError):
                            pass

                # Get any remaining stderr
                stderr_output = process.stderr.read()
                if stderr_output:
                    stderr_lines.extend(stderr_output.split('\n'))

                result_returncode = process.wait()
                stdout = '\n'.join(stdout_lines)
                stderr = '\n'.join(stderr_lines)

                logger.info(f"Subprocess completed with return code: {result_returncode}")

                if result_returncode != 0:
                    error_msg = stderr or stdout or "Unknown error"
                    logger.error(f"Upscaling failed with return code {result_returncode}: {error_msg}")
                    return {
                        'success': False,
                        'error': error_msg,
                        'output_path': None,
                    }
            except subprocess.TimeoutExpired:
                logger.error(f"Upscaling timeout after 600 seconds")
                return {
                    'success': False,
                    'error': 'Processing timeout (exceeded 10 minutes)',
                    'output_path': None,
                }
            except Exception as e:
                logger.error(f"Subprocess execution error: {e}")
                return {
                    'success': False,
                    'error': str(e),
                    'output_path': None,
                }

            # Get output image info
            logger.info(f"Checking if output file exists: {output_path}")
            if not output_path.exists():
                logger.error(f"Output file was not created at: {output_path}")
                # List files in directory to debug
                try:
                    files = list(output_path.parent.glob('*'))
                    logger.error(f"Files in output directory: {files}")
                except Exception as e:
                    logger.error(f"Could not list directory: {e}")

                return {
                    'success': False,
                    'error': 'Output file was not created',
                    'output_path': None,
                }

            logger.info(f"Output file found: {output_path} ({output_path.stat().st_size / 1024 / 1024:.2f} MB)")

            try:
                output_img = Image.open(output_path)
                output_resolution = output_img.size
                logger.info(f"Output image opened successfully: {output_resolution}")
            except Exception as e:
                logger.error(f"Failed to open output image: {e}")
                return {
                    'success': False,
                    'error': f'Failed to open output image: {e}',
                    'output_path': None,
                }

            processing_time = time.time() - start_time

            # Publish final progress
            if progress_callback:
                progress_callback(100)

            logger.info(
                f"Image upscaling completed: "
                f"{input_resolution} → {output_resolution} "
                f"in {processing_time:.1f}s"
            )

            # Update final progress
            if progress_callback:
                progress_callback(100)

            return {
                'success': True,
                'output_path': str(output_path),
                'input_resolution': input_resolution,
                'output_resolution': output_resolution,
                'processing_time_seconds': processing_time,
                'error': None,
            }

        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'error': 'Processing timeout (exceeded 10 minutes)',
                'output_path': None,
            }
        except Exception as e:
            logger.exception("Image upscaling error")
            return {
                'success': False,
                'error': str(e),
                'output_path': None,
            }

    def get_capabilities(self) -> ProcessorInfo:
        """Get image upscaler capabilities."""
        return ProcessorInfo(
            name="Local Real-ESRGAN MLX (Image)",
            supported_operations=[
                ProcessorCapabilities.UPSCALE,
                ProcessorCapabilities.DENOISE,
            ],
            supported_scales=[2, 3, 4],
            supported_formats={
                'input': ['jpg', 'jpeg', 'png', 'webp', 'bmp'],
                'output': ['png', 'jpg', 'webp'],
            },
            hardware_available=['cpu', 'mps', 'cuda'],
            is_available=self.script_path.exists(),
        )


class LocalVideoUpscaler(VideoUpscaleProvider):
    """
    Local video upscaler.
    Uses Real-ESRGAN MLX (GPU) or FFmpeg CPU based on UPSCALE_MODE env var.
    Wraps scripts/video/upscale_video.py or upscale_video_cpu.py
    """

    def __init__(self, scripts_dir: Path = Path("scripts")):
        """
        Initialize video upscaler.

        Args:
            scripts_dir: Path to scripts directory containing upscale_video.py
        """
        self.scripts_dir = Path(scripts_dir)
        self.use_cpu = USE_CPU_MODE

        if self.use_cpu:
            self.script_path = self.scripts_dir / "video" / "upscale_video_cpu.py"
            logger.info("🖥️  Using CPU mode for video upscaling")
        else:
            self.script_path = self.scripts_dir / "video" / "upscale_video.py"
            logger.info("🎮 Using GPU mode for video upscaling")

        if not self.script_path.exists():
            logger.warning(f"Video upscaler script not found: {self.script_path}")

    def upscale(
        self,
        input_path: Path,
        output_1080p: Path,
        output_4k: Optional[Path] = None,
        config: VideoUpscaleConfig = None,
        progress_callback: Optional[Callable[[int], None]] = None,
        output_2k: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """
        Upscale a video using Real-ESRGAN MLX (GPU) or FFmpeg Lanczos (CPU).

        Returns progress updates and final result.
        """
        if config is None:
            config = VideoUpscaleConfig(scale_factor=4)

        input_path = Path(input_path)
        output_1080p = Path(output_1080p) if output_1080p else None
        output_4k = Path(output_4k) if output_4k else None

        # Validate input file
        if not input_path.exists():
            return {
                'success': False,
                'error': f'Input file not found: {input_path}',
                'output_1080p': None,
                'output_4k': None,
            }

        try:
            # Clean up any old output files to avoid false detection
            if output_1080p and output_1080p.exists():
                output_1080p.unlink()
            if output_4k and output_4k.exists():
                output_4k.unlink()

            # Publish initial progress
            if progress_callback:
                progress_callback(0)

            # Prepare command
            cmd = [
                sys.executable,
                str(self.script_path),
                str(input_path),
            ]

            # Add output based on scale
            if self.use_cpu:
                # CPU script: one output file at the target resolution for the scale
                target = {2: output_1080p, 3: output_2k, 4: output_4k}.get(config.scale_factor)
                cmd.extend(["--scale", str(config.scale_factor), "-o", str(target)])
            elif config.scale_factor == 2:
                # HD: 1080p output only
                cmd.extend(["-o", str(output_1080p), "--no-4k"])
            elif config.scale_factor == 4:
                # 4K output only
                cmd.extend(["--output-4k", str(output_4k)])
            else:
                # scale=3 (2K): handled differently, shouldn't reach here
                cmd.append("--no-4k")

            # Add denoise strength
            if config.denoise_strength > 0:
                # Note: The script doesn't expose denoise_strength as a CLI arg yet
                # This is for future enhancement
                pass

            logger.info(f"Starting video upscaling command: {' '.join(cmd)}")
            start_time = time.time()

            # Execute upscaler with progress monitoring
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            # Simulate progress while waiting for completion
            progress_stages = [10, 25, 50, 75, 90]
            stage_index = 0
            while process.poll() is None:
                # Update progress at different stages
                if stage_index < len(progress_stages) and progress_callback:
                    progress_callback(progress_stages[stage_index])
                    stage_index += 1
                time.sleep(0.5)  # Check every 500ms

            stdout, stderr = process.communicate(timeout=5)

            if process.returncode != 0:
                error_msg = stderr or stdout or "Unknown error"
                logger.error(f"Video upscaling failed: {error_msg}")
                return {
                    'success': False,
                    'error': error_msg,
                    'output_1080p': None,
                    'output_4k': None,
                }

            # Verify output files
            if config.scale_factor == 3:
                output_2k = Path(output_2k) if output_2k else None
                if not output_2k or not output_2k.exists():
                    return {
                        'success': False,
                        'error': '2K output file was not created',
                        'output_1080p': None,
                        'output_4k': None,
                    }
            elif config.scale_factor == 2:
                if not output_1080p or not output_1080p.exists():
                    return {
                        'success': False,
                        'error': '1080p output file was not created',
                        'output_1080p': None,
                        'output_4k': None,
                    }
            elif config.scale_factor == 4:
                if not output_4k or not output_4k.exists():
                    return {
                        'success': False,
                        'error': '4K output file was not created',
                        'output_1080p': None,
                        'output_4k': None,
                    }

            processing_time = time.time() - start_time

            # Publish final progress
            if progress_callback:
                progress_callback(100)

            logger.info(f"Video upscaling completed in {processing_time:.1f}s")

            return {
                'success': True,
                'output_1080p': str(output_1080p) if output_1080p and output_1080p.exists() else None,
                'output_2k': str(output_2k) if output_2k and Path(output_2k).exists() else None,
                'output_4k': str(output_4k) if output_4k and output_4k.exists() else None,
                'input_resolution': None,  # Would need to probe video
                'output_resolution': (1920, 1080),
                'duration_seconds': None,  # Would need to probe video
                'processing_time_seconds': processing_time,
                'error': None,
            }

        except subprocess.TimeoutExpired:
            process.kill()
            return {
                'success': False,
                'error': 'Processing timeout (exceeded 4 hours)',
                'output_1080p': None,
                'output_4k': None,
            }
        except Exception as e:
            logger.exception("Video upscaling error")
            return {
                'success': False,
                'error': str(e),
                'output_1080p': None,
                'output_4k': None,
            }

    def get_capabilities(self) -> ProcessorInfo:
        """Get video upscaler capabilities."""
        return ProcessorInfo(
            name="Local Real-ESRGAN MLX (Video)",
            supported_operations=[
                ProcessorCapabilities.UPSCALE,
                ProcessorCapabilities.DENOISE,
            ],
            supported_scales=[2, 3, 4],
            supported_formats={
                'input': ['mp4', 'mov', 'mkv', 'webm'],
                'output': ['mp4', 'mov', 'webm'],
            },
            hardware_available=['cpu', 'mps', 'cuda'],
            is_available=self.script_path.exists(),
        )
