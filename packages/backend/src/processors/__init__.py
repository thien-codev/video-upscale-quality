"""AI processor abstraction layer for upscaling and enhancement."""

from .base import (
    ProcessorCapabilities,
    ProcessorInfo,
    ImageUpscaleConfig,
    VideoUpscaleConfig,
    ImageUpscaleProvider,
    VideoUpscaleProvider,
)
from .local import LocalImageUpscaler, LocalVideoUpscaler

__all__ = [
    "ProcessorCapabilities",
    "ProcessorInfo",
    "ImageUpscaleConfig",
    "VideoUpscaleConfig",
    "ImageUpscaleProvider",
    "VideoUpscaleProvider",
    "LocalImageUpscaler",
    "LocalVideoUpscaler",
]
