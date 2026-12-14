# Credits System Documentation 💳

## Overview

The credits system tracks resource usage for upscaling jobs. Each upscaling operation costs credits based on file size, scale factor, and enhancements used.

**New users receive:** 30 free credits (enough for 2 upscales of 2MB images at 2x scale)

---

## Credit Calculation Formula 📐

```
Total Credits = (Base + FileSize + Scale + Enhancements) × FileTypeMultiplier
```

### Component Breakdown

#### 1. **Base Cost: 10 credits**
- Covers server processing overhead
- Storage allocation
- Job queue management
- Same for all jobs

#### 2. **File Size Cost: 0.5 credits per MB**
```
FileSize Cost = File Size in MB × 0.5

Examples:
- 1 MB image   = 1 × 0.5 = 0.5 credits
- 2 MB image   = 2 × 0.5 = 1.0 credit
- 50 MB video  = 50 × 0.5 = 25 credits
- 100 MB video = 100 × 0.5 = 50 credits
```

**Why?** Larger files require more GPU memory and processing time

#### 3. **Scale Factor Cost: 2 credits × scale**
```
Scale Cost = Scale × 2

Examples:
- 2× (1080p/HD)   = 2 × 2 = 4 credits
- 3× (2K video)   = 3 × 2 = 6 credits
- 4× (2K/4K)      = 4 × 2 = 8 credits
- 8× (8K)         = 8 × 2 = 16 credits
```

**Why?** Higher scales require exponentially more computation

#### 4. **Enhancement Costs (Optional)**
```
If Enabled:
- Denoising:        +1 credit
- Sharpening:       +1 credit
- Face Enhancement: +2 credits

Total Enhancements = Sum of enabled enhancements
```

**Why?** Each enhancement runs additional AI models

#### 5. **File Type Multiplier**
```
Image:  × 1.0 (baseline)
Video:  × 1.5 (50% more expensive)

Why?
- Video = multiple frames to process
- Video = more complex (scene detection, etc.)
- Video = more GPU memory needed
```

---

## Complete Examples 🧮

### Example 1: Small Image Upscale
```
File: 2 MB JPG image
Scale: 2× (1080p)
Enhancements: None

Calculation:
= Base(10) + FileSize(2×0.5) + Scale(2×2) + Enhancements(0)
= 10 + 1 + 4 + 0
= 15 credits

Image Multiplier: × 1.0
TOTAL = 15 × 1.0 = 15 credits
```

### Example 2: Medium Image with Enhancements
```
File: 5 MB PNG image
Scale: 4× (2K)
Enhancements: Denoising + Sharpening

Calculation:
= Base(10) + FileSize(5×0.5) + Scale(4×2) + Enhancements(1+1)
= 10 + 2.5 + 8 + 2
= 22.5 credits

Image Multiplier: × 1.0
TOTAL = 22.5 × 1.0 = 22.5 credits
```

### Example 3: Large Video Upscale
```
File: 50 MB MP4 video
Scale: 4× (4K)
Enhancements: Face Enhancement

Calculation:
= Base(10) + FileSize(50×0.5) + Scale(4×2) + Enhancements(2)
= 10 + 25 + 8 + 2
= 45 credits

Video Multiplier: × 1.5
TOTAL = 45 × 1.5 = 67.5 credits
```

### Example 4: 8K Upscale (Premium)
```
File: 10 MB image
Scale: 8× (8K)
Enhancements: Denoising + Sharpening + Face Enhancement

Calculation:
= Base(10) + FileSize(10×0.5) + Scale(8×2) + Enhancements(1+1+2)
= 10 + 5 + 16 + 4
= 35 credits

Image Multiplier: × 1.0
TOTAL = 35 × 1.0 = 35 credits
```

---

## Credit Tiers & Usage 📊

### Free Tier (New Users)
```
Starting Credits: 30

Recommended Usage:
- 2× Small images (2MB) ≈ 2 jobs
- OR 1× Medium image (5MB) + 1× Small image = 2 jobs
- OR 1× Video upscale (20MB, 2×) = 1 job
```

### Paid Tiers (Subscriptions)

**Starter Pack**
- Cost: $9/month
- Credits: 100/month
- Best for: Occasional users (2-3 upscales/month)

**Professional Pack**
- Cost: $29/month
- Credits: 500/month
- Best for: Regular users (10-15 upscales/month)

**Enterprise Pack**
- Cost: Custom
- Credits: Unlimited or custom tier
- Best for: Businesses, agencies

---

## Credit Estimation Guide 🧭

### Factors Affecting Cost

| Factor | Cost Impact | Control |
|--------|------------|---------|
| **File Size** | +1 credit per 2MB | Upload smaller files |
| **Scale (2× vs 4×)** | +4 credits | Use lower scale if possible |
| **8K Upscale** | +12 credits vs 4K | Use 4K when possible |
| **Enhancements** | +1-4 credits | Disable if not needed |
| **Video Format** | ×1.5 multiplier | Use images when possible |

### Cost Breakdown by Use Case

**Instagram Post (1080p)**
```
2 MB image, 2× scale, no enhancements
= 15 credits per post
= Can do ~2 posts with free credits
```

**YouTube Thumbnail (4K)**
```
5 MB image, 4× scale, face enhancement
= 25 credits per thumbnail
= Can do ~1 with free credits
```

**Product Photography (Full 8K)**
```
10 MB image, 8× scale, all enhancements
= 35 credits per image
= Requires paid subscription
```

**Video Processing (4K)**
```
100 MB video, 4× scale, face enhancement
= 150 credits per video
= Requires substantial credits
```

---

