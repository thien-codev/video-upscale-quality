#!/usr/bin/env python3
"""Local AI video upscaler using Real-ESRGAN MLX with orientation-aware output.

Examples:
    python upscale_video.py input.mp4
    python upscale_video.py input.mp4 -o master_1080p.mp4 --output-4k delivery_4k.mp4
    python upscale_video.py input.mp4 --no-4k --device cpu
    python upscale_video.py master_1080p.mp4 --only-4k -o delivery_4k.mp4

Frames are decoded and encoded through FFmpeg pipes, so the frame count, frame
rate and audio always stay in sync. Nothing is uploaded anywhere.
"""
from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import cv2
import ffmpeg
import numpy as np
from tqdm import tqdm

log = logging.getLogger("upscale")

HD_SIZE = (1920, 1080)
UHD_SIZE = (3840, 2160)

FSRCNN_SCALE = 3
DEFAULT_FSRCNN = "models/FSRCNN_x3.pb"
FSRCNN_URL = "https://github.com/Saafke/FSRCNN_Tensorflow/raw/master/models/FSRCNN_x3.pb"

FFMPEG_QUIET = ("-loglevel", "error")


# ===============================
# Video metadata
# ===============================
@dataclass
class VideoInfo:
    width: int
    height: int
    fps: Fraction
    sar: Fraction  # sample (pixel) aspect ratio; 1 for square pixels
    frame_count: int  # 0 when unknown
    has_audio: bool

    @property
    def fps_str(self) -> str:
        """Exact rational frame rate for FFmpeg, e.g. '30000/1001'."""
        return f"{self.fps.numerator}/{self.fps.denominator}"


def _parse_ratio(value: str | None, sep: str) -> Fraction | None:
    if not value:
        return None
    try:
        num, den = value.split(sep)
        ratio = Fraction(int(num), int(den))
    except (ValueError, ZeroDivisionError):
        return None
    return ratio if ratio > 0 else None


def probe_video(path: Path) -> VideoInfo:
    try:
        probe = ffmpeg.probe(str(path))
    except ffmpeg.Error as exc:
        raise SystemExit(f"ffprobe failed for {path}:\n{_stderr(exc)}") from exc

    streams = probe.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise SystemExit(f"No video stream found in {path}")

    # avg_frame_rate is the true average; r_frame_rate can be inflated for VFR sources.
    fps = _parse_ratio(video.get("avg_frame_rate"), "/") or _parse_ratio(
        video.get("r_frame_rate"), "/"
    )
    if fps is None:
        raise SystemExit(f"Could not determine frame rate of {path}")

    sar = _parse_ratio(video.get("sample_aspect_ratio"), ":") or Fraction(1)

    frame_count = int(video.get("nb_frames") or 0)
    if not frame_count:
        duration = float(video.get("duration") or probe.get("format", {}).get("duration") or 0)
        frame_count = round(duration * fps) if duration > 0 else 0

    return VideoInfo(
        width=int(video["width"]),
        height=int(video["height"]),
        fps=fps,
        sar=sar,
        frame_count=frame_count,
        has_audio=any(s.get("codec_type") == "audio" for s in streams),
    )


def _stderr(exc: ffmpeg.Error) -> str:
    return (exc.stderr or b"").decode(errors="replace").strip() or str(exc)


# ===============================
# Upscalers
# ===============================
class Upscaler:
    name = "none"

    def upscale(self, frame_bgr: np.ndarray) -> np.ndarray:
        raise NotImplementedError


class RealESRGANUpscaler(Upscaler):
    """Real-ESRGAN General-x4v3 using Apple MLX."""

    def __init__(
        self,
        tile: int = 256,
        denoise_strength: float = 0.5,
    ):
        try:
            from realesrgan_mlx.pipeline_mlx import make_upsampler
        except ImportError as exc:
            raise SystemExit(
                "Real-ESRGAN MLX is not installed in this environment.\n"
                "Install it from your cloned repository with:\n"
                "  python -m pip install -e ./realesrgan-mlx"
            ) from exc

        self.model = make_upsampler(
            "realesr-general-x4v3",
            denoise_strength=denoise_strength,
            tile=tile,
        )

        self.name = (
            f"Real-ESRGAN General-x4v3 MLX "
            f"(tile={tile}, denoise={denoise_strength})"
        )

    def upscale(self, frame_rgb: np.ndarray) -> np.ndarray:
        # FFmpeg supplies RGB frames directly, matching the MLX pipeline's
        # PIL/RGB input convention. Avoid BGR<->RGB conversions per frame.
        sr_rgb, _ = self.model.enhance(frame_rgb)
        return sr_rgb


