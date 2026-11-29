#!/bin/bash
# Upscale image to 4x with High Quality settings
# Usage: ./upscale_image_hq.sh input.jpg [output.png]

set -e

if [ $# -lt 1 ]; then
    echo "Usage: $0 <input_image> [output_image]"
    echo ""
    echo "Examples:"
    echo "  $0 photo.jpg"
    echo "  $0 photo.jpg photo_4x_hq.png"
    exit 1
fi

INPUT="$1"
OUTPUT_DIR="upscaled_images/4x"
OUTPUT="${2:-$OUTPUT_DIR/${INPUT%.*}_4x_hq.png}"

mkdir -p "$OUTPUT_DIR"

if [ ! -f "$INPUT" ]; then
    echo "Error: Image not found: $INPUT"
    exit 1
fi

echo "🖼️  Upscaling image (High Quality)..."
echo "Input:  $INPUT"
echo "Output: $OUTPUT"
echo ""

python3 ../upscale_image.py "$INPUT" \
    --tile 512 \
    --denoise-strength 0.3 \
    -o "$OUTPUT"

echo ""
echo "✅ Image upscaling complete: $OUTPUT"
