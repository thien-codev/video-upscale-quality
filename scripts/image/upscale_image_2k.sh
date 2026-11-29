#!/bin/bash
# Upscale image to 2K (2560×1440)
# Usage: ./upscale_image_2k.sh input.jpg [output.png]

set -e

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

echo "🖼️  Upscaling image to 2K (max 2560×1440, aspect ratio preserved)..."
echo "Input:  $INPUT"
echo "Output: $OUTPUT"
echo ""

# Step 1: AI upscale to 4x
echo "Step 1/2: AI upscaling (4x)..."
TEMP_4X="/tmp/temp_4x_$$.png"
python3 ../upscale_image.py "$INPUT" \
    --tile 256 \
    --denoise-strength 0.5 \
    -o "$TEMP_4X"

# Step 2: Scale to 2K using Lanczos
echo ""
echo "Step 2/2: Scaling to 2K (2560×1440)..."
python3 << 'PYTHON_SCRIPT'
from PIL import Image
import sys

temp_path = sys.argv[1]
output_path = sys.argv[2]

img = Image.open(temp_path)
# Calculate new size maintaining aspect ratio, fit within 2560×1440
img.thumbnail((2560, 1440), Image.Resampling.LANCZOS)
img.save(output_path, quality=95)

size_mb = __import__('os').path.getsize(output_path) / 1024 / 1024
print(f"✅ 2K ({img.size[0]}×{img.size[1]}): {size_mb:.1f} MB")
PYTHON_SCRIPT $TEMP_4X "$OUTPUT"

# Cleanup
rm -f "$TEMP_4X"

echo ""
echo "✅ Image upscaling complete: $OUTPUT"