class FSRCNNUpscaler(Upscaler):
    """OpenCV FSRCNN, CPU only. Needs opencv-contrib-python for cv2.dnn_superres."""

    def __init__(self, model_path: Path):
        if not hasattr(cv2, "dnn_superres"):
            raise SystemExit(
                "cv2.dnn_superres is missing. It ships with opencv-contrib-python, and having\n"
                "opencv-python installed alongside it can shadow it. Fix with:\n"
                "  pip uninstall -y opencv-python opencv-contrib-python && pip install opencv-contrib-python"
            )
        self.sr = cv2.dnn_superres.DnnSuperResImpl_create()
        self.sr.readModel(str(model_path))
        self.sr.setModel("fsrcnn", FSRCNN_SCALE)
        self.name = f"OpenCV FSRCNN x{FSRCNN_SCALE} on cpu ({model_path.name})"

    def upscale(self, frame_bgr: np.ndarray) -> np.ndarray:
        return self.sr.upsample(frame_bgr)


def select_device(requested: str) -> str:
    """Resolve 'auto' to cuda/mps/cpu. Torch is only imported when a GPU is wanted."""
    if requested == "cpu":
        return "cpu"
    try:
        import torch
    except ImportError:
        if requested != "auto":
            raise SystemExit(f"--device {requested} needs PyTorch, which is not installed.")
        log.warning("PyTorch not installed; falling back to CPU (FSRCNN).")
        return "cpu"

    cuda_ok = torch.cuda.is_available()
    mps_ok = getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available()

    if requested == "auto":
        if cuda_ok:
            return "cuda"
        if mps_ok:
            return "mps"
        return "cpu"
    if requested == "cuda" and not cuda_ok:
        raise SystemExit("--device cuda requested but CUDA is not available.")
    if requested == "mps" and not mps_ok:
        raise SystemExit("--device mps requested but Apple MPS is not available.")
    return requested


def find_fsrcnn_model(path: Path) -> Path:
    if path.is_file():
        return path
    raise SystemExit(
        f"FSRCNN model not found: {path}\nDownload it with:\n"
        f"  curl -L -o {path} {FSRCNN_URL}"
    )


def build_upscaler(
    device: str,
    fsrcnn_model: Path,
    tile: int = 256,
    denoise_strength: float = 0.5,
) -> Upscaler:
    if device == "cpu":
        return FSRCNNUpscaler(find_fsrcnn_model(fsrcnn_model))

    return RealESRGANUpscaler(
        tile=tile,
        denoise_strength=denoise_strength,
    )


# ===============================
# Geometry
# ===============================
def fit_frame(frame: np.ndarray, size: tuple[int, int], sar: Fraction = Fraction(1)) -> np.ndarray:
    """Scale to fit inside `size` keeping the display aspect ratio, then pad with black.

    Handles 4:3 -> 16:9 (pillarbox), wider-than-16:9 (letterbox) and anamorphic
    sources (non-square pixels, e.g. DVD 720x480) without stretching or cropping.
    """
    target_w, target_h = size
    h, w = frame.shape[:2]
    display_w = w * sar  # width the frame should have with square pixels

    scale = min(target_w / display_w, target_h / h)
    new_w = min(target_w, max(1, round(display_w * scale)))
    new_h = min(target_h, max(1, round(h * scale)))

    if (new_w, new_h) != (w, h):
        interp = cv2.INTER_LANCZOS4 if new_w * new_h > w * h else cv2.INTER_AREA
        frame = cv2.resize(frame, (new_w, new_h), interpolation=interp)

    pad_x, pad_y = target_w - new_w, target_h - new_h
    if pad_x or pad_y:
        frame = cv2.copyMakeBorder(
            frame,
            pad_y // 2, pad_y - pad_y // 2,
            pad_x // 2, pad_x - pad_x // 2,
            cv2.BORDER_CONSTANT, value=(0, 0, 0),
        )
    return frame


