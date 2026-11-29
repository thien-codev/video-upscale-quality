#!/bin/bash
# Generate all resolution outputs: HD, 2K, 4K from one image
# Usage: ./upscale_image_all_resolutions.sh input.jpg [output_prefix]

set -e

if [ $# -lt 1 ]; then
    echo "Usage: $0 <input_image> [output_prefix]"
    echo ""
    echo "Generates 3 output files:"
    echo "  - HD (1920×1080)"
    echo "  - 2K (2560×1440)"
    echo "  - 4K (3840×2160)"
    echo ""
    echo "Examples:"
    echo "  $0 photo.jpg"
    echo "  $0 photo.jpg my_photo"
    exit 1
fi

INPUT="$1"
PREFIX="${2:-${INPUT%.*}}"

if [ ! -f "$INPUT" ]; then
    echo "Error: Image not found: $INPUT"
    exit 1
fi

# Create folder structure
mkdir -p upscaled_images/{hd,2k,4k}

echo "🖼️  Multi-Resolution Image Upscaling Pipeline"
echo "Input: $INPUT"
echo "Output prefix: $PREFIX"
echo ""

# Step 1: Create 4x master (AI upscaling)
echo "════════════════════════════════════════"
echo "STEP 1/4: Creating 4x Master (AI)"
echo "════════════════════════════════════════"
MASTER_4X="/tmp/temp_4x_$$.png"
python3 ../upscale_image.py "$INPUT" \
    --tile 256 \
    --denoise-strength 0.5 \
    -o "$MASTER_4X"

echo ""

# Step 2: Scale to HD
echo "════════════════════════════════════════"
echo "STEP 2/4: Creating HD (1920×1080)"
echo "════════════════════════════════════════"
OUTPUT_HD="upscaled_images/hd/${PREFIX}_hd_1920x1080.png"
python3 << 'PYTHON_SCRIPT'
from PIL import Image
import sys

master_path = sys.argv[1]
output_path = sys.argv[2]

img = Image.open(master_path)
img_hd = img.resize((1920, 1080), Image.Resampling.LANCZOS)
img_hd.save(output_path, quality=95)

size_mb = __import__('os').path.getsize(output_path) / 1024 / 1024
print(f"✅ HD (1920×1080): {size_mb:.1f} MB")
PYTHON_SCRIPT $MASTER_4X "$OUTPUT_HD"

echo ""

# Step 3: Scale to 2K
echo "════════════════════════════════════════"
echo "STEP 3/4: Creating 2K (2560×1440)"
echo "════════════════════════════════════════"
OUTPUT_2K="upscaled_images/2k/${PREFIX}_2k_2560x1440.png"
python3 << 'PYTHON_SCRIPT'
from PIL import Image
import sys

master_path = sys.argv[1]
output_path = sys.argv[2]

img = Image.open(master_path)
img_2k = img.resize((2560, 1440), Image.Resampling.LANCZOS)
img_2k.save(output_path, quality=95)

size_mb = __import__('os').path.getsize(output_path) / 1024 / 1024
print(f"✅ 2K (2560×1440): {size_mb:.1f} MB")
PYTHON_SCRIPT $MASTER_4X "$OUTPUT_2K"

echo ""

# Step 4: Scale to 4K
echo "════════════════════════════════════════"
echo "STEP 4/4: Creating 4K (3840×2160)"
echo "════════════════════════════════════════"
OUTPUT_4K="upscaled_images/4k/${PREFIX}_4k_3840x2160.png"
python3 << 'PYTHON_SCRIPT'
from PIL import Image
import sys

master_path = sys.argv[1]
output_path = sys.argv[2]

img = Image.open(master_path)
img_4k = img.resize((3840, 2160), Image.Resampling.LANCZOS)
img_4k.save(output_path, quality=95)

size_mb = __import__('os').path.getsize(output_path) / 1024 / 1024
print(f"✅ 4K (3840×2160): {size_mb:.1f} MB")
PYTHON_SCRIPT $MASTER_4X "$OUTPUT_4K"

# Cleanup
rm -f "$MASTER_4X"

# Summary
echo ""
echo "════════════════════════════════════════"
echo "✅ ALL RESOLUTIONS COMPLETE!"
echo "════════════════════════════════════════"
echo ""
echo "📁 Output Folder Structure:"
echo "upscaled_images/"
echo "  ├── hd/   → $OUTPUT_HD"
echo "  ├── 2k/   → $OUTPUT_2K"
echo "  └── 4k/   → $OUTPUT_4K"
echo ""
echo "File Sizes:"
ls -lh upscaled_images/{hd,2k,4k}/${PREFIX}* 2>/dev/null | awk '{print "  " $9 " → " $5}'
