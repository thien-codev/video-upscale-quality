#!/bin/bash
# Generate all resolution outputs: HD, 2K, 4K, 8K from one video
# Usage: ./upscale_all_resolutions.sh input.mp4 [output_prefix]

set -e

if [ $# -lt 1 ]; then
    echo "Usage: $0 <input_video> [output_prefix]"
    echo ""
    echo "Generates 4 output files:"
    echo "  - HD (1920×1080)"
    echo "  - 2K (2560×1440)"
    echo "  - 4K (3840×2160)"
    echo "  - 8K (7680×4320)"
    echo ""
    echo "Examples:"
    echo "  $0 video.mp4"
    echo "  $0 video.mp4 my_video"
    exit 1
fi

INPUT="$1"
PREFIX="${2:-${INPUT%.*}}"

if [ ! -f "$INPUT" ]; then
    echo "Error: Input file not found: $INPUT"
    exit 1
fi

# Create folder structure
mkdir -p upscaled_videos/{hd,2k,4k,8k}

echo "🎬 Multi-Resolution Upscaling Pipeline"
echo "Input: $INPUT"
echo "Output prefix: $PREFIX"
echo ""

# Step 1: Create 1080p master (AI upscaling)
echo "════════════════════════════════════════"
echo "STEP 1/4: Creating 1080p Master (AI)"
echo "════════════════════════════════════════"
MASTER_1080P="upscaled_videos/hd/${PREFIX}_master_1080p.mp4"
python3 ../upscale_video.py "$INPUT" \
    --device mps \
    --tile 256 \
    --denoise-strength 0.5 \
    --crf 18 \
    --preset veryfast \
    --no-4k \
    -o "$MASTER_1080P" \
    -v

# Step 2: Create HD (1080p) - Alias to master
echo ""
echo "════════════════════════════════════════"
echo "STEP 2/4: Creating HD Output"
echo "════════════════════════════════════════"
HD_OUTPUT="upscaled_videos/hd/${PREFIX}_hd_1080p.mp4"
cp "$MASTER_1080P" "$HD_OUTPUT"
echo "✅ HD (1920×1080): $HD_OUTPUT"

# Step 3: Create 2K output (Lanczos from 1080p)
echo ""
echo "════════════════════════════════════════"
echo "STEP 3/4: Creating 2K Output"
echo "════════════════════════════════════════"
OUTPUT_2K="upscaled_videos/2k/${PREFIX}_2k_2560x1440.mp4"
echo "Upscaling 1080p → 2K (Lanczos)..."
ffmpeg -i "$MASTER_1080P" \
    -vf "scale=2560:1440:flags=lanczos" \
    -c:v hevc_videotoolbox \
    -b:v 80M \
    -tag:v hvc1 \
    -c:a aac \
    -movflags +faststart \
    -y "$OUTPUT_2K" \
    2>&1 | grep -E "frame=|muxing"
echo "✅ 2K (2560×1440): $OUTPUT_2K"

# Step 4: Create 4K output (Lanczos from 1080p)
echo ""
echo "════════════════════════════════════════"
echo "STEP 4/4: Creating 4K & 8K Outputs"
echo "════════════════════════════════════════"
OUTPUT_4K="upscaled_videos/4k/${PREFIX}_4k_3840x2160.mp4"
OUTPUT_8K="upscaled_videos/8k/${PREFIX}_8k_7680x4320.mp4"

echo "Upscaling 1080p → 4K (Lanczos)..."
ffmpeg -i "$MASTER_1080P" \
    -vf "scale=3840:2160:flags=lanczos" \
    -c:v hevc_videotoolbox \
    -b:v 100M \
    -tag:v hvc1 \
    -c:a aac \
    -movflags +faststart \
    -y "$OUTPUT_4K" \
    2>&1 | grep -E "frame=|muxing"
echo "✅ 4K (3840×2160): $OUTPUT_4K"

echo "Upscaling 1080p → 8K (Lanczos)..."
ffmpeg -i "$MASTER_1080P" \
    -vf "scale=7680:4320:flags=lanczos" \
    -c:v hevc_videotoolbox \
    -b:v 120M \
    -tag:v hvc1 \
    -c:a aac \
    -movflags +faststart \
    -y "$OUTPUT_8K" \
    2>&1 | grep -E "frame=|muxing"
echo "✅ 8K (7680×4320): $OUTPUT_8K"

# Summary
echo ""
echo "════════════════════════════════════════"
echo "✅ ALL RESOLUTIONS COMPLETE!"
echo "════════════════════════════════════════"
echo ""
echo "📁 Output Folder Structure:"
echo "upscaled_videos/"
echo "  ├── hd/   → $HD_OUTPUT"
echo "  ├── 2k/   → $OUTPUT_2K"
echo "  ├── 4k/   → $OUTPUT_4K"
echo "  └── 8k/   → $OUTPUT_8K"
echo ""
echo "File Sizes:"
ls -lh upscaled_videos/{hd,2k,4k,8k}/${PREFIX}* 2>/dev/null | awk '{print "  " $9 " → " $5}'
