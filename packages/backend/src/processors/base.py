"""Base processor abstraction layer."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Callable, Dict, Any
from pathlib import Path
from enum import Enum


class ProcessorCapabilities(Enum):
    """Supported processor capabilities."""
    UPSCALE = "upscale"
    DENOISE = "denoise"
    FACE_ENHANCE = "face_enhance"
    RESTORATION = "restoration"


@dataclass
class ImageUpscaleConfig:
    """Configuration for image upscaling."""
    scale_factor: int  # 2, 4, or 8
    denoise_strength: float = 0.5  # 0.0-1.0
    tile_size: int = 256
    sharpening: float = 0.0  # 0.0-100.0
    output_format: str = None  # jpg, png, webp, etc
    target_size: Optional[tuple] = None  # exact (width, height) of the result; None = scale_factor x source


@dataclass
class VideoUpscaleConfig:
    """Configuration for video upscaling."""
    scale_factor: int  # 2, 4, or 8
    denoise_strength: float = 0.5  # 0.0-1.0
    tile_size: int = 256
    sharpening: float = 0.0  # 0.0-100.0
    preserve_audio: bool = True
    output_format: str = "mp4"
    target_size: Optional[tuple] = None  # exact (width, height) of the result; None = fixed target of the scale


@dataclass
class ProcessorInfo:
    """Information about a processor's capabilities."""
    name: str
    supported_operations: list[ProcessorCapabilities]
    supported_scales: list[int]
    supported_formats: Dict[str, list[str]]  # 'input': [...], 'output': [...]
    hardware_available: list[str]  # 'cuda', 'mps', 'cpu'
    is_available: bool


class ImageUpscaleProvider(ABC):
    """Abstract base class for image upscaling providers."""

    @abstractmethod
    def upscale(
        self,
        input_path: Path,
        output_path: Path,
        config: ImageUpscaleConfig,
        progress_callback: Optional[Callable[[int], None]] = None,
    ) -> Dict[str, Any]:
        """
        Upscale an image.

        Args:
            input_path: Path to input image
            output_path: Path to save output image
            config: Upscaling configuration
            progress_callback: Optional callback for progress (0-100)

        Returns:
            {
                'success': bool,
                'output_path': str,
                'input_resolution': (w, h),
                'output_resolution': (w, h),
                'processing_time_seconds': float,
                'error': Optional[str]
            }
        """
        pass

    @abstractmethod
    def get_capabilities(self) -> ProcessorInfo:
        """Get processor capabilities and hardware info."""
        pass


class VideoUpscaleProvider(ABC):
    """Abstract base class for video upscaling providers."""

    @abstractmethod
    def upscale(
        self,
        input_path: Path,
        output_1080p: Path,
        output_4k: Optional[Path] = None,
        config: VideoUpscaleConfig = None,
        progress_callback: Optional[Callable[[int], None]] = None,
    ) -> Dict[str, Any]:
        """
        Upscale a video.

        Args:
            input_path: Path to input video
            output_1080p: Path to save 1080p output
            output_4k: Path to save 4K output (optional)
            config: Upscaling configuration
            progress_callback: Optional callback for progress (0-100)

        Returns:
            {
                'success': bool,
                'output_1080p': str,
                'output_4k': Optional[str],
                'input_resolution': (w, h),
                'output_resolution': (w, h),
                'duration_seconds': float,
                'processing_time_seconds': float,
                'error': Optional[str]
            }
        """
        pass

    @abstractmethod
    def get_capabilities(self) -> ProcessorInfo:
        """Get processor capabilities and hardware info."""
        pass
