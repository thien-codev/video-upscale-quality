"""Look inside an upload before it is accepted (and before any credit is charged).

Images: Pillow opens and verifies the data, and the decoded size is capped.
Videos: ffprobe must find a real video stream; images renamed to .mp4 are refused.
Empty and junk files get a clear 400 instead of a generic failure after the worker ran.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import NamedTuple, Optional

from .config import get_settings
from .errors import ApiError

logger = logging.getLogger(__name__)

IMAGE_FORMATS = {"PNG", "JPEG", "MPO", "WEBP", "BMP"}
# ffprobe format names that mean "a still picture", not a video container
STILL_IMAGE_FORMATS = {"image2", "png_pipe", "jpeg_pipe", "bmp_pipe", "webp_pipe", "gif", "tiff_pipe", "apng",
                       "image2pipe", "jpeg_ls_pipe", "pgm_pipe", "ppm_pipe", "svg_pipe"}
PROBE_TIMEOUT_SECONDS = 30


class MediaInfo(NamedTuple):
    width: int
    height: int
    duration: Optional[float] = None


def oriented_size(im) -> tuple[int, int]:
    """Size as displayed: EXIF orientations 5-8 (phone photos held upright) swap width and height.
    The upscale script rotates the pixels the same way, so output sizes must use this."""
    try:
        orientation = im.getexif().get(0x0112)
    except Exception:
        orientation = None
    w, h = im.size
    return (h, w) if orientation in (5, 6, 7, 8) else (w, h)


def inspect_image(path: Path) -> MediaInfo:
    from PIL import Image

    settings = get_settings()
    try:
        with Image.open(path) as im:
            fmt, (width, height) = im.format, oriented_size(im)
            if fmt not in IMAGE_FORMATS:
                raise ApiError(400, "invalid_image", "This is not a supported image (use JPG, PNG, WebP or BMP).")
            if width * height > settings.max_image_pixels:
                raise ApiError(400, "image_too_large",
                               f"This image has more than {settings.max_image_pixels // 1_000_000} megapixels.",
                               max_pixels=settings.max_image_pixels)
            if settings.upscale_mode == "cpu" and width * height > settings.cpu_ai_max_input_pixels:
                raise ApiError(400, "image_too_large",
                               f"This image has more than {settings.cpu_ai_max_input_pixels // 1_000_000} megapixels. "
                               "Please use a smaller image.",
                               max_pixels=settings.cpu_ai_max_input_pixels)
        with Image.open(path) as im2:
            im2.verify()  # needs a fresh handle: reading EXIF above already touched the file
    except ApiError:
        raise
    except Image.DecompressionBombError:
        raise ApiError(400, "image_too_large", "This image is too large to process.")
    except Exception:
        raise ApiError(400, "invalid_image", "This file is not a valid image. It may be damaged or renamed.")
    if width < 1 or height < 1:
        raise ApiError(400, "invalid_image", "This image has no pixels.")
    return MediaInfo(width, height)


def inspect_video(path: Path) -> MediaInfo:
    settings = get_settings()
    cmd = ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
           "-show_entries", "stream=codec_type,width,height,nb_frames:stream_side_data=rotation:stream_tags=rotate"
                            ":format=format_name,duration",
           "-of", "json", str(path)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=PROBE_TIMEOUT_SECONDS)
    except FileNotFoundError:
        logger.error("ffprobe is not installed; cannot check uploaded videos")
        raise ApiError(503, "media_probe_unavailable", "Video checking is temporarily unavailable. Try again later.")
    except subprocess.TimeoutExpired:
        raise ApiError(400, "invalid_video", "This file could not be read as a video (it took too long to inspect).")
    invalid = ApiError(400, "invalid_video", "This file is not a valid video. It may be damaged or renamed.")
    if proc.returncode != 0:
        raise invalid
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError:
        raise invalid
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    if not streams or streams[0].get("codec_type") != "video":
        raise ApiError(400, "no_video_stream", "This file has no video track.")
    if any(name in STILL_IMAGE_FORMATS for name in str(fmt.get("format_name", "")).split(",")):
        raise invalid
    st = streams[0]
    try:
        width, height = int(st["width"]), int(st["height"])
    except (KeyError, TypeError, ValueError):
        raise invalid
    if width < 2 or height < 2:
        raise invalid
    rotation = None
    for side in st.get("side_data_list") or []:
        if "rotation" in side:
            rotation = side["rotation"]
    rotation = rotation if rotation is not None else (st.get("tags") or {}).get("rotate")
    try:
        if rotation is not None and int(float(rotation)) % 180 != 0:
            width, height = height, width  # players (and ffmpeg) show it turned
    except (TypeError, ValueError):
        pass
    try:
        duration = float(fmt.get("duration")) if fmt.get("duration") not in (None, "N/A") else None
    except (TypeError, ValueError):
        duration = None
    if duration is not None and duration > settings.max_video_duration_seconds:
        raise ApiError(400, "video_too_long",
                       f"Videos can be at most {settings.max_video_duration_seconds // 60} minutes long.",
                       max_seconds=settings.max_video_duration_seconds)
    return MediaInfo(width, height, duration)


def inspect_media(path: Path, file_type: str) -> MediaInfo:
    """Raise a 400 ApiError for empty or junk content, else the file's real size."""
    if Path(path).stat().st_size == 0:
        raise ApiError(400, "empty_file", "This file is empty (0 bytes).")
    return inspect_video(path) if file_type == "video" else inspect_image(path)
