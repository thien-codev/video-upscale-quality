"""CPU image upscaling: tiled AI engine, size handling, pixel cap and the Lanczos fallback."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from src.errors import ApiError
from src.mediacheck import inspect_image

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "image"
SCRIPT = SCRIPTS / "upscale_image_cpu.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("upscale_image_cpu_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _photo(path: Path, size=(48, 36)) -> Path:
    im = Image.effect_noise(size, 40).convert("RGB")
    im.paste((200, 30, 30), (4, 4, 20, 20))
    im.save(path)
    return path


def _run(*args, env=None):
    e = {**os.environ, **(env or {})}
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=e)


# ---- fallback and size handling (no torch needed) ----

def test_missing_weights_falls_back_to_lanczos(tmp_path):
    src, out = _photo(tmp_path / "a.png"), tmp_path / "o.png"
    r = _run(src, "-o", out, "--size", "100x75", env={"MODEL_DIR": str(tmp_path / "nope")})
    assert r.returncode == 0, r.stderr
    assert "MODE: lanczos" in r.stdout and "WARNING: AI weights not found" in r.stdout
    assert Image.open(out).size == (100, 75)


def test_no_torch_falls_back_to_lanczos(tmp_path):
    (tmp_path / "realesr-general-x4v3.pth").write_bytes(b"not a real model")
    src, out = _photo(tmp_path / "a.png"), tmp_path / "o.png"
    r = _run(src, "-o", out, env={"MODEL_DIR": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    assert "MODE: lanczos" in r.stdout and "WARNING:" in r.stdout  # no torch, or unreadable weights
    assert Image.open(out).size == (192, 144)


def test_progress_lines_end_at_100(tmp_path):
    src, out = _photo(tmp_path / "a.png"), tmp_path / "o.png"
    r = _run(src, "-o", out, env={"MODEL_DIR": str(tmp_path)})
    values = [int(l.split(":")[1]) for l in r.stdout.splitlines() if l.startswith("PROGRESS:")]
    assert values == sorted(values) and values[-1] == 100


def test_script_rejects_too_many_pixels(tmp_path):
    src, out = _photo(tmp_path / "a.png"), tmp_path / "o.png"
    r = _run(src, "-o", out, "--max-pixels", "1000")
    assert r.returncode != 0 and "image_too_large" in r.stderr
    assert not out.exists()


def test_model_input_size_shrinks_huge_inputs_but_keeps_target_reachable():
    mod = _load_script()
    assert mod.model_input_size(1000, 800, (2000, 1600), 4_000_000) == (1000, 800)
    w, h = mod.model_input_size(4000, 3000, (3240, 2430), 4_000_000)
    assert w * h <= 4_000_000 * 1.01 and 4 * w >= 3240 and 4 * h >= 2430
    # a tight cap never goes below what the target needs
    w, h = mod.model_input_size(4000, 3000, (3240, 2430), 100)
    assert (w, h) == (810, 608)


def test_api_rejects_oversized_image_before_queueing(tmp_path, monkeypatch):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "cpu_ai_max_input_pixels", 1000)
    p = _photo(tmp_path / "big.png", (60, 40))
    with pytest.raises(ApiError) as e:
        inspect_image(p)
    assert e.value.status_code == 400 and e.value.code == "image_too_large"
    monkeypatch.setattr(get_settings(), "cpu_ai_max_input_pixels", 16_000_000)
    assert inspect_image(p).width == 60


def test_processor_rejects_oversized_image(tmp_path, monkeypatch):
    from src.config import get_settings
    from src.processors.base import ImageUpscaleConfig
    from src.processors.local import LocalImageUpscaler
    monkeypatch.setattr(get_settings(), "cpu_ai_max_input_pixels", 1000)
    up = LocalImageUpscaler(SCRIPTS.parent)
    res = up.upscale(_photo(tmp_path / "a.png", (60, 40)), tmp_path / "o.png", ImageUpscaleConfig(scale_factor=4))
    assert not res["success"] and "image_too_large" in res["error"]


def test_processor_reports_mode_and_progress(tmp_path, monkeypatch):
    from src.processors.base import ImageUpscaleConfig
    from src.processors.local import LocalImageUpscaler
    monkeypatch.setenv("MODEL_DIR", str(tmp_path / "none"))
    seen = []
    up = LocalImageUpscaler(SCRIPTS.parent)
    res = up.upscale(_photo(tmp_path / "a.png"), tmp_path / "o.png",
                     ImageUpscaleConfig(scale_factor=4, target_size=(100, 75)),
                     progress_callback=lambda p, eta: seen.append(p))
    assert res["success"] and res["mode"] == "lanczos" and res["output_resolution"] == (100, 75)
    assert seen[-1] == 100


# ---- image modes, orientation, limits (no torch needed) ----

def _exif_orientation_jpeg(path: Path, orientation: int, size=(60, 40)) -> Path:
    im = Image.effect_noise(size, 40).convert("RGB")
    exif = Image.Exif()
    exif[0x0112] = orientation
    im.save(path, exif=exif)
    return path


def test_exif_orientation_6_backend_and_script_agree(tmp_path, monkeypatch):
    src = _exif_orientation_jpeg(tmp_path / "phone.jpg", 6, (60, 40))  # stored landscape, shown portrait
    assert inspect_image(src)[:2] == (40, 60)
    from src.processors.base import ImageUpscaleConfig
    from src.processors.local import LocalImageUpscaler
    monkeypatch.setenv("MODEL_DIR", str(tmp_path / "none"))
    res = LocalImageUpscaler(SCRIPTS.parent).upscale(src, tmp_path / "o.png",
                                                     ImageUpscaleConfig(scale_factor=4, target_size=(80, 120)))
    assert res["success"] and res["input_resolution"] == (40, 60)
    assert Image.open(tmp_path / "o.png").size == (80, 120)  # aspect kept, nothing squashed


def test_rgba_png_keeps_alpha(tmp_path):
    src = tmp_path / "a.png"
    im = Image.effect_noise((30, 20), 40).convert("RGBA")
    im.putalpha(Image.linear_gradient("L").resize((30, 20)))
    im.save(src)
    r = _run(src, "-o", tmp_path / "o.png", "--size", "90x60", env={"MODEL_DIR": str(tmp_path / "x")})
    assert r.returncode == 0, r.stderr
    out = Image.open(tmp_path / "o.png")
    assert out.mode == "RGBA" and out.size == (90, 60)
    lo, hi = out.getchannel("A").getextrema()
    assert lo < 40 and hi > 215  # gradient survived
    r = _run(src, "-o", tmp_path / "o.jpg", "--size", "90x60", env={"MODEL_DIR": str(tmp_path / "x")})
    assert r.returncode == 0 and Image.open(tmp_path / "o.jpg").mode == "RGB"
    assert "flattened onto white" in r.stdout


def test_palette_with_transparency_and_la(tmp_path):
    p = Image.new("P", (10, 10)); p.putpalette([255, 0, 0] * 256); p.info["transparency"] = 0
    p.save(tmp_path / "p.png", transparency=0)
    la = Image.new("LA", (10, 10), (100, 128)); la.save(tmp_path / "la.png")
    for name in ("p", "la"):
        r = _run(tmp_path / f"{name}.png", "-o", tmp_path / f"{name}_o.webp", "--size", "20x20",
                 env={"MODEL_DIR": str(tmp_path / "x")})
        assert r.returncode == 0, r.stderr
        assert Image.open(tmp_path / f"{name}_o.webp").mode == "RGBA"


def test_cmyk_jpeg_converts(tmp_path):
    Image.new("CMYK", (16, 16), (0, 255, 255, 0)).save(tmp_path / "c.jpg")  # red-ish
    r = _run(tmp_path / "c.jpg", "-o", tmp_path / "o.png", "--size", "32x32", env={"MODEL_DIR": str(tmp_path / "x")})
    assert r.returncode == 0, r.stderr
    out = Image.open(tmp_path / "o.png")
    assert out.mode == "RGB" and out.size == (32, 32)


def test_16bit_png_scaled_not_clipped(tmp_path):
    import numpy as np
    arr = np.full((16, 16), 32768, dtype=np.uint16)  # mid grey
    arr[:, :4] = 65535
    Image.fromarray(arr).save(tmp_path / "g.png")
    assert Image.open(tmp_path / "g.png").mode.startswith("I")
    r = _run(tmp_path / "g.png", "-o", tmp_path / "o.png", "--size", "16x16", "--denoise-strength", "1",
             env={"MODEL_DIR": str(tmp_path / "x")})
    assert r.returncode == 0, r.stderr
    out = Image.open(tmp_path / "o.png").convert("L")
    assert out.getpixel((1, 8)) >= 250 and 120 <= out.getpixel((12, 8)) <= 136


def test_animated_uses_first_frame_and_says_so(tmp_path):
    frames = [Image.new("RGB", (12, 12), c) for c in ((255, 0, 0), (0, 255, 0))]
    frames[0].save(tmp_path / "a.gif", save_all=True, append_images=frames[1:])
    r = _run(tmp_path / "a.gif", "-o", tmp_path / "o.png", "--size", "24x24", "--denoise-strength", "1",
             env={"MODEL_DIR": str(tmp_path / "x")})
    assert r.returncode == 0, r.stderr
    assert "NOTE: animated image with 2 frames" in r.stdout
    assert Image.open(tmp_path / "o.png").convert("RGB").getpixel((5, 5))[0] > 200


def test_pixel_limit_checked_before_decode(tmp_path, monkeypatch):
    mod = _load_script()
    src = _photo(tmp_path / "a.png", (60, 40))
    monkeypatch.setattr(Image.Image, "load", lambda self: (_ for _ in ()).throw(AssertionError("decoded")))
    monkeypatch.setattr(Image.Image, "convert", lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("converted")))
    with pytest.raises(SystemExit) as e:
        mod.load_image(src, 1000)
    assert "image_too_large" in str(e.value)


def test_decompression_bomb_is_clear_failure(tmp_path):
    mod = _load_script()
    src = _photo(tmp_path / "a.png", (60, 40))
    old = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = 100  # > 2x over: Pillow raises DecompressionBombError at open
    try:
        with pytest.raises(SystemExit) as e:
            mod.load_image(src, 16_000_000)
    finally:
        Image.MAX_IMAGE_PIXELS = old
    assert "image_too_large" in str(e.value)


def test_default_threads_divides_by_worker_concurrency(monkeypatch):
    mod = _load_script()
    cpus = len(os.sched_getaffinity(0))
    monkeypatch.delenv("WORKER_CONCURRENCY", raising=False)
    assert mod.default_threads() == cpus
    monkeypatch.setenv("WORKER_CONCURRENCY", "2")
    assert mod.default_threads() == max(1, cpus // 2)
    monkeypatch.setenv("WORKER_CONCURRENCY", "9999")
    assert mod.default_threads() == 1


# ---- AI engine (needs PyTorch; skipped where it is not installed) ----

@pytest.fixture(scope="module")
def engine():
    pytest.importorskip("torch")
    sys.path.insert(0, str(SCRIPTS))
    import realesrgan_compact
    return realesrgan_compact


@pytest.fixture(scope="module")
def tiny_model(engine):
    import torch
    torch.manual_seed(0)
    # 4 conv layers: receptive field radius 6, so a pad of 8 makes tiling exact
    m = engine.SRVGGNetCompact(num_conv=4)
    for p in m.parameters():
        torch.nn.init.normal_(p, 0, 0.05)
    return m.eval()


def test_tiled_equals_untiled(engine, tiny_model):
    import numpy as np
    rgb = np.asarray(Image.effect_noise((70, 53), 60).convert("RGB"), dtype=np.uint8)
    whole = engine.upscale_array(tiny_model, rgb, tile=512, pad=0)
    tiled = engine.upscale_array(tiny_model, rgb, tile=32, pad=8)
    assert whole.shape == tiled.shape == (53 * 4, 70 * 4, 3) and tiled.dtype == np.uint8
    assert np.abs(whole.astype(int) - tiled.astype(int)).max() <= 1


def test_tile_callback_counts_every_tile(engine, tiny_model):
    import numpy as np
    calls = []
    engine.upscale_array(tiny_model, np.zeros((70, 53, 3), np.uint8), tile=32, pad=4,
                         on_tile=lambda d, t: calls.append((d, t)))
    assert calls[-1] == (6, 6) and [c[0] for c in calls] == list(range(1, 7))


@pytest.mark.parametrize("size", [(100, 75), (192, 144), (300, 225), (192, 80)])
def test_ai_path_hits_exact_target_size(tmp_path, engine, monkeypatch, size):
    import torch
    mod = _load_script()
    weights = tmp_path / mod.WEIGHTS_NAME
    torch.manual_seed(1)
    torch.save(engine.SRVGGNetCompact().state_dict(), weights)  # real architecture, random weights
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    monkeypatch.setenv("AI_THREADS", "1")
    out = tmp_path / "o.png"
    r = _run(_photo(tmp_path / "a.png"), "-o", out, "--size", f"{size[0]}x{size[1]}",
             env={"MODEL_DIR": str(tmp_path), "AI_THREADS": "1", "AI_TILE": "32",
                  "PYTHONPATH": os.pathsep.join(p for p in sys.path if "site-packages" in p)})
    assert r.returncode == 0, r.stderr
    assert "MODE: ai" in r.stdout
    assert Image.open(out).size == size
    ticks = [l for l in r.stdout.splitlines() if l.startswith("PROGRESS:")]
    assert len(ticks) >= 4  # per-tile progress, not just start and end


def test_ai_failure_falls_back(tmp_path, monkeypatch):
    mod = _load_script()
    (tmp_path / mod.WEIGHTS_NAME).write_bytes(b"corrupt")
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    img = Image.new("RGB", (20, 20))
    assert mod.upscale_with_ai(img, (80, 80)) is None


def test_real_weights_if_present(tmp_path, engine):
    import shutil
    mod = _load_script()
    src_dir = Path(os.environ.get("MODEL_DIR", "/tmp/m"))
    weights = next((p for p in (src_dir / mod.WEIGHTS_NAME, src_dir / "general.pth") if p.is_file()), None)
    if weights is None:
        pytest.skip("real weights not available")
    shutil.copy(weights, tmp_path / mod.WEIGHTS_NAME)
    out = tmp_path / "o.png"
    r = _run(_photo(tmp_path / "a.png", (40, 30)), "-o", out, "--size", "160x120",
             env={"MODEL_DIR": str(tmp_path), "AI_THREADS": "2",
                  "PYTHONPATH": os.pathsep.join(p for p in sys.path if "site-packages" in p)})
    assert r.returncode == 0, r.stderr
    assert "MODE: ai" in r.stdout and Image.open(out).size == (160, 120)