# ===============================
# FFmpeg pipelines
# ===============================
def _open_decoder(src: Path, info: VideoInfo):
    """Decode `src` to raw BGR frames at a constant frame rate on stdout."""
    return (
        ffmpeg.input(str(src))
        .output("pipe:", format="rawvideo", pix_fmt="rgb24", r=info.fps_str)
        .global_args(*FFMPEG_QUIET, "-nostdin")
        .run_async(pipe_stdout=True)
    )


def _open_encoder(
    dst: Path,
    src: Path,
    info: VideoInfo,
    size: tuple[int, int],
    crf: int,
    preset: str,
    encoder: str,
    bitrate: str,
):
    """Encode RGB frames; use VideoToolbox HEVC when explicitly selected/available."""
    width, height = size
    video = ffmpeg.input(
        "pipe:", format="rawvideo", pix_fmt="rgb24", s=f"{width}x{height}", r=info.fps_str
    )
    streams = [video]
    kwargs = {
        "vcodec": encoder,
        "pix_fmt": "yuv420p",
        "r": info.fps_str,
        "movflags": "+faststart",
    }
    if encoder == "hevc_videotoolbox":
        # VideoToolbox uses a target bitrate rather than x264's CRF/preset.
        kwargs["b:v"] = bitrate
        kwargs["tag:v"] = "hvc1"
    else:
        kwargs["crf"] = crf
        kwargs["preset"] = preset

    if info.has_audio:
        streams.append(ffmpeg.input(str(src)).audio)
        kwargs["acodec"] = "copy"
    return (
        ffmpeg.output(*streams, str(dst), **kwargs)
        .overwrite_output()
        .global_args(*FFMPEG_QUIET, "-nostdin")
        .run_async(pipe_stdin=True)
    )


def _resolve_encoder(requested: str) -> str:
    """Choose an available encoder; auto prefers Apple's hardware HEVC encoder."""
    if requested != "auto":
        return requested
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            check=True, capture_output=True, text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "libx264"
    return "hevc_videotoolbox" if "hevc_videotoolbox" in result.stdout else "libx264"



def upscale_video(
    src: Path,
    dst: Path,
    info: VideoInfo,
    upscaler: Upscaler,
    crf: int,
    preset: str,
    size: tuple[int, int],
    encoder_name: str,
    bitrate: str,
) -> int:
    """AI-upscale each frame, minimizing copies and reporting stage timings."""
    frame_bytes = info.width * info.height * 3
    decoder = _open_decoder(src, info)
    encoder = _open_encoder(
        dst, src, info, size, crf, preset, encoder_name, bitrate
    )
    written = 0
    read_seconds = infer_seconds = write_seconds = 0.0

    try:
        with tqdm(total=info.frame_count or None, desc=upscaler.name, unit="frame") as bar:
            while True:
                t0 = time.perf_counter()
                buf = decoder.stdout.read(frame_bytes)
                t1 = time.perf_counter()
                read_seconds += t1 - t0
                if len(buf) < frame_bytes:
                    break

                # frombuffer is a view over the pipe buffer; no extra input copy.
                frame = np.frombuffer(buf, np.uint8).reshape(info.height, info.width, 3)
                t2 = time.perf_counter()
                out = upscaler.upscale(frame)
                out = fit_frame(out, size, info.sar)
                infer_seconds += time.perf_counter() - t2

                # A memoryview avoids allocating another ~100 MB bytes object
                # for every 8K RGB frame (assuming contiguous output).
                out = np.ascontiguousarray(out)
                t3 = time.perf_counter()
                encoder.stdin.write(memoryview(out).cast("B"))
                write_seconds += time.perf_counter() - t3

                written += 1
                bar.update(1)
    except BrokenPipeError as exc:
        raise SystemExit("FFmpeg encoder exited early; see its error output above.") from exc
    finally:
        decoder.stdout.close()
        try:
            encoder.stdin.close()
        except BrokenPipeError:
            pass
        decoder.wait()
        encoder.wait()

    if decoder.returncode != 0:
        raise SystemExit(f"FFmpeg decoder failed (exit code {decoder.returncode}).")
    if encoder.returncode != 0:
        raise SystemExit(f"FFmpeg encoder failed (exit code {encoder.returncode}).")
    if written == 0:
        raise SystemExit("No frames were decoded from the input.")
    if info.frame_count and abs(written - info.frame_count) > 2:
        log.warning("Expected about %d frames but wrote %d.", info.frame_count, written)

    log.info(
        "Timing totals: decode/read %.1fs (%.1f ms/frame), AI+fit %.1fs (%.1f ms/frame), "
        "encoder write %.1fs (%.1f ms/frame)",
        read_seconds, read_seconds * 1000 / written,
        infer_seconds, infer_seconds * 1000 / written,
        write_seconds, write_seconds * 1000 / written,
    )
    return written



