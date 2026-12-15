# Output Size Reference Guide

## Purpose
Quick reference to verify if upscaling is working correctly by checking output dimensions and file sizes.

---

## Test Image Specifications

**Original Test Image:**
- Filename: `test_image.jpg`
- File Size: **553 KB**
- Dimensions: **1024 × 768 pixels**
- Aspect Ratio: 4:3
- Format: JPEG

---

## Expected Outputs by Scale

### 🟢 2x Upscaling (HD)
**Selected:** 2x  
**Authentication:** Not required (Free tier)

| Metric | Value |
|--------|-------|
| **Input File Size** | **553 KB** |
| **Input Dimensions** | 1024 × 768 px |
| **Output Dimensions** | **2048 × 1536 px** |
| **Pixel Increase** | 4x (2×2) |
| **Expected Output File Size** | **2.0 - 3.5 MB** |
| **Size Ratio (Output ÷ Input)** | **3.6 - 6.3x** |
| **Processing Time** | ~2-5 seconds (GPU) / ~60-120 sec (CPU) |

**✅ Correct if:**
- Output: 2048 × 1536
- File size: 2-3.5 MB
- Size ratio: ~4-6x original

**❌ Bug (2x→4x) if:**
- Output: 4096 × 3072 (this is 4x!)
- File size: 8+ MB
- Size ratio: 15+ MB (27x)

---

### 🟠 3x Upscaling (2K - Video Only)
**Selected:** 3x  
**Authentication:** Not required (Free tier)  
**File Type:** Video only

| Metric | Value |
|--------|-------|
| **Input File Size** | **553 KB** |
| **Input Dimensions** | 1024 × 768 px |
| **Output Dimensions** | **3072 × 2304 px** |
| **Pixel Increase** | 9x (3×3) |
| **Expected Output File Size** | **4.0 - 6.0 MB** |
| **Size Ratio (Output ÷ Input)** | **7 - 10x** |
| **Processing Time** | ~30-60 seconds (GPU) / ~90-150 sec (CPU) |

**✅ Correct if:**
- Output: 3072 × 2304
- File size: 4-6 MB

---

### 🔵 4x Upscaling (2K/4K)
**Selected:** 4x  
**Authentication:** **REQUIRED** (Pro tier)

| Metric | Value |
|--------|-------|
| **Input File Size** | **553 KB** |
| **Input Dimensions** | 1024 × 768 px |
| **Output Dimensions** | **4096 × 3072 px** |
| **Pixel Increase** | 16x (4×4) |
| **Expected Output File Size** | **8.0 - 10.0 MB** |
| **Size Ratio (Output ÷ Input)** | **14 - 16x** |
| **Processing Time** | ~1-2 seconds (GPU) / ~120-180 sec (CPU) |

**✅ Correct if:**
- Output: 4096 × 3072
- File size: 8-10 MB
- Size ratio: 14-16x

---

### 🔴 8x Upscaling (8K)
**Selected:** 8x  
**Authentication:** **REQUIRED** (Pro tier)  
**File Type:** Image only

| Metric | Value |
|--------|-------|
| **Input File Size** | **553 KB** |
| **Input Dimensions** | 1024 × 768 px |
| **Output Dimensions** | **8192 × 6144 px** |
| **Pixel Increase** | 64x (8×8) |
| **Expected Output File Size** | **30.0 - 45.0 MB** |
| **Size Ratio (Output ÷ Input)** | **54 - 64x** |
| **Processing Time** | ~2-4 seconds (GPU) / ~180-300 sec (CPU) |

**✅ Correct if:**
- Output: 8192 × 6144
- File size: 30-45 MB
- Size ratio: 54-64x

---

## 🚨 Bug Detection Guide

### Case 1: Selected 2x but got 4x (THE BUG!)
```
❌ BUGGY OUTPUT:
- Selected: 2x
- Expected: 2048 × 1536 (from 1024 × 768)
- Got: 4096 × 3072 ← This is 4x, not 2x!
- File size: 15 MB ← Should be 2-3 MB
```

