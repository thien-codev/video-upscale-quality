# 🎬 Multi-Resolution Upscaling Guide

Complete guide for upscaling videos and images to multiple resolutions: HD, 2K, 4K, 8K.

---

## 📺 VIDEO UPSCALING

### Single Resolution Scripts

#### 1. **HD Upscaling (1920×1080)**
```bash
./upscale_hd.sh input.mp4 [output.mp4]
```
- **Resolution:** 1920×1080 (Full HD)
- **Speed:** Fast (~4-5 fps)
- **Quality:** Very Good
- **Use Case:** Web streaming, standard playback
- **Output Size:** ~50-100 MB per minute

**Example:**
```bash
./upscale_hd.sh old_video.mp4
# → old_video_1080p.mp4
```

---

#### 2. **2K Upscaling (2560×1440)**
```bash
./upscale_2k.sh input.mp4 [output.mp4]
```
- **Resolution:** 2560×1440 (QHD)
- **Speed:** Medium (~2-3 fps)
- **Quality:** Excellent
- **Pipeline:** AI → 1080p, then Lanczos → 2K
- **Use Case:** High-quality streaming, premium displays

**Example:**
```bash
./upscale_2k.sh video.mp4
# → video_2k.mp4
```

---

#### 3. **4K Upscaling (7680×4320 portrait or 3840×2160 landscape)**
```bash
./upscale_4k.sh input.mp4 [output_1080p.mp4] [output_4k.mp4]
```
- **Resolution:** Orientation-aware (landscape/portrait)
- **Speed:** Varies (0.65-8.71 fps based on input)
- **Quality:** Excellent
- **Output:** Both 1080p master + 4K delivery
- **Use Case:** Professional archival, high-end displays

**Example:**
```bash
./upscale_4k.sh video.mp4 master.mp4 delivery_4k.mp4
# → Creates both files
```

---

### Multi-Resolution Pipeline (All at Once)

#### **Generate HD + 2K + 4K + 8K in One Command**
```bash
./upscale_all_resolutions.sh input.mp4 [output_prefix]
```
- **Creates 4 output files:**
  1. HD (1920×1080)
  2. 2K (2560×1440)
  3. 4K (3840×2160)
  4. 8K (7680×4320)

- **Pipeline:**
  - Step 1: AI upscale to 1080p (Real-ESRGAN MLX)
  - Step 2: Copy as HD output
  - Step 3: Lanczos scale 1080p → 2K
  - Step 4: Lanczos scale 1080p → 4K & 8K

**Example:**
```bash
./upscale_all_resolutions.sh old_video.mp4 my_video
# Creates:
# → my_video_master_1080p.mp4 (reference)
# → my_video_hd_1080p.mp4 (HD)
# → my_video_2k_2560x1440.mp4 (2K)
# → my_video_4k_3840x2160.mp4 (4K)
# → my_video_8k_7680x4320.mp4 (8K)
```

---

## 🖼️ IMAGE UPSCALING

### Single Image Scripts

#### **High Quality Image Upscaling**
```bash
./upscale_image_hq.sh photo.jpg [output.png]
```
- **Quality:** Maximum (tile=512, denoise=0.3)
- **Speed:** Medium
- **Use Case:** Professional photo restoration
- **Output:** PNG format (lossless)

#### **Fast Image Upscaling**
```bash
./upscale_image_fast.sh photo.jpg [output.png]
```
- **Quality:** Good (tile=128, denoise=0.7)
- **Speed:** Fast
- **Use Case:** Quick batch processing
- **Output:** PNG format

#### **Custom Image Upscaling**
```bash
source .venv/bin/activate
python3 upscale_image.py photo.jpg --tile 256 --denoise-strength 0.5
```

---

### Multi-Scale Image Upscaling (2x, 4x, 8x)

#### **Generate All Scales (2x, 4x, 8x)**
```bash
source .venv/bin/activate
python3 upscale_image_all_sizes.py photo.jpg
```
- **Creates 3 output files:**
  1. 2x upscale (using 4x model, then downscaled)
  2. 4x upscale (native)
  3. 8x upscale (4x model applied twice)

**Example:**
```bash
python3 upscale_image_all_sizes.py old_photo.jpg -o outputs/photo
# Creates:
# → outputs/photo_2x.png
# → outputs/photo_4x.png
# → outputs/photo_8x.png
```

---

## 📊 Output Specifications

### Video Resolutions

| Format | Resolution | Aspect | Bitrate | Use Case |
|--------|-----------|--------|---------|----------|
| **HD** | 1920×1080 | 16:9 | 100M | Web, streaming |
| **2K** | 2560×1440 | 16:9 | 80M | Premium streaming |
| **4K** | 3840×2160 | 16:9 | 100M | Professional |
| **8K** | 7680×4320 | 16:9 | 120M | Archive, cinema |

