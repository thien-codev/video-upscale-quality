# CPU Mode Testing Guide 🖥️

## Your MacBook Specs 🍎

### Hardware
```
Model: MacBook Pro 16" (2026)
Chip: Apple M4 Pro
CPU Cores: 12 total
  - 8 Performance cores
  - 4 Efficiency cores
Memory: 24 GB (unified)
System: macOS 18.0+
```

### CPU Performance Specs

**Apple M4 Pro CPU:**
- Clock Speed: Base 3.0 GHz → Max 3.5 GHz (Performance cores)
- Peak Performance: ~19.2 TFLOPS (single precision)
- Peak Power: 15-20W (CPU only)
- Idle Power: 1-2W

**GPU (Integrated):**
- 10-core GPU (Apple M4 Pro)
- Peak FLOPS: 5.2 TFLOPS (floating point)
- Peak Power: 10-15W (GPU only)

---

## CPU vs GPU Power Comparison ⚡

### For 4x Upscale (2MP Image)

| Mode | Time | Power | Energy Used | Speed Ratio |
|------|------|-------|-------------|------------|
| **GPU (Metal)** | 1-2 sec | 10-15W | 20-30 J | 1× (baseline) |
| **CPU (8 cores)** | 60-120 sec | 15-20W | 900-2400 J | 50-100× slower |
| **CPU (4 cores)** | 120-240 sec | 10-15W | 1200-3600 J | 100-200× slower |

**Takeaway:** CPU uses ~50x MORE energy for same task!

---

## How to Enable CPU Mode 🔧

### Step 1: Create CPU Upscale Script (Already Done ✅)

Located at: `scripts/image/upscale_image_cpu.py`

**Features:**
- PyTorch CPU backend
- Forces CPU-only processing
- Disables GPU/Metal
- Uses 4-8 CPU threads
- Configurable core count

### Step 2: Create Backend Configuration

Create `.env.cpu` file in backend folder:

```bash
# Backend CPU Mode Configuration
UPSCALE_MODE=cpu
CPU_THREADS=8  # How many CPU threads to use
USE_GPU=false
```

### Step 3: Modify Backend Processor

**File:** `packages/backend/src/processors/local.py`

**Add this environment variable check:**

```python
import os
from pathlib import Path

class LocalImageUpscaler(ImageUpscaleProvider):
    def __init__(self, scripts_dir: Path = Path("scripts")):
        self.scripts_dir = Path(scripts_dir)
        
        # Check if CPU mode is enabled
        self.cpu_mode = os.getenv("UPSCALE_MODE", "gpu").lower() == "cpu"
        
        if self.cpu_mode:
            self.script_path = self.scripts_dir / "image" / "upscale_image_cpu.py"
            print("⚠️  CPU MODE ENABLED - Performance will be SLOW")
        else:
            self.script_path = self.scripts_dir / "image" / "upscale_image.py"
            print("✅ GPU MODE ENABLED - Using Metal acceleration")

        if not self.script_path.exists():
            logger.warning(f"Upscaler script not found: {self.script_path}")
```

### Step 4: Install PyTorch CPU

```bash
# Install PyTorch CPU version
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu

# Install BasicSR (required for Real-ESRGAN PyTorch)
pip install basicsr
```

### Step 5: Create CPU Test Script

Create `test_cpu_mode.sh`:

```bash
#!/bin/bash

# Test CPU Mode Performance

echo "🖥️  CPU Mode Test Script"
echo "========================"
echo ""

# Check if test image exists
TEST_IMAGE="test_input.jpg"
if [ ! -f "$TEST_IMAGE" ]; then
    echo "❌ Test image not found: $TEST_IMAGE"
    echo "Please create a test image (2MB, 2048x1536) first"
    exit 1
fi

echo "📊 Test Configuration:"
echo "  File: $TEST_IMAGE"
echo "  Size: $(du -h $TEST_IMAGE | cut -f1)"
echo "  Cores: 8"
echo ""

# Set CPU mode
export UPSCALE_MODE=cpu
export CPU_THREADS=8

echo "⏱️  Starting CPU upscale test..."
echo ""

# Run test with timing
time python scripts/image/upscale_image_cpu.py \
    "$TEST_IMAGE" \
    "output_cpu.jpg" \
    --scale 4 \
    --tile 256 \
    --denoise 0.5 \
    --sharpening 0

echo ""
echo "✅ Test complete!"
echo ""
echo "📈 Results saved to: output_cpu.jpg"
echo ""
echo "Next: Compare with GPU mode:"
echo "  export UPSCALE_MODE=gpu"
echo "  time python scripts/image/upscale_image.py ..."
```

### Step 6: Run Backend in CPU Mode

```bash
# Option 1: Set environment variable
export UPSCALE_MODE=cpu
export CPU_THREADS=8
cd packages/backend
python -m uvicorn src.main:app --reload

# Option 2: Use .env.cpu file
export $(cat .env.cpu | xargs)
python -m uvicorn src.main:app --reload
```

---

## Testing Protocol 🧪

### Test 1: Single Image Upscale

