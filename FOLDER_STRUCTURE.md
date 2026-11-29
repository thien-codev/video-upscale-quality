# 📁 Project Folder Structure

Organized upscaling project with dedicated folders for videos and images by resolution.

---

## Directory Layout

```
upscale_video_4k/
├── 📁 upscaled_videos/          ← All video outputs
│   ├── 📁 hd/                   ← 1920×1080
│   ├── 📁 2k/                   ← 2560×1440
│   ├── 📁 4k/                   ← 3840×2160
│   └── 📁 8k/                   ← 7680×4320
│
├── 📁 upscaled_images/          ← All image outputs
│   ├── 📁 2x/                   ← 2× scale
│   ├── 📁 4x/                   ← 4× scale
│   └── 📁 8x/                   ← 8× scale
│
├── 📁 realesrgan-mlx/           ← MLX upscaling backend
├── 📁 models/                   ← Model files
│
├── 🎬 upscale_video.py          ← Main video upscaler
├── 🖼️  upscale_image.py          ← Main image upscaler
│
├── 📺 upscale_hd.sh             ← HD (1080p) script
├── 📺 upscale_2k.sh             ← 2K script
├── 📺 upscale_4k.sh             ← 4K script
├── 📺 upscale_all_resolutions.sh ← All resolutions
│
├── 🖼️  upscale_image_hq.sh       ← Image HQ preset
├── 🖼️  upscale_image_fast.sh     ← Image fast preset
│
├── 📖 RESOLUTION_GUIDE.md       ← Usage guide
├── 📖 FOLDER_STRUCTURE.md       ← This file
└── 📄 README.md                 ← Project readme
```

---

## 📺 Video Output Organization

### HD (1920×1080)
```
upscaled_videos/hd/
├── video_1_hd_1080p.mp4
├── video_2_hd_1080p.mp4
└── ...
```
- **Quality:** ⭐⭐⭐⭐
- **Bitrate:** 100M
- **Use:** Web streaming, standard playback
- **Scripts:** `./upscale_hd.sh`, `./upscale_all_resolutions.sh`

### 2K (2560×1440)
```
upscaled_videos/2k/
├── video_1_2k_2560x1440.mp4
├── video_2_2k_2560x1440.mp4
└── ...
```
- **Quality:** ⭐⭐⭐⭐⭐
- **Bitrate:** 80M
- **Use:** High-end displays, premium streaming
- **Scripts:** `./upscale_2k.sh`, `./upscale_all_resolutions.sh`

### 4K (3840×2160)
```
upscaled_videos/4k/
├── video_1_4k_3840x2160.mp4
├── video_2_4k_3840x2160.mp4
└── ...
```
- **Quality:** ⭐⭐⭐⭐⭐
- **Bitrate:** 100M
- **Use:** Professional, 4K displays
- **Scripts:** `./upscale_4k.sh`, `./upscale_all_resolutions.sh`

### 8K (7680×4320)
```
upscaled_videos/8k/
├── video_1_8k_7680x4320.mp4
├── video_2_8k_7680x4320.mp4
└── ...
```
- **Quality:** ⭐⭐⭐⭐⭐
- **Bitrate:** 120M
- **Use:** Archive, cinema, future-proof
- **Scripts:** `./upscale_all_resolutions.sh`

---

## 🖼️ Image Output Organization

### 2x Scale
```
upscaled_images/2x/
├── photo_1_2x.png
├── photo_2_2x.png
└── ...
```
- **Scale:** 2× resolution
- **Use:** Mobile screens, thumbnails
- **Script:** `python3 upscale_image_all_sizes.py`

### 4x Scale (Standard)
```
upscaled_images/4x/
├── photo_1_4x_hq.png
├── photo_2_4x_fast.png
└── ...
```
- **Scale:** 4× resolution
- **Use:** Desktop displays, standard upscaling
- **Scripts:** `./upscale_image_hq.sh`, `./upscale_image_fast.sh`, `./upscale_image.py`

### 8x Scale (Maximum)
```
upscaled_images/8x/
├── photo_1_8x.png
├── photo_2_8x.png
└── ...
```
- **Scale:** 8× resolution
- **Use:** Print quality, large displays
- **Script:** `python3 upscale_image_all_sizes.py`

---

## 🚀 Quick Start by Folder

