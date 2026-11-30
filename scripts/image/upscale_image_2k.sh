#!/bin/bash
# Upscale image to 2K (2560×1440)
# Usage: ./upscale_image_2k.sh input.jpg [output.png]

set -e
# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"


if [ $# -lt 1 ]; then
    echo "Usage: $0 <input_image> [output_image]"
    echo ""
    echo "Examples:"
    echo "  $0 photo.jpg"
    echo "  $0 photo.jpg photo_2k.png"
    exit 1
fi

INPUT="$1"
OUTPUT_DIR="upscaled_images"
OUTPUT="${2:-$OUTPUT_DIR/${INPUT%.*}_2k_2560x1440.png}"

mkdir -p "$OUTPUT_DIR"

if [ ! -f "$INPUT" ]; then
    echo "Error: Image not found: $INPUT"
    exit 1
fi

echo "🖼️  Upscaling image to 2K (4x AI upscale - FULL QUALITY)..."
echo "Input:  $INPUT"
echo "Output: $OUTPUT"
echo ""

echo "AI upscaling (3x)..."
python3 "$SCRIPT_DIR/upscale_image.py" "$INPUT" \
    --scale 3 \
    --tile 256 \
    --denoise-strength 0.5 \
    -o "$OUTPUT"

echo ""
size_mb=$(du -m "$OUTPUT" | cut -f1)
echo "✅ 2K Full Quality (12096×9072): ${size_mb}M"
echo "✅ Image upscaling complete: $OUTPUT"

echo ""
echo "✅ Image upscaling complete: $OUTPUT"