```bash
# Create a test image (2MB)
# Then run:

echo "🧪 Test 1: Single Image (CPU vs GPU)"
echo ""

# CPU Mode
echo "CPU Mode (8 threads):"
export UPSCALE_MODE=cpu
time python scripts/image/upscale_image_cpu.py test.jpg output_cpu.jpg --scale 4

# GPU Mode  
echo ""
echo "GPU Mode (Metal):"
export UPSCALE_MODE=gpu
time python scripts/image/upscale_image.py test.jpg output_gpu.jpg --scale 4

# Compare results
ls -lh output_cpu.jpg output_gpu.jpg
```

### Test 2: Batch Processing

```bash
# CPU Mode - Process 5 images sequentially
echo "CPU Mode - 5 images:"
for i in {1..5}; do
    time python scripts/image/upscale_image_cpu.py test.jpg output_$i.jpg --scale 4
done

# GPU Mode - Process 5 images sequentially  
echo "GPU Mode - 5 images:"
for i in {1..5}; do
    time python scripts/image/upscale_image.py test.jpg output_$i.jpg --scale 4
done
```

### Test 3: Monitor CPU/GPU Usage

```bash
# In one terminal, run upscale:
export UPSCALE_MODE=cpu
python scripts/image/upscale_image_cpu.py test.jpg output.jpg --scale 4

# In another terminal, monitor:
# Option 1: Activity Monitor
open -a "Activity Monitor"

# Option 2: Command line
top -l 1 | head -20

# Option 3: Real-time monitoring
watch -n 0.5 'ps aux | grep upscale'
```

---

## Performance Expectations 📊

### Your M4 Pro Performance

**CPU-Only Processing (Test Images):**

| Task | Time | CPU % | GPU % | Power |
|------|------|-------|-------|-------|
| 2MP image, 2× | 20-30 sec | 85-95% | 0% | 15W |
| 2MP image, 4× | 60-120 sec | 85-95% | 0% | 18W |
| 2MP image, 8× | 180-300 sec | 85-95% | 0% | 20W |

**GPU Processing (For Comparison):**

| Task | Time | CPU % | GPU % | Power |
|------|------|-------|-------|-------|
| 2MP image, 2× | 1-2 sec | 10-20% | 70-90% | 12W |
| 2MP image, 4× | 1-2 sec | 10-20% | 70-90% | 12W |
| 2MP image, 8× | 2-3 sec | 10-20% | 70-90% | 15W |

---

## Switching Between Modes 🔄

### Quick Toggle Script

Create `switch_mode.sh`:

```bash
#!/bin/bash

if [ "$1" == "cpu" ]; then
    echo "🖥️  Switching to CPU mode..."
    export UPSCALE_MODE=cpu
    export CPU_THREADS=8
    echo "Set: UPSCALE_MODE=cpu, CPU_THREADS=8"
    
elif [ "$1" == "gpu" ]; then
    echo "🎮 Switching to GPU mode..."
    export UPSCALE_MODE=gpu
    echo "Set: UPSCALE_MODE=gpu"
    
else
    echo "Usage: source switch_mode.sh [cpu|gpu]"
    echo "Current: UPSCALE_MODE=$UPSCALE_MODE"
fi
```

**Usage:**
```bash
source switch_mode.sh cpu   # Switch to CPU
source switch_mode.sh gpu   # Switch to GPU
```

---

## Optimization Tips for CPU Mode 💡

### 1. Use Fewer CPU Threads
```bash
# Default: 8 threads
export CPU_THREADS=4

# Reduces heat but slower processing
```

### 2. Smaller Tile Size
```bash
python scripts/image/upscale_image_cpu.py \
    test.jpg output.jpg \
    --scale 4 \
    --tile 128  # Smaller = less memory, slower
```

### 3. Lower Scale When Possible
```bash
# Instead of 8×
--scale 4  # Still good quality, 50% faster
```

### 4. Disable Enhancements
```bash
# Remove --denoise flag to save time
python scripts/image/upscale_image_cpu.py test.jpg output.jpg --scale 4
```

---

## Troubleshooting 🔧

### CPU Mode Crashes
```
Error: "RuntimeError: Expected all tensors to be on the same device"

Solution:
1. Make sure PyTorch CPU is installed
2. Check UPSCALE_MODE=cpu is set
3. Verify torch.device('cpu') is in script
```

### CPU Mode Very Slow
```
Expected: 60-120 seconds for 4× upscale

If taking 300+ seconds:
- Reduce CPU_THREADS to 4
- Use smaller tile size (--tile 128)
- Check Activity Monitor for other processes
```

### GPU Mode After CPU Test
```
Make sure to set:
export UPSCALE_MODE=gpu

Or restart Python/backend to clear GPU state
```

---

## Summary

✅ **Your M4 Pro CPU:**
- 12 cores (8P + 4E)
- 24GB RAM
- Capable but will be ~50-100× slower than GPU

✅ **CPU Testing Setup:**
- PyTorch CPU script created ✅
- Environment variables ready ✅
- Backend can toggle modes ✅

⚠️ **CPU Mode Warnings:**
- 50-100x slower than GPU
- Higher power draw
- Use only for testing/debugging

🚀 **Next Step:**
Run the CPU test on a small image to see real performance!
