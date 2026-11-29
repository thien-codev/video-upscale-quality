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
    ├── upscale_image_hq.sh   (high quality, 4x)
    ├── upscale_image_fast.sh (fast mode, 4x)
    └── upscale_image.py      (core logic)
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

### Image Upscaling

```bash
# From project root:
./scripts/image/upscale_image_hq.sh photo.jpg
./scripts/image/upscale_image_fast.sh photo.jpg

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

### Image Scripts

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
