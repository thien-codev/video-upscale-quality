#!/bin/bash
# Upscale video to 2K (2560x1440)
# First upscales to 1080p with AI, then Lanczos to 2K
# Usage: ./upscale_2k.sh input.mp4 [output.mp4]

set -e

if [ $# -lt 1 ]; then
    echo "Usage: $0 <input_video> [output_video]"
    echo ""
    echo "Examples:"
    echo "  $0 video.mp4"
    echo "  $0 video.mp4 my_2k_output.mp4"
    exit 1
fi

INPUT="$1"
OUTPUT_DIR="upscaled_videos/2k"
OUTPUT="${2:-$OUTPUT_DIR/${INPUT%.*}_2k.mp4}"
TEMP_1080P="/tmp/temp_1080p_$$.mp4"

if [ ! -f "$INPUT" ]; then
    echo "Error: Input file not found: $INPUT"
    exit 1
fi

mkdir -p "$OUTPUT_DIR"

echo "🎬 Upscaling to 2K (2560x1440)..."
echo "Input:  $INPUT"
echo "Output: $OUTPUT"
echo ""

# Step 1: Upscale to 1080p with AI
echo "Step 1/2: AI upscaling to 1080p..."
python3 ../upscale_video.py "$INPUT" \
    --device mps \
    --tile 256 \
    --denoise-strength 0.5 \
    --crf 18 \
    --preset veryfast \
    --no-4k \
    -o "$TEMP_1080P" \
    -v

echo ""
echo "Step 2/2: Lanczos upscaling to 2K..."

# Step 2: Upscale to 2K using Lanczos
ffmpeg -i "$TEMP_1080P" \
    -vf "scale=2560:1440:flags=lanczos" \
    -c:v hevc_videotoolbox \
    -b:v 80M \
    -tag:v hvc1 \
    -c:a aac \
    -movflags +faststart \
    -y "$OUTPUT" \
    2>&1 | grep -E "frame=|Duration|muxing"

# Cleanup
rm -f "$TEMP_1080P"

echo ""
echo "✅ 2K upscaling complete: $OUTPUT"
