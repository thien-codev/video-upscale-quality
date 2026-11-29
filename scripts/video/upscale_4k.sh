#!/bin/bash
# Upscale video to 4K (3840x2160) or 8K
# Usage: ./upscale_4k.sh input.mp4 [output_1080p.mp4] [output_4k.mp4]

set -e

if [ $# -lt 1 ]; then
    echo "Usage: $0 <input_video> [output_1080p.mp4] [output_4k.mp4]"
    echo ""
    echo "Examples:"
    echo "  $0 video.mp4"
    echo "  $0 video.mp4 master_1080p.mp4 delivery_4k.mp4"
    exit 1
fi

INPUT="$1"
OUTPUT_DIR_1080P="upscaled_videos/hd"
OUTPUT_DIR_4K="upscaled_videos/4k"
OUTPUT_1080P="${2:-$OUTPUT_DIR_1080P/${INPUT%.*}_1080p.mp4}"
OUTPUT_4K="${3:-$OUTPUT_DIR_4K/${INPUT%.*}_4k.mp4}"

if [ ! -f "$INPUT" ]; then
    echo "Error: Input file not found: $INPUT"
    exit 1
fi

mkdir -p "$OUTPUT_DIR_1080P" "$OUTPUT_DIR_4K"

echo "🎬 Upscaling to 4K..."
echo "Input:          $INPUT"
echo "1080p Master:   $OUTPUT_1080P"
echo "4K Delivery:    $OUTPUT_4K"
echo ""

python3 ../upscale_video.py "$INPUT" \
    --device mps \
    --tile 256 \
    --denoise-strength 0.5 \
    --crf 18 \
    --preset veryfast \
    --encoder hevc_videotoolbox \
    --bitrate 120M \
    -o "$OUTPUT_1080P" \
    --output-4k "$OUTPUT_4K" \
    -v

echo ""
echo "✅ 4K upscaling complete!"
echo "   1080p Master: $OUTPUT_1080P"
echo "   4K Delivery:  $OUTPUT_4K"