**How to detect:**
1. Select **2x** in UI
2. Check output dimensions shown
3. If output is **4096 × 3072**, the bug is confirmed ❌
4. If file size is **15 MB**, the bug is confirmed ❌

---

### Case 2: Correct 2x Output
```
✅ CORRECT OUTPUT:
- Selected: 2x
- Expected: 2048 × 1536
- Got: 2048 × 1536 ✓
- File size: 2-3 MB ✓
```

---

## Quick Reference Table

| Scale | Input Dims | Input Size | Output Dims | Output Size | Size Ratio | Bug Size |
|-------|-----------|-----------|-----------|-----------|-----------|----------|
| **2x** | 1024×768 | **553 KB** | **2048×1536** | **2-3.5 MB** | **3.6-6.3x** | 15 MB (27x) ❌ |
| **3x** | 1024×768 | **553 KB** | **3072×2304** | **4-6 MB** | **7-10x** | - |
| **4x** | 1024×768 | **553 KB** | **4096×3072** | **8-10 MB** | **14-16x** | - |
| **8x** | 1024×768 | **553 KB** | **8192×6144** | **30-45 MB** | **54-64x** | - |

---

## 📊 Pixel Count Verification

Use this to verify the upscaling factor:

```
Actual Scale = Output Width ÷ Input Width

If you got:
- Output Width = 2048 → Scale = 2048 ÷ 1024 = 2.0 ✅
- Output Width = 4096 → Scale = 4096 ÷ 1024 = 4.0 ❌ (should be 2!)
- Output Width = 3072 → Scale = 3072 ÷ 1024 = 3.0 ✅
- Output Width = 8192 → Scale = 8192 ÷ 1024 = 8.0 ✅
```

---

## 📈 File Size Estimation Formula

```
Approximate File Size = Original Size × Pixel Increase × Compression Factor

Where:
- Pixel Increase = Scale²
- Compression Factor = 0.8-1.0 (depends on image content)

Examples:
- 2x: 553 KB × 4 × 0.9 ≈ 2.0 MB
- 4x: 553 KB × 16 × 0.9 ≈ 8.0 MB
- 8x: 553 KB × 64 × 0.9 ≈ 32 MB
```

---

## ✅ Checklist: Verify Your Output

- [ ] Check output dimensions match expected
- [ ] Calculate scale: `Output Width ÷ Input Width`
- [ ] Verify file size is in expected range
- [ ] Compare file size ratio: `Output Size ÷ Input Size`
- [ ] If ratio > 10 for 2x scale, it's the **2x→4x bug** 🐛

---

## Debug Commands

```bash
# Check image dimensions using ImageMagick
identify output_image.jpg

# Check file size in MB
ls -lh output_image.jpg

# Calculate scale factor
# Output Width ÷ Input Width = Actual Scale
```

---

## Real Example: Bug Detection

**Your Situation:**
```
Original: 553 KB
Output: 15 MB
Size ratio: 15,000 KB ÷ 553 KB = 27x

For 2x upscaling: Expected 4-6x
For 4x upscaling: Expected 14-16x

27x ratio indicates: 4x upscaling was done (not 2x)! ❌
```

**Conclusion:** The **2x→4x bug is confirmed!** 🐛

---

## Notes

- File sizes are approximate and depend on:
  - Image content (more detail = larger file)
  - Compression quality (95% quality used by default)
  - Output format (PNG > JPEG size)
  
- Processing times are estimates for:
  - GPU: Apple Silicon (MLX) or CUDA-based
  - CPU: Intel/AMD multi-core with PyTorch
  
- All calculations based on **1024×768 test image (553 KB)**
  - Your actual outputs will vary based on input resolution

---

**Last Updated:** 2026-12-15  
**Used for:** Debugging 2x→4x upscaling bug
