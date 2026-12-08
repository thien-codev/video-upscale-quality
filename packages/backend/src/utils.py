"""Utility functions for the upscaling backend."""


def get_resolution_suffix(scale: int, file_type: str = "image") -> str:
    """Get filename suffix based on scale and file type.

    Args:
        scale: Upscaling factor (2, 3, 4, or 8)
        file_type: "image" or "video"

    Returns:
        Filename suffix: _hd, _2k, _4k, _8k, _1080p, etc.
    """
    if file_type == "image":
        suffix_map = {
            2: '_hd',      # HD: 1280x720
            4: '_2k',      # 2K: 2560x1440
            8: '_8k',      # 8K: 10240x5760
        }
    else:  # video
        suffix_map = {
            2: '_1080p',   # 1080p: 1920x1080
            3: '_2k',      # 2K: 2560x1440 (AI + Lanczos)
            4: '_4k',      # 4K: 3840x2160
        }

    return suffix_map.get(scale, '_upscaled')


def get_target_resolution(scale: int, file_type: str = "image") -> str:
    """Get target resolution dimensions based on scale and file type.

    Args:
        scale: Upscaling factor (2, 3, 4, or 8)
        file_type: "image" or "video"

    Returns:
        Resolution string: "1280x720", "2560x1440", etc.
    """
    if file_type == "image":
        resolution_map = {
            2: "1280x720",    # HD
            4: "2560x1440",   # 2K
            8: "10240x5760",  # 8K
        }
    else:  # video
        resolution_map = {
            2: "1920x1080",   # 1080p
            3: "2560x1440",   # 2K
            4: "3840x2160",   # 4K
        }

    return resolution_map.get(scale, "2560x1440")


def get_supported_scales(file_type: str = "image") -> list[int]:
    """Get supported upscaling scales for file type.

    Args:
        file_type: "image" or "video"

    Returns:
        List of supported scale factors
    """
    if file_type == "image":
        return [2, 4, 8]  # 8x = 4x + 2x double upscaling
    else:  # video
        return [2, 3, 4]
