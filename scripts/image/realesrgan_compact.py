"""Small Real-ESRGAN model (realesr-general-x4v3) for CPU inference, plus a memory-light tiler.

The network below is the SRVGGNetCompact architecture from Real-ESRGAN, reduced to what
inference needs (no basicsr dependency). Original code:

    Copyright (c) 2021, Xintao Wang. All rights reserved.
    BSD 3-Clause License, https://github.com/xinntao/Real-ESRGAN

    Redistribution and use in source and binary forms, with or without modification, are
    permitted provided that the following conditions are met:
    1. Redistributions of source code must retain the above copyright notice, this list of
       conditions and the following disclaimer.
    2. Redistributions in binary form must reproduce the above copyright notice, this list of
       conditions and the following disclaimer in the documentation and/or other materials
       provided with the distribution.
    3. Neither the name of the copyright holder nor the names of its contributors may be used
       to endorse or promote products derived from this software without specific prior
       written permission.
    THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS
    OR IMPLIED WARRANTIES ARE DISCLAIMED. See the upstream LICENSE for the full text.

Weights: https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth

Importing this module needs PyTorch; callers import it lazily and fall back when that fails.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

WEIGHTS_NAME = "realesr-general-x4v3.pth"
MODEL_SCALE = 4


class SRVGGNetCompact(nn.Module):
    """A compact VGG-style network that upsamples with PixelShuffle (Real-ESRGAN)."""

    def __init__(self, num_in_ch=3, num_out_ch=3, num_feat=64, num_conv=32, upscale=4):
        super().__init__()
        self.upscale = upscale
        self.body = nn.ModuleList()
        self.body.append(nn.Conv2d(num_in_ch, num_feat, 3, 1, 1))
        self.body.append(nn.PReLU(num_parameters=num_feat))
        for _ in range(num_conv):
            self.body.append(nn.Conv2d(num_feat, num_feat, 3, 1, 1))
            self.body.append(nn.PReLU(num_parameters=num_feat))
        self.body.append(nn.Conv2d(num_feat, num_out_ch * upscale * upscale, 3, 1, 1))
        self.upsampler = nn.PixelShuffle(upscale)

    def forward(self, x):
        out = x
        for layer in self.body:
            out = layer(out)
        out = self.upsampler(out)
        return out + F.interpolate(x, scale_factor=self.upscale, mode="nearest")


def load_model(weights: Path, threads: Optional[int] = None) -> SRVGGNetCompact:
    if threads:
        torch.set_num_threads(max(1, int(threads)))
    model = SRVGGNetCompact()
    state = torch.load(str(weights), map_location="cpu", weights_only=True)
    model.load_state_dict(state.get("params", state))
    return model.eval()


def upscale_array(model: SRVGGNetCompact, rgb: np.ndarray, tile: int = 256, pad: int = 16,
                  on_tile: Optional[Callable[[int, int], None]] = None) -> np.ndarray:
    """Upscale an HxWx3 uint8 array 4x. Returns an (4H)x(4W)x3 uint8 array.

    The image is processed in tile x tile blocks with `pad` pixels of context on each side;
    only the centre of each result is kept (cropped seam). Results go straight into a uint8
    buffer, so memory stays at about the output size plus one tile.
    """
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
        raise ValueError("expected an HxWx3 uint8 array")
    tile = max(32, int(tile))
    pad = max(0, int(pad))
    h, w, _ = rgb.shape
    s = MODEL_SCALE
    out = np.empty((h * s, w * s, 3), dtype=np.uint8)
    ys, xs = range(0, h, tile), range(0, w, tile)
    total, done = len(ys) * len(xs), 0
    with torch.inference_mode():
        for y0 in ys:
            for x0 in xs:
                ya, yb = max(y0 - pad, 0), min(y0 + tile + pad, h)
                xa, xb = max(x0 - pad, 0), min(x0 + tile + pad, w)
                block = torch.from_numpy(np.array(rgb[ya:yb, xa:xb])).permute(2, 0, 1).unsqueeze(0).float().div_(255.0)
                res = model(block)
                th, tw = min(tile, h - y0), min(tile, w - x0)
                oy, ox = (y0 - ya) * s, (x0 - xa) * s
                crop = res[0, :, oy:oy + th * s, ox:ox + tw * s]
                crop = crop.clamp_(0, 1).mul_(255.0).round_().to(torch.uint8).permute(1, 2, 0)
                out[y0 * s:(y0 + th) * s, x0 * s:(x0 + tw) * s] = crop.numpy()
                del block, res, crop
                done += 1
                if on_tile:
                    on_tile(done, total)
    return out
