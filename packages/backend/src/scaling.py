"""Output size rules (CEO decision): 2x / 3x / 4x is a true multiple of the source size.

    output = source * scale, kept in aspect ratio, capped to 4K UHD
    (3840x2160 for landscape and square, 2160x3840 for portrait).

If the multiple does not fit under the cap the result is shrunk to the cap, but it is never
smaller than the source: when the source already reaches the cap at that scale there is
nothing to upscale and the request is refused (source_too_large_for_scale).
"""

from __future__ import annotations

import math
from typing import NamedTuple, Optional

from .config import get_settings
from .errors import ApiError


class OutputSize(NamedTuple):
    width: int
    height: int
    effective_scale: float  # output width / source width (equals the requested scale unless capped)
    capped: bool


# Name of an output size, by the smallest box it fits in (orientation does not matter)
RESOLUTION_BOXES = (("hd", 1280, 720), ("1080p", 1920, 1080), ("2k", 2560, 1440), ("4k", 3840, 2160))
RESOLUTION_RANK = {"hd": 1, "1080p": 2, "2k": 3, "4k": 4, "8k": 5}


def resolution_label(width: int, height: int) -> str:
    long_side, short_side = max(width, height), min(width, height)
    for name, box_long, box_short in RESOLUTION_BOXES:
        if long_side <= box_long and short_side <= box_short:
            return name
    return "8k"


def _cap_box(width: int, height: int) -> tuple[int, int]:
    s = get_settings()
    long_side, short_side = s.max_output_long_side, s.max_output_short_side
    return (short_side, long_side) if height > width else (long_side, short_side)


def _round_up_even(value: float) -> int:
    n = math.ceil(value - 1e-9)
    return n + (n % 2)


def compute_output_size(width: int, height: int, scale: float, even: bool = False) -> OutputSize:
    """The real output size for a source of width x height. `even` rounds to even numbers
    (needed by yuv420p video). Raises 400 source_too_large_for_scale when no larger output fits."""
    if width < 1 or height < 1 or scale <= 0:
        raise ApiError(400, "invalid_dimensions", "The file has no usable width and height")
    cap_w, cap_h = _cap_box(width, height)
    raw_w, raw_h = width * scale, height * scale
    factor = min(1.0, cap_w / raw_w, cap_h / raw_h)
    capped = factor < 1.0
    if even:
        out_w, out_h = _round_up_even(raw_w * factor), _round_up_even(raw_h * factor)
        out_w, out_h = min(out_w, cap_w - cap_w % 2), min(out_h, cap_h - cap_h % 2)
    else:
        out_w, out_h = max(1, round(raw_w * factor)), max(1, round(raw_h * factor))
    if out_w <= width and out_h <= height:
        raise ApiError(
            400, "source_too_large_for_scale",
            f"This file is {width}x{height}; {scale:g}x would exceed the {cap_w}x{cap_h} limit, so there is "
            f"nothing to upscale. Choose a lower scale or a smaller file.",
            width=width, height=height, scale=scale, max_width=cap_w, max_height=cap_h)
    return OutputSize(out_w, out_h, round(out_w / width, 2), capped)


def output_size_or_none(width: Optional[int], height: Optional[int], scale: float, even: bool = False) -> Optional[OutputSize]:
    """Like compute_output_size, but None when the source size is unknown."""
    if not width or not height:
        return None
    return compute_output_size(int(width), int(height), scale, even=even)