def lanczos_upscale(src: Path, dst: Path, size: tuple[int, int], crf: int, preset: str) -> None:
    """Re-encode `src` at `size` with a Lanczos resize. Audio is copied as-is."""
    width, height = size
    has_audio = probe_video(src).has_audio
    source = ffmpeg.input(str(src))
    streams = [source.video.filter("scale", width, height, flags="lanczos")]
    kwargs = {
        "vcodec": "libx264",
        "pix_fmt": "yuv420p",
        "crf": crf,
        "preset": preset,
        "movflags": "+faststart",
    }
    if has_audio:
        streams.append(source.audio)
        kwargs["acodec"] = "copy"
    try:
        (
            ffmpeg.output(*streams, str(dst), **kwargs)
            .overwrite_output()
            .global_args(*FFMPEG_QUIET, "-stats", "-nostdin")
            .run()
        )
    except ffmpeg.Error as exc:
        raise SystemExit(f"FFmpeg 4K upscale failed:\n{_stderr(exc)}") from exc


# ===============================
# CLI
# ===============================
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AI-upscale video with MLX and preserve source orientation, frame rate and audio.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="source video file")
    parser.add_argument(
        "-o", "--output", type=Path, default=None,
        help="output path (default: orientation-aware 8K output). With --only-4k this is the 4K output path.",
    )
    parser.add_argument(
        "--output-4k", type=Path, default=None,
        help="4K output path (default: <input>_4k.mp4)",
    )
    parser.add_argument("--no-4k", action="store_true", help="skip the 4K delivery file")
    parser.add_argument(
        "--target-size", default=None,
        help="exact output size WxH (the backend computes source x scale, capped at 4K); written to -o",
    )
    parser.add_argument(
        "--only-4k", action="store_true",
        help="skip AI upscaling and only Lanczos-scale INPUT (e.g. an existing 1080p master) to 4K",
    )
    parser.add_argument(
        "--device", choices=("auto", "cuda", "mps", "cpu"), default="auto",
        help="cuda/mps run Real-ESRGAN; cpu runs OpenCV FSRCNN",
    )
    parser.add_argument("--tile", type=int, default=256, help="MLX inference tile size")
    parser.add_argument("--denoise-strength", type=float, default=0.5, help="General-x4v3 denoise strength: 0=max denoise, 1=preserve noise")
    parser.add_argument("--fsrcnn-model", type=Path, default=Path(DEFAULT_FSRCNN), help="FSRCNN .pb file for the CPU path")
    parser.add_argument("--crf", type=int, default=18, help="x264 quality; lower is better and larger")
    parser.add_argument("--preset", default="veryfast", help="libx264 speed preset (ultrafast ... veryslow)")
    parser.add_argument(
        "--encoder", choices=("auto", "hevc_videotoolbox", "libx264"), default="auto",
        help="auto prefers Apple hardware HEVC when FFmpeg provides it",
    )
    parser.add_argument(
        "--bitrate", default="120M",
        help="target bitrate for hevc_videotoolbox (ignored by libx264)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")

    args = parser.parse_args(argv)
    if args.no_4k and args.only_4k:
        parser.error("--no-4k and --only-4k are mutually exclusive")
    if args.no_4k and args.output_4k:
        parser.error("--output-4k has no effect together with --no-4k")
    if args.only_4k and args.output_4k:
        parser.error("with --only-4k use -o/--output for the 4K path")
    return args