## How to Check Credit Cost Before Uploading 🔍

### On the Upload Page

1. **Upload your file** (no charges yet)
2. **Select settings:**
   - Scale (2×, 4×, 8×)
   - Denoising (enabled/disabled)
   - Sharpening (enabled/disabled)
   - Face Enhancement (enabled/disabled)

3. **See real-time estimate:**
   ```
   This job will cost: 22.5 credits
   ```

4. **If logged in, see:**
   ```
   Your balance: 50.0 credits ✓ (Green = enough)
   OR
   Your balance: 10.0 credits ✗ (Red = insufficient)
   ```

5. **Click Export** to process

### Cost Estimation Formula (DIY)

If you want to calculate manually:

```python
def estimate_credits(file_size_mb, scale, is_video, denoise, sharpening, face_enhance):
    base = 10
    file_cost = file_size_mb * 0.5
    scale_cost = scale * 2
    enhancements = int(denoise) + int(sharpening) + (2 if face_enhance else 0)
    
    subtotal = base + file_cost + scale_cost + enhancements
    multiplier = 1.5 if is_video else 1.0
    
    return round(subtotal * multiplier, 2)

# Example
credits = estimate_credits(
    file_size_mb=5,
    scale=4,
    is_video=False,
    denoise=True,
    sharpening=False,
    face_enhance=False
)
print(f"Estimated: {credits} credits")  # Output: 22.5
```

---

## Credit Transaction History 📜

### Track Your Usage

**Endpoint:** `GET /jobs/credits/transactions`

**Response:**
```json
{
  "transactions": [
    {
      "id": "abc-123",
      "type": "grant",
      "amount": 30.0,
      "description": "Welcome bonus: Free upscaling credits",
      "created_at": "2026-12-14T10:00:00"
    },
    {
      "id": "def-456",
      "type": "consume",
      "amount": -15.0,
      "description": "Consumed 15 credits for image_upscale",
      "created_at": "2026-12-14T10:30:00"
    },
    {
      "id": "ghi-789",
      "type": "refund",
      "amount": 15.0,
      "description": "Refunded 15 credits due to job failure",
      "created_at": "2026-12-14T10:45:00"
    }
  ],
  "total": 3
}
```

**Transaction Types:**
- `grant` - Credits received (welcome bonus, purchases)
- `reserve` - Credits held for pending job
- `consume` - Credits used (job completed)
- `refund` - Credits returned (job failed)

---

## Credit Refund Policy 🔄

### When You Get Refunded

✅ **Job Failed:** Full refund of reserved credits
✅ **Network Error:** Full refund of reserved credits
✅ **System Error:** Full refund of reserved credits

❌ **User Canceled:** Refund given (but slower)
❌ **Job Completed:** No refund (credits consumed)

---

## Tips to Optimize Credits 💡

### 1. Use Appropriate Scale
```
❌ Bad: 8×upscale for small social media images
✅ Good: 2× for social, 4× for print, 8× for special projects
```

### 2. Compress Before Uploading
```
❌ Bad: 50MB image file = 25 credits just for file size
✅ Good: Compress to 10MB = 5 credits
```

### 3. Disable Unnecessary Enhancements
```
❌ Bad: Enable all enhancements = +4 credits
✅ Good: Only enable what you need = +1-2 credits
```

### 4. Use Images Over Videos
```
❌ Bad: 10MB video = 15 credits base × 1.5 = 22.5 credits
✅ Good: 10MB image = 15 credits × 1.0 = 15 credits
```

### 5. Batch Similar Jobs
```
❌ Bad: Upscale 10 different videos = 150+ credits
✅ Good: Upscale 1 template, duplicate locally = 15 credits
```

---

## FAQ ❓

**Q: What if I run out of credits?**
A: You can't process jobs. Upgrade to paid plan or wait for monthly renewal.

**Q: Can I get a refund for credits?**
A: Only automatic refunds for failed jobs. No manual refunds.

**Q: Do credits expire?**
A: Subscription credits expire monthly. Purchased credits don't expire.

**Q: Can I share credits with others?**
A: No, credits are per-account only.

**Q: How do I get more credits?**
A: Purchase a subscription plan or buy credit packages.

---

## API Reference 🔌

### Estimate Credits Before Uploading
```
POST /jobs/credits/estimate

Parameters:
- file_size_mb: float (required)
- scale: int (2, 3, 4, 8)
- file_type: string ("image" or "video")
- denoise: int (0-100, 0=disabled)
- sharpening: int (0-100, 0=disabled)
- face_enhance: bool

Response:
{
  "credits_required": 22.5,
  "breakdown": [
    {"item": "Base cost", "credits": 10.0},
    {"item": "File size (5MB × 0.5)", "credits": 2.5},
    {"item": "Upscaling (4x × 2)", "credits": 8.0},
    {"item": "Denoising", "credits": 1.0},
    ...
  ]
}
```

### Get Your Credit Balance
```
GET /jobs/credits/wallet

Response:
{
  "subscription_credits": 50.0,
  "purchased_credits": 20.0,
  "total_credits": 70.0
}
```

### Get Transaction History
```
GET /jobs/credits/transactions?limit=50&offset=0

Response: [See above]
```

---

## Summary

| Item | Cost |
|------|------|
| Base | 10 credits |
| Per MB | 0.5 credits |
| Per scale point | 2 credits |
| Denoising | 1 credit |
| Sharpening | 1 credit |
| Face enhance | 2 credits |
| Video multiplier | ×1.5 |
| **Free tier** | 30 credits |
| **Starter plan** | 100/month |
| **Pro plan** | 500/month |