### Generate Video in HD Folder
```bash
./upscale_hd.sh video.mp4
# → automatically saves to upscaled_videos/hd/video_hd_1080p.mp4
```

### Generate All Video Resolutions
```bash
./upscale_all_resolutions.sh video.mp4 my_video
# → automatically distributes to:
#   upscaled_videos/hd/my_video_hd_1080p.mp4
#   upscaled_videos/2k/my_video_2k_2560x1440.mp4
#   upscaled_videos/4k/my_video_4k_3840x2160.mp4
#   upscaled_videos/8k/my_video_8k_7680x4320.mp4
```

### Generate Image (HQ to 4x folder)
```bash
./upscale_image_hq.sh photo.jpg
# → automatically saves to upscaled_images/4x/photo_4x_hq.png
```

### Generate All Image Scales
```bash
source .venv/bin/activate
python3 upscale_image_all_sizes.py photo.jpg
# → automatically distributes to:
#   upscaled_images/2x/photo_2x.png
#   upscaled_images/4x/photo_4x.png
#   upscaled_images/8x/photo_8x.png
```

---

## 📊 Folder Benefits

✅ **Organized by Resolution** — Easy to find output files
✅ **Automatic Sorting** — Scripts create folders automatically
✅ **Batch Processing** — Multiple files in same resolution folder
✅ **Separation of Concerns** — Videos and images kept separate
✅ **Scalable Structure** — Add new resolutions easily
✅ **Clean Workspace** — Input files stay in project root

---

## 🧹 Cleanup & Maintenance

### View all outputs
```bash
# Count files by resolution
find upscaled_videos -type f | wc -l
find upscaled_images -type f | wc -l

# Check total size
du -sh upscaled_videos
du -sh upscaled_images
```

### Move outputs elsewhere
```bash
# Move all HD videos
mv upscaled_videos/hd/* /path/to/backup/

# Archive by resolution
tar -czf upscaled_videos_hd.tar.gz upscaled_videos/hd/
```

### Clean up old files
```bash
# Remove files older than 30 days
find upscaled_videos -type f -mtime +30 -delete

# Remove specific resolution
rm -rf upscaled_videos/8k/*
```

---

## 📈 Output Statistics

### Example Run
```
Input: test-4.mp4 (3.0 MB, 30.3 sec)
↓
upscaled_videos/hd/
  └─ test-4_hd_1080p.mp4 (163 MB)
upscaled_videos/2k/
  └─ test-4_2k_2560x1440.mp4 (280 MB)
upscaled_videos/4k/
  └─ test-4_4k_3840x2160.mp4 (406 MB)
upscaled_videos/8k/
  └─ test-4_8k_7680x4320.mp4 (847 MB)

Total: 1.7 GB from 3.0 MB input (570x expansion)
```

---

## 🔄 Integration with Workflows

### Example 1: Archive Old Videos
```bash
# Process batch
for video in *.mov *.avi; do
  ./upscale_all_resolutions.sh "$video"
done

# Result: organized by resolution for distribution
upscaled_videos/hd/   → Archive (small files)
upscaled_videos/4k/   → Premium delivery
upscaled_videos/8k/   → Future-proof storage
```

### Example 2: Photo Restoration Project
```bash
# Process photos
for photo in old_photos/*.jpg; do
  ./upscale_image_hq.sh "$photo"
done

# Results organized
upscaled_images/4x/   → Print photos (physical copies)
upscaled_images/8x/   → Display (large screens)
```

### Example 3: Delivery Pipeline
```bash
# Generate all formats once
./upscale_all_resolutions.sh content.mp4

# Select right format for platform
cp upscaled_videos/hd/*.mp4   → YouTube (1080p)
cp upscaled_videos/2k/*.mp4   → Netflix (2K)
cp upscaled_videos/4k/*.mp4   → Premium (4K)
cp upscaled_videos/8k/*.mp4   → Archive
```

---

## ✅ Summary

Your project now has:
- 📁 **8 organized output folders** (4 video resolutions + 3 image scales + 1 buffer)
- 🎬 **Automatic folder creation** in all scripts
- 📊 **Clear organization** by resolution and type
- 🚀 **Easy batch processing** with consistent structure
- 📈 **Scalable design** for future resolutions

All scripts automatically save to the correct folders! 🎉