def check_tools() -> None:
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        raise SystemExit(f"{' and '.join(missing)} not found in PATH. Install FFmpeg first.")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="[%(levelname)s] %(message)s",
    )
    check_tools()

    src: Path = args.input
    if not src.is_file():
        raise SystemExit(f"Input video not found: {src}")

    if args.only_4k:
        dst = args.output or src.with_name(f"{src.stem}_4k.mp4")
        log.info("Creating 4K delivery file from %s (Lanczos)...", src)
        lanczos_upscale(src, dst, UHD_SIZE, args.crf, args.preset)
        log.info("4K delivery complete: %s", dst)
        return 0

    info = probe_video(src)
    log.info(
        "Source: %dx%d, %s fps, %s frames, audio=%s",
        info.width, info.height, info.fps_str,
        info.frame_count or "unknown", "yes" if info.has_audio else "no",
    )
    if info.sar != 1:
        log.info("Anamorphic source (pixel aspect %s); output will use the display aspect.", info.sar)
    if info.height >= HD_SIZE[1]:
        log.warning("Source is already %dp; AI upscaling adds little here. Consider --only-4k.", info.height)

    device = select_device(args.device)
    upscaler = build_upscaler(
        device,
        args.fsrcnn_model,
        tile=args.tile,
        denoise_strength=args.denoise_strength,
    )
    log.info("Upscaler: %s", upscaler.name)
    encoder_name = _resolve_encoder(args.encoder)
    log.info("Video encoder: %s%s", encoder_name,
             f" (target {args.bitrate})" if encoder_name == "hevc_videotoolbox" else "")

    # Select output resolution based on source orientation and args.
    if args.target_size:
        try:
            output_size = tuple(int(v) for v in args.target_size.lower().split("x"))
            assert len(output_size) == 2 and all(v >= 2 and v % 2 == 0 for v in output_size)
        except (ValueError, AssertionError):
            raise SystemExit(f"--target-size must be WxH with even numbers, got {args.target_size!r}")
        orientation = "portrait" if output_size[1] > output_size[0] else "landscape"
        dst = args.output or args.output_4k or src.with_name(f"{src.stem}_upscaled.mp4")
    elif args.output_4k:
        # If --output-4k is specified, create 4K output (3840x2160)
        if info.height > info.width:
            output_size = (2160, 3840)  # Portrait 4K
            orientation = "portrait"
        elif info.width > info.height:
            output_size = (3840, 2160)  # Landscape 4K
            orientation = "landscape"
        else:
            output_size = (3840, 3840)  # Square 4K
            orientation = "square"
        dst = args.output_4k
        log.info("Creating 4K output: %s", dst)
    else:
        # Original behavior: 8K or 1080p
        if info.height > info.width:
            output_size = (4320, 7680) if not args.no_4k else (1080, 1920)
            orientation = "portrait"
        elif info.width > info.height:
            output_size = (7680, 4320) if not args.no_4k else (1920, 1080)
            orientation = "landscape"
        else:
            output_size = (4320, 4320) if not args.no_4k else (1080, 1080)
            orientation = "square"

        suffix = "_8k" if not args.no_4k else "_1080p"
        dst = args.output or src.with_name(f"{src.stem}{suffix}.mp4")

    dst.parent.mkdir(parents=True, exist_ok=True)

    log.info(
        "Output: %dx%d (%s), preserving source orientation",
        output_size[0], output_size[1], orientation,
    )

    written = upscale_video(
        src, dst, info, upscaler, args.crf, args.preset,
        size=output_size,
        encoder_name=encoder_name,
        bitrate=args.bitrate,
    )

    log.info("Video complete (%d frames): %s", written, dst)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