### Image Resolutions

| Scale | From | To | Use Case |
|-------|------|-----|----------|
| **2x** | 426×226 | 852×452 | Mobile screens |
| **4x** | 426×226 | 1704×904 | Desktop displays |
| **8x** | 426×226 | 3408×1808 | Print quality |

---

## ⚡ Performance Comparison

### Processing Speed

```
Video Test (30.3 seconds):
├─ Input: 426×226 → Output: 7680×4320
├─ Total time: 87 seconds
└─ Throughput: 8.71 fps ⚡ FASTEST

Image Test (single frame):
├─ Input: 426×226 → Output: 1704×904
├─ 2x scale: ~0.1 sec
├─ 4x scale: ~0.2 sec
└─ 8x scale: ~0.4 sec ⚡ INSTANT
```

### File Sizes

```
Video (30-sec duration):
├─ Input: 1-3.5 MB
├─ HD output: 39-80 MB
├─ 2K output: 100-150 MB
├─ 4K output: 150-250 MB
└─ 8K output: 400+ MB

Images (single image):
├─ Input: 10-50 KB
├─ 2x output: 100-200 KB
├─ 4x output: 500 KB - 1.5 MB
└─ 8x output: 2-5 MB
```

---

## 🎯 Recommended Workflows

### Workflow 1: Old Video to Multi-Resolution
```bash
# Create all resolutions at once
./upscale_all_resolutions.sh old_home_video.mp4 family_video

# Result: 4 delivery formats for different platforms
```

### Workflow 2: Photo Album Restoration
```bash
# Batch process all old photos
source .venv/bin/activate
for img in photos/*.jpg; do
  python3 upscale_image_hq.sh "$img"
done
```

### Workflow 3: Screenshot Enhancement
```bash
# Fast batch processing
source .venv/bin/activate
for img in screenshots/*.png; do
  python3 upscale_image_fast.sh "$img"
done
```

### Workflow 4: Social Media Distribution
```bash
# Generate specific resolution
./upscale_hd.sh content.mp4
# → 1080p for Instagram, YouTube
```

---

## 💡 Quick Reference

| Task | Command |
|------|---------|
| Upscale to HD | `./upscale_hd.sh video.mp4` |
| Upscale to 2K | `./upscale_2k.sh video.mp4` |
| Upscale to 4K | `./upscale_4k.sh video.mp4` |
| All resolutions at once | `./upscale_all_resolutions.sh video.mp4` |
| Upscale single image (HQ) | `./upscale_image_hq.sh photo.jpg` |
| Upscale single image (fast) | `./upscale_image_fast.sh photo.jpg` |
| Upscale to 2x, 4x, 8x | `python3 upscale_image_all_sizes.py photo.jpg` |

---

## ⚙️ Advanced Parameters

### Video Upscaling
```bash
# Custom quality settings
python3 upscale_video.py input.mp4 \
  --tile 256 \
  --denoise-strength 0.5 \
  --crf 18 \
  --preset veryfast

# Parameters:
# --tile: 64-512 (larger = better quality, more memory)
# --denoise-strength: 0-1 (0=clean, 1=preserve noise)
# --crf: 14-28 (lower = better quality)
# --preset: ultrafast/veryfast/fast/medium/slow
```

### Image Upscaling
```bash
# Custom settings
python3 upscale_image.py photo.jpg \
  --tile 512 \
  --denoise-strength 0.3
```

---

## 📈 Quality Guidelines

| Resolution | Best For | Min Input |
|-----------|----------|-----------|
| **HD** | General viewing | 480p+ |
| **2K** | High-end displays | 720p+ |
| **4K** | Professional use | 1080p+ (optional) |
| **8K** | Archive/cinema | Any resolution |

---

## ✅ Verification

After upscaling, verify outputs:

```bash
# Check video resolution and codec
ffprobe -v error -show_entries stream=width,height,codec_name \
  -of default=noprint_wrappers=1:nokey=1 output.mp4

# Check image dimensions
identify output.png

# Check file sizes
ls -lh output*.mp4
```

---

## 🚀 Summary

✅ **Video:** Generate HD, 2K, 4K, 8K from one source
✅ **Images:** Upscale to 2x, 4x, 8x resolutions
✅ **Speed:** Fast processing (0.65-8.71 fps for video, instant for images)
✅ **Quality:** Excellent results using Real-ESRGAN MLX
✅ **Flexibility:** Multiple resolution outputs from single input

**Get started:**
```bash
./upscale_all_resolutions.sh your_video.mp4
# or
./upscale_image_hq.sh your_photo.jpg
```
