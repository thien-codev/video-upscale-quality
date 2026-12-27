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


# ---- file names (R6) ----

import re
import unicodedata
from pathlib import PurePosixPath
from urllib.parse import quote

MAX_STORED_FILENAME = 255  # processing_jobs.input_filename is String(255)
MAX_OUTPUT_FILENAME = 200  # storage.safe_filename keeps at most 200 characters of a key segment
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")  # control and bidi override characters


def clean_filename(name: str) -> str:
    """A client-supplied file name made safe to store and show: no folders, no control or
    direction-override characters, Unicode normalised (NFC). Never empty."""
    name = unicodedata.normalize("NFC", name or "")
    name = _CONTROL.sub("", name.replace("\\", "/"))
    name = PurePosixPath(name).name.strip().strip(".") if name.strip("./") else ""
    return name or "file"


def truncate_filename(name: str, limit: int = MAX_STORED_FILENAME) -> str:
    """Cut the stem so the whole name fits `limit` characters; the extension is kept."""
    if len(name) <= limit:
        return name
    ext = PurePosixPath(name).suffix
    if len(ext) > 16:  # not a real extension
        ext = ""
    return name[: max(1, limit - len(ext))] + ext


def stored_input_filename(name: str) -> str:
    return truncate_filename(clean_filename(name), MAX_STORED_FILENAME)


def output_filename(input_filename: str, ext: str) -> str:
    """'a.b.mp4' + 'mp4' -> 'a.b_upscaled.mp4'. The stem is shortened (never the extension) to fit the key limit."""
    stem = PurePosixPath(clean_filename(input_filename)).stem or "file"
    suffix = f"_upscaled.{ext.lstrip('.')}"
    return stem[: max(1, MAX_OUTPUT_FILENAME - len(suffix))] + suffix


def content_disposition(filename: str, disposition: str = "attachment") -> str:
    """Content-Disposition with an ASCII fallback and the real name as RFC 5987 filename*."""
    filename = clean_filename(filename)
    fallback = re.sub(r'[^A-Za-z0-9._ -]', "_", filename)
    fallback = fallback.strip() or "download"
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"
