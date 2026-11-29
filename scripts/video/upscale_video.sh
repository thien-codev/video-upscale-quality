#!/bin/bash
# Upscale video to HD (1080p)
# Usage: ./upscale_hd.sh input.mp4 [output.mp4]

set -e

if [ $# -lt 1 ]; then
    echo "Usage: $0 <input_video> [output_video]"
    echo ""
    echo "Examples:"
    echo "  $0 video.mp4"
    echo "  $0 video.mp4 my_hd_output.mp4"
    exit 1
fi

INPUT="$1"
OUTPUT_DIR="upscaled_videos"
OUTPUT="${2:-$OUTPUT_DIR/${INPUT%.*}_upscaled.mp4}"

if [ ! -f "$INPUT" ]; then
    echo "Error: Input file not found: $INPUT"
    exit 1
fi

mkdir -p "$OUTPUT_DIR"

echo "🎬 Upscaling to HD (1080p)..."
echo "Input:  $INPUT"
echo "Output: $OUTPUT"
echo ""

python3 ../upscale_video.py "$INPUT" \
    --device mps \
    --tile 256 \
    --denoise-strength 0.5 \
    --crf 18 \
    --preset veryfast \
    --encoder hevc_videotoolbox \
    --bitrate 100M \
    --no-4k \
    -o "$OUTPUT" \
    -v

echo ""
echo "✅ HD upscaling complete: $OUTPUT"
