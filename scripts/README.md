# 📁 Scripts Organization

Organized upscaling scripts separated by type for easy management.

## Structure

```
scripts/
├── 📺 video/           ← Video upscaling scripts
│   ├── upscale_hd.sh              (1920×1080)
│   ├── upscale_2k.sh              (2560×1440)
│   ├── upscale_4k.sh              (3840×2160)
│   ├── upscale_all_resolutions.sh (all 4 resolutions)
│   └── upscale_video.py           (core logic)
│
└── 🖼️  image/          ← Image upscaling scripts
    ├── upscale_image_hd.sh           (1920×1080)
    ├── upscale_image_2k.sh           (2560×1440)
    ├── upscale_image_4k.sh           (3840×2160)
    ├── upscale_image_all_resolutions.sh (all 3 resolutions)
    ├── upscale_image_hq.sh           (4x high quality)
    ├── upscale_image_fast.sh         (4x fast mode)
    └── upscale_image.py              (core logic)
```

## Usage

### Video Upscaling

```bash
# From project root:
./scripts/video/upscale_hd.sh video.mp4
./scripts/video/upscale_2k.sh video.mp4
./scripts/video/upscale_4k.sh video.mp4
./scripts/video/upscale_all_resolutions.sh video.mp4
```

### Image Upscaling (Resolution Targets)

```bash
# From project root:
./scripts/image/upscale_image_hd.sh photo.jpg    # → 1920×1080
./scripts/image/upscale_image_2k.sh photo.jpg    # → 2560×1440
./scripts/image/upscale_image_4k.sh photo.jpg    # → 3840×2160
./scripts/image/upscale_image_all_resolutions.sh photo.jpg  # → all 3
```

### Image Upscaling (Quality Presets)

```bash
# From project root:
./scripts/image/upscale_image_hq.sh photo.jpg    # High quality (4x)
./scripts/image/upscale_image_fast.sh photo.jpg  # Fast mode (4x)

# Or with Python directly:
source .venv/bin/activate
python3 scripts/image/upscale_image.py photo.jpg
```

## Script Details

### Video Scripts

| Script | Resolution | Speed | Use Case |
|--------|-----------|-------|----------|
| `upscale_hd.sh` | 1920×1080 | Fast | Web, streaming |
| `upscale_2k.sh` | 2560×1440 | Medium | Premium displays |
| `upscale_4k.sh` | 3840×2160 | Varies | Professional |
| `upscale_all_resolutions.sh` | All 4 | Variable | Complete pipeline |

### Image Scripts - Resolution Targets

| Script | Output | Quality | Use Case |
|--------|--------|---------|----------|
| `upscale_image_hd.sh` | 1920×1080 | High | Full HD displays |
| `upscale_image_2k.sh` | 2560×1440 | High | Premium displays |
| `upscale_image_4k.sh` | 3840×2160 | High | 4K displays, print |
| `upscale_image_all_resolutions.sh` | All 3 | High | Multi-format delivery |

### Image Scripts - Quality Presets

| Script | Scale | Quality | Use Case |
|--------|-------|---------|----------|
| `upscale_image_hq.sh` | 4× | High | Photo restoration |
| `upscale_image_fast.sh` | 4× | Balanced | Batch processing |
| `upscale_image.py` | 4× | Custom | Advanced control |

## Key Files

- `upscale_video.py` — Core video upscaling logic (Real-ESRGAN MLX)
- `upscale_image.py` — Core image upscaling logic (Real-ESRGAN MLX)

Both are referenced by shell scripts with relative paths (`../upscale_video.py`, `../upscale_image.py`).

## Quick Reference

```bash
# Navigate to project root first
cd ~/Documents/FunnyStuff/upscale_video_4k

# Then run scripts
./scripts/video/upscale_hd.sh input.mp4
./scripts/image/upscale_image_hq.sh photo.jpg
```

All outputs are automatically organized to:
- `upscaled_videos/{hd,2k,4k,8k}/`
- `upscaled_images/{2x,4x,8x}/`
