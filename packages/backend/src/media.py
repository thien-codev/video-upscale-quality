"""Media types and thumbnail/preview generation for job results (issue #21)."""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

MEDIA_TYPES = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "bmp": "image/bmp",
    "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm", "mkv": "video/x-matroska",
}
THUMB_SIZE = 480
PREVIEW_IMAGE_SIZE = 1280
PREVIEW_CLIP_SECONDS = 5


def media_type_for(filename: str) -> str:
    return MEDIA_TYPES.get(Path(filename).suffix.lower().lstrip("."), "application/octet-stream")


def is_video(filename: str) -> bool:
    return media_type_for(filename).startswith("video/")


def _run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip()[-300:]}")


def make_thumbnail(source: Path, dest: Path) -> None:
    """A JPEG at most 480 px on its longest side: the image itself, or a frame of the video."""
    if is_video(source.name):
        for seek in ("1", "0"):  # a clip shorter than a second has no frame at 1s
            try:
                _run_ffmpeg(["-ss", seek, "-i", str(source), "-frames:v", "1",
                             "-vf", f"scale='min({THUMB_SIZE},iw)':-2", "-q:v", "4", str(dest)])
                if dest.exists() and dest.stat().st_size > 0:
                    return
            except RuntimeError:
                if seek == "0":
                    raise
        return
    _image_to_jpeg(source, dest, THUMB_SIZE)


def make_preview(source: Path, dest: Path) -> str:
    """A short, small preview. Video: first 5 seconds, 480p H.264 without audio (mp4).
    Image: a 1280 px JPEG. Returns the media type of what was written."""
    if is_video(source.name):
        _run_ffmpeg(["-i", str(source), "-t", str(PREVIEW_CLIP_SECONDS), "-vf", "scale=-2:480",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p", "-an",
                     "-movflags", "+faststart", str(dest)])
        return "video/mp4"
    _image_to_jpeg(source, dest, PREVIEW_IMAGE_SIZE)
    return "image/jpeg"


def _image_to_jpeg(source: Path, dest: Path, longest_side: int) -> None:
    from PIL import Image, ImageOps

    with Image.open(source) as im:
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
        im.thumbnail((longest_side, longest_side))
        im.save(dest, format="JPEG", quality=82)


def scratch_file(suffix: str) -> Path:
    fd, name = tempfile.mkstemp(suffix=suffix, prefix="upscale-preview-")
    import os
    os.close(fd)
    return Path(name)
