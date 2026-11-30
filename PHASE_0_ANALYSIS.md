# Phase 0: Repository Inspection & Architecture Design

**Date:** 2026-11-30  
**Status:** Complete Analysis Ready for Implementation  
**Next Step:** Phase 1 - Application Foundation

---

## 1. Existing Project Overview

### Current Technology Stack

**Language & Runtime:**
- Python 3.9+
- Local-first, privacy-focused processing
- No cloud dependencies

**AI Models:**
- Real-ESRGAN (GPU-accelerated) via MLX on Apple Silicon
- FSRCNN (CPU fallback via OpenCV)

**Video Processing:**
- FFmpeg for frame extraction, encoding, audio handling
- Maintains frame rate, frame count, audio sync
- Preserves orientation and aspect ratio handling

**Image Processing:**
- Pillow for image loading/saving
- Real-ESRGAN MLX for 2x/3x/4x upscaling
- Real-ESRGAN General-x4v3 model

**Current Project Size:**
- Video upscaler: 566 lines
- Image upscaler: 106 lines
- Multiple shell wrappers for different resolution targets
- Working weights file: `RealESRGAN_x4plus.pth` (64MB)

---

## 2. Current Image Processing Capabilities

### Input Supported Formats
- JPEG / JPG
- PNG
- WebP
- BMP
- Other formats PIL supports

### Processing Features

**Upscaling:**
- 2x upscaling
- 3x upscaling  
- 4x upscaling

**Configuration:**
- Tile size: 256 (default, tunable)
- Denoise strength: 0.5 (default, 0.0-1.0 range)
- Model: Real-ESRGAN General-x4v3 (via MLX)

**Output:**
- PNG format with 95% quality
- Preserves color space
- Accurate resolution output

### Processing Pipeline

```python
# Input: PIL Image
img = Image.open(input_path)
img = img.convert("RGB")

# Upscale using MLX
upsampler = make_upsampler("realesr-general-x4v3", denoise_strength=0.5, tile=256)
img_array = np.array(img)
upscaled_array, _ = upsampler.enhance(img_array)

# Output: PIL Image
upscaled_img = Image.fromarray(upscaled_array)
upscaled_img.save(output_path, quality=95)
```

### Key Characteristics
- ✅ Fast inference on Apple Silicon
- ✅ Configurable denoise strength
- ✅ Tiling support for large images
- ✅ No GPU required (optional acceleration)

---

## 3. Current Video Processing Capabilities

### Input Supported Formats
- MP4, MOV, MKV, WebM
- Supports various codecs (H.264, H.265, etc.)
- Handles anamorphic sources (non-square pixel aspect ratios)

### Processing Features

**Upscaling:**
- AI upscaling to 1080p (master file)
- Lanczos-based upscaling to 4K (delivery file)
- 1x, 2x, 3x, 4x upscaling factors (configurable)

**Configuration:**
- Device selection: auto, cuda, mps, cpu
- Upscaler: Real-ESRGAN MLX (GPU) or FSRCNN (CPU)
- Tile size: 256 (default)
- Denoise strength: 0.5 (default)
- x264 quality: CRF 18 (default)
- Encoding preset: medium (default)

**Output:**
- H.264 codec
- yuv420p color space
- Original audio preserved bit-for-bit
- Original frame rate preserved
- Original audio track copied

**Aspect Ratio Handling:**
- Automatic 4:3 → 16:9 pillarboxing
- Letterboxing for ultra-wide sources
- DVD/anamorphic sources displayed correctly
- Smart padding (no stretching/cropping)

### Processing Pipeline

```
1. Probe video (get metadata: resolution, fps, duration, audio)
2. For each frame:
   - Decode from FFmpeg pipe (RGB format)
   - Upscale frame using Real-ESRGAN MLX (4x)
   - Fit to output resolution (1080p) with padding
   - Encode to H.264 and pipe to FFmpeg
3. Copy audio track (bit-perfect)
4. Output: 1080p master file + optional 4K Lanczos upscale
```

### Key Characteristics
- ✅ Maintains audio/video sync
- ✅ Preserves exact frame rate and count
- ✅ Handles complex aspect ratios
- ✅ 4x AI upscaling for video frames
- ✅ Falls back to CPU (FSRCNN) if GPU unavailable

---

## 4. How to Invoke Processing Engines

### Command-Line Interfaces

**Image Upscaling:**
```bash
# Basic usage
python scripts/image/upscale_image.py input.jpg -o output.jpg --scale 4

# With options
python scripts/image/upscale_image.py input.jpg \
  -o output.jpg \
  --scale 4 \
  --denoise-strength 0.5 \
  --tile 256
```

**Video Upscaling:**
```bash
# Basic usage (1080p + 4K)
python scripts/video/upscale_video.py input.mp4

# 1080p only
python scripts/video/upscale_video.py input.mp4 --no-4k

# 4K only (from existing 1080p)
python scripts/video/upscale_video.py master.mp4 --only-4k -o 4k.mp4

# CPU-only (FSRCNN)
python scripts/video/upscale_video.py input.mp4 --device cpu

# Custom encoding
python scripts/video/upscale_video.py input.mp4 --crf 20 --preset slow
```

### Python API (Proposed)

For the web application, we'll wrap these scripts into a **Provider abstraction**:

```python
# Backend will call processors like this:
upscaler = ImageUpscalerProvider()
result = upscaler.upscale(
    input_path="source.jpg",
    output_path="output.jpg",
    scale=4,
    denoise_strength=0.5
)

# Video upscaler
video_upscaler = VideoUpscalerProvider()
result = video_upscaler.upscale(
    input_path="source.mp4",
    output_1080p="master_1080p.mp4",
    output_4k="delivery_4k.mp4",
    denoise_strength=0.5
)
```

---

## 5. Architecture Proposal

### Monorepo Structure (Updated)

```
upscale-system/                    # Main monorepo
├── packages/
│   ├── backend/                   # Python FastAPI backend
│   │   ├── src/
│   │   │   ├── config/
│   │   │   ├── routes/
│   │   │   ├── controllers/
│   │   │   ├── services/
│   │   │   │   ├── auth_service.py
│   │   │   │   ├── upload_service.py
│   │   │   │   ├── job_service.py
│   │   │   │   ├── billing_service.py
│   │   │   │   └── orchestration_service.py
│   │   │   ├── processors/            # ← NEW: AI processor providers
│   │   │   │   ├── base.py
│   │   │   │   ├── local/
│   │   │   │   │   ├── image_upscaler.py
│   │   │   │   │   └── video_upscaler.py
│   │   │   │   └── cloud/ (future)
│   │   │   ├── models/
│   │   │   ├── db/
│   │   │   └── workers/             # ← NEW: Celery/RQ workers
│   │   │       ├── image_jobs.py
│   │   │       └── video_jobs.py
│   │   └── Dockerfile
│   ├── frontend/                   # Next.js React frontend
│   │   ├── app/
│   │   ├── components/
│   │   └── Dockerfile
│   └── worker/                     # ← NEW: Python background worker
│       ├── tasks/
│       ├── handlers/
│       └── Dockerfile
├── scripts/                        # ← EXISTING: Keep as-is
│   ├── image/
│   │   ├── upscale_image.py        # ← Reuse this
│   │   └── ...
│   └── video/
│       ├── upscale_video.py        # ← Reuse this
│       └── ...
├── docker-compose.yml
├── requirements.txt (root)
├── SYSTEM_DESIGN.md                # (Already created)
├── MONOREPO_README.md
└── PHASE_0_ANALYSIS.md             # ← This document
```

### Integration Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     WEB FRONTEND (Next.js)                       │
├─────────────────────────────────────────────────────────────────┤
│                          API Gateway                             │
├─────────────────────────────────────────────────────────────────┤
│                   BACKEND API (FastAPI)                          │
│  ┌────────────┬────────────┬────────────┬──────────────┐        │
│  │   Auth     │  Upload    │   Jobs     │   Billing    │        │
│  │  Service   │  Service   │  Service   │   Service    │        │
│  └────────────┴────────────┴────────────┴──────────────┘        │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Orchestration Service (Job Routing & Provider Selection) │   │
│  └──────────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────────┤
│                      JOB QUEUE (Redis)                           │
├─────────────────────────────────────────────────────────────────┤
│                   BACKGROUND WORKERS (Python)                    │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Processor Abstraction Layer                             │   │
│  │  ┌────────────────────────────────────────────────────┐  │   │
│  │  │  Image Upscaler Provider                           │  │   │
│  │  │    └─→ Real-ESRGAN MLX (CPU/GPU)                   │  │   │
│  │  │  Video Upscaler Provider                           │  │   │
│  │  │    └─→ Real-ESRGAN MLX (CPU/GPU)                   │  │   │
│  │  │  Future: Cloud GPU Provider                        │  │   │
│  │  │    └─→ Lambda/Modal/Replicate API                  │  │   │
│  │  └────────────────────────────────────────────────────┘  │   │
│  └──────────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────────┤
│                   STORAGE LAYER                                  │
│  ┌───────────────┬──────────────┬──────────────┬────────────┐   │
│  │  PostgreSQL   │  Local FS /  │  Redis Cache │  S3        │   │
│  │  (Metadata)   │  S3 Storage  │  (Sessions)  │  (Prod)    │   │
│  └───────────────┴──────────────┴──────────────┴────────────┘   │
└─────────────────────────────────────────────────────────────────┘

REUSED COMPONENTS:
- scripts/image/upscale_image.py      → Wrapped by ImageUpscalerProvider
- scripts/video/upscale_video.py      → Wrapped by VideoUpscalerProvider
- RealESRGAN_x4plus.pth               → Model weights for inference
```

---

## 6. Database Schema

### Core Entities

```sql
-- Users
CREATE TABLE users (
  id UUID PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  username VARCHAR(255) UNIQUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Media Assets (uploaded files)
CREATE TABLE media_assets (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  filename VARCHAR(255) NOT NULL,
  file_type VARCHAR(50), -- 'image' or 'video'
  original_format VARCHAR(50), -- jpg, png, mp4, mov, etc.
  file_size BIGINT,
  width INTEGER,
  height INTEGER,
  duration_seconds FLOAT, -- for videos
  s3_key TEXT UNIQUE NOT NULL, -- storage path
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_user_id (user_id),
  INDEX idx_created_at (created_at)
);

-- Processing Jobs
CREATE TABLE processing_jobs (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  media_asset_id UUID REFERENCES media_assets(id),
  job_type VARCHAR(50), -- 'image_upscale', 'video_upscale'
  status VARCHAR(50), -- 'pending', 'queued', 'processing', 'completed', 'failed'
  
  -- Configuration
  config JSONB, -- {'scale': 4, 'denoise_strength': 0.5, ...}
  selected_enhancements JSONB, -- {'denoise': true, 'face_enhance': false, ...}
  
  -- Processing
  processing_provider VARCHAR(50), -- 'local_gpu', 'local_cpu', 'cloud_lambda'
  worker_id VARCHAR(255), -- which worker executed this
  
  -- Results
  output_media_id UUID REFERENCES media_assets(id),
  output_format VARCHAR(50), -- png, jpg, mp4, etc.
  
  -- Credits & Billing
  credits_reserved DECIMAL(10,2),
  credits_consumed DECIMAL(10,2),
  
  -- Timestamps & Progress
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  started_at TIMESTAMP,
  completed_at TIMESTAMP,
  processing_time_seconds FLOAT,
  progress_percentage INT DEFAULT 0,
  estimated_remaining_seconds INT,
  
  -- Error Handling
  error_message TEXT,
  retry_count INT DEFAULT 0,
  
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_user_id (user_id),
  INDEX idx_status (status),
  INDEX idx_created_at (created_at)
);

-- Processing Job Events (for real-time updates)
CREATE TABLE job_events (
  id UUID PRIMARY KEY,
  job_id UUID REFERENCES processing_jobs(id) ON DELETE CASCADE,
  event_type VARCHAR(50), -- 'started', 'progress', 'completed', 'failed'
  progress_percentage INT,
  message TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_job_id (job_id),
  INDEX idx_created_at (created_at)
);

-- Subscriptions
CREATE TABLE subscriptions (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  plan_id VARCHAR(50), -- 'free', 'pro', 'studio'
  status VARCHAR(50), -- 'active', 'cancelled', 'expired'
  billing_cycle VARCHAR(50), -- 'monthly', 'annual'
  current_period_start TIMESTAMP,
  current_period_end TIMESTAMP,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(user_id), -- one active subscription per user
  INDEX idx_user_id (user_id)
);

-- Credit Wallet
CREATE TABLE credit_wallets (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) ON DELETE CASCADE UNIQUE,
  subscription_credits DECIMAL(12,2) DEFAULT 0,
  purchased_credits DECIMAL(12,2) DEFAULT 0,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_user_id (user_id)
);

-- Credit Transactions (immutable ledger)
CREATE TABLE credit_transactions (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  job_id UUID REFERENCES processing_jobs(id),
  transaction_type VARCHAR(50), -- 'credit_reserve', 'credit_deduct', 'credit_refund', 'subscription_grant', 'purchase'
  credit_amount DECIMAL(12,2),
  balance_before DECIMAL(12,2),
  balance_after DECIMAL(12,2),
  reference_id VARCHAR(255), -- payment/subscription ref
  description TEXT,
  expires_at TIMESTAMP, -- when credits expire
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_user_id (user_id),
  INDEX idx_job_id (job_id),
  INDEX idx_created_at (created_at)
);

-- Pricing Plans
CREATE TABLE pricing_plans (
  id UUID PRIMARY KEY,
  name VARCHAR(50) UNIQUE, -- 'free', 'pro', 'studio'
  monthly_price DECIMAL(8,2),
  annual_price DECIMAL(8,2),
  monthly_credits INT,
  max_image_resolution VARCHAR(50), -- 'hd', '2k', '4k', '8k'
  max_video_resolution VARCHAR(50),
  concurrent_jobs INT,
  batch_size_limit INT,
  features JSONB, -- {'denoising': true, 'face_enhance': false, ...}
  is_active BOOLEAN DEFAULT true,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_name (name)
);

-- Usage Tracking
CREATE TABLE usage_tracking (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  job_id UUID REFERENCES processing_jobs(id),
  media_type VARCHAR(50), -- 'image' or 'video'
  input_resolution VARCHAR(50),
  output_resolution VARCHAR(50),
  enhancements_applied JSONB,
  processing_time_seconds FLOAT,
  credits_consumed DECIMAL(10,2),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_user_id (user_id),
  INDEX idx_created_at (created_at)
);

-- Payments
CREATE TABLE payments (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  amount DECIMAL(10,2),
  currency VARCHAR(3),
  payment_type VARCHAR(50), -- 'subscription', 'credit_purchase'
  status VARCHAR(50), -- 'pending', 'completed', 'failed'
  external_id VARCHAR(255) UNIQUE, -- Stripe payment ID
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_user_id (user_id),
  INDEX idx_external_id (external_id)
);
```

---

## 7. Processing Provider Abstraction

### Python Interface Definition

```python
# packages/backend/src/processors/base.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
from pathlib import Path
from enum import Enum

class UpscaleModel(Enum):
    """Available upscaling models."""
    REAL_ESRGAN_GENERAL = "realesr-general-x4v3"
    FSRCNN = "fsrcnn-x3"

class ProcessorCapabilities(Enum):
    """Supported operations."""
    UPSCALE = "upscale"
    DENOISE = "denoise"
    FACE_ENHANCE = "face_enhance"
    RESTORATION = "restoration"

@dataclass
class UpscaleConfig:
    """Configuration for upscaling jobs."""
    scale_factor: int  # 2, 3, 4
    denoise_strength: float  # 0.0-1.0
    tile_size: int  # 256
    model: UpscaleModel

@dataclass
class ProcessorInfo:
    """Information about a processor's capabilities."""
    name: str
    supported_operations: list[ProcessorCapabilities]
    supported_scales: list[int]
    supported_formats: dict[str, list[str]]  # 'input': [...], 'output': [...]
    hardware_available: list[str]  # 'cuda', 'mps', 'cpu'
    is_available: bool

class ImageUpscaleProvider(ABC):
    """Abstract base for image upscaling providers."""
    
    @abstractmethod
    def upscale(
        self,
        input_path: Path,
        output_path: Path,
        config: UpscaleConfig
    ) -> dict:
        """
        Upscale an image.
        
        Returns:
            {
                'success': bool,
                'output_path': str,
                'input_resolution': (w, h),
                'output_resolution': (w, h),
                'processing_time_seconds': float,
                'error': Optional[str]
            }
        """
        pass
    
    @abstractmethod
    def get_capabilities(self) -> ProcessorInfo:
        """Get processor capabilities and hardware info."""
        pass

class VideoUpscaleProvider(ABC):
    """Abstract base for video upscaling providers."""
    
    @abstractmethod
    def upscale(
        self,
        input_path: Path,
        output_1080p: Path,
        output_4k: Optional[Path],
        config: UpscaleConfig,
        progress_callback: Optional[callable] = None
    ) -> dict:
        """
        Upscale a video.
        
        Returns:
            {
                'success': bool,
                'output_1080p': str,
                'output_4k': Optional[str],
                'input_resolution': (w, h),
                'output_resolution': (w, h),
                'duration_seconds': float,
                'processing_time_seconds': float,
                'error': Optional[str]
            }
        """
        pass
    
    @abstractmethod
    def get_capabilities(self) -> ProcessorInfo:
        """Get processor capabilities and hardware info."""
        pass
```

### Local Provider Implementation

```python
# packages/backend/src/processors/local/image_upscaler.py

import subprocess
from pathlib import Path
from processors.base import ImageUpscaleProvider, UpscaleConfig, ProcessorInfo, ProcessorCapabilities

class LocalImageUpscaler(ImageUpscaleProvider):
    """Wraps existing scripts/image/upscale_image.py"""
    
    def __init__(self, scripts_dir: Path):
        self.script_path = scripts_dir / "image" / "upscale_image.py"
        self.scripts_dir = scripts_dir
    
    def upscale(
        self,
        input_path: Path,
        output_path: Path,
        config: UpscaleConfig
    ) -> dict:
        """
        Call existing upscale_image.py script.
        """
        try:
            cmd = [
                "python", str(self.script_path),
                str(input_path),
                "-o", str(output_path),
                "--scale", str(config.scale_factor),
                "--tile", str(config.tile_size),
                "--denoise-strength", str(config.denoise_strength)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            
            if result.returncode != 0:
                return {
                    'success': False,
                    'error': result.stderr,
                    'output_path': None
                }
            
            # Parse output resolution from PIL output
            output_img = Image.open(output_path)
            
            return {
                'success': True,
                'output_path': str(output_path),
                'input_resolution': (1920, 1080),  # Parse from input
                'output_resolution': output_img.size,
                'processing_time_seconds': result.elapsed.total_seconds(),
                'error': None
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'output_path': None
            }
    
    def get_capabilities(self) -> ProcessorInfo:
        return ProcessorInfo(
            name="Local Real-ESRGAN MLX",
            supported_operations=[
                ProcessorCapabilities.UPSCALE,
                ProcessorCapabilities.DENOISE
            ],
            supported_scales=[2, 3, 4],
            supported_formats={
                'input': ['jpg', 'jpeg', 'png', 'webp', 'bmp'],
                'output': ['png', 'jpg', 'webp']
            },
            hardware_available=['cpu', 'mps', 'cuda'],  # Depends on system
            is_available=self.script_path.exists()
        )
```

---

## 8. Job Management & Queue Architecture

### Background Worker Flow

```
1. User submits processing job via API
   ↓
2. Backend reserves credits (transactional)
   ↓
3. Backend creates Job record (status: 'pending')
   ↓
4. Backend queues job to Redis (Celery/RQ)
   ↓
5. Background worker picks up job
   ↓
6. Worker selects appropriate provider (CPU/GPU based on queue)
   ↓
7. Worker downloads media from S3 to /tmp
   ↓
8. Worker executes upscaling via Provider
   ↓
9. Worker publishes progress events (SSE/WebSocket)
   ↓
10. Worker uploads result to S3
   ↓
11. Worker updates job status ('completed')
   ↓
12. Worker publishes completion event
   ↓
13. Frontend receives event and shows download option
```

### Worker Implementation Example

```python
# packages/backend/src/workers/image_jobs.py

from celery import shared_task
from pathlib import Path
from processors.local.image_upscaler import LocalImageUpscaler
from models import ProcessingJob
import redis

@shared_task(bind=True)
def process_image_upscale(self, job_id: str):
    """
    Background task for image upscaling.
    """
    job = ProcessingJob.get(job_id)
    
    try:
        # Update status to 'processing'
        job.status = 'processing'
        job.worker_id = self.request.hostname
        job.save()
        
        # Get media asset
        media = job.media_asset
        
        # Download from S3
        input_path = download_from_s3(media.s3_key)
        output_path = Path(f"/tmp/{job_id}_output.png")
        
        # Initialize upscaler
        upscaler = LocalImageUpscaler(Path("scripts"))
        
        # Execute upscaling
        result = upscaler.upscale(
            input_path=input_path,
            output_path=output_path,
            config=job.config
        )
        
        if not result['success']:
            raise Exception(result['error'])
        
        # Upload result to S3
        output_s3_key = upload_to_s3(output_path, f"outputs/{job_id}")
        
        # Create output media asset
        output_media = MediaAsset.create(
            user_id=job.user_id,
            filename=f"{media.filename}_upscaled.png",
            file_type='image',
            s3_key=output_s3_key,
            width=result['output_resolution'][0],
            height=result['output_resolution'][1]
        )
        
        # Update job
        job.output_media_id = output_media.id
        job.status = 'completed'
        job.completed_at = datetime.now()
        job.processing_time_seconds = result['processing_time_seconds']
        job.credits_consumed = calculate_credits_consumed(job)
        job.save()
        
        # Publish completion event via Redis
        redis_client.publish(f"job:{job_id}", json.dumps({
            'event': 'completed',
            'job_id': job_id
        }))
        
    except Exception as e:
        job.status = 'failed'
        job.error_message = str(e)
        job.retry_count += 1
        job.save()
        
        # Refund credits on failure
        refund_credits(job.user_id, job.credits_reserved)
        
        redis_client.publish(f"job:{job_id}", json.dumps({
            'event': 'failed',
            'job_id': job_id,
            'error': str(e)
        }))
```

---

## 9. Backend Service Layer

### Key Services to Implement

```python
# packages/backend/src/services/

# 1. Upload Service
class UploadService:
    - validate_file(file)
    - scan_for_viruses(file)
    - generate_signed_upload_url(user_id, filename)
    - confirm_upload(user_id, media_id)
    - get_media_metadata(file_path)

# 2. Job Service
class JobService:
    - create_job(user_id, media_id, config)
    - get_job_status(job_id, user_id)
    - cancel_job(job_id, user_id)
    - retry_job(job_id, user_id)
    - list_jobs(user_id, filters)

# 3. Billing Service
class BillingService:
    - calculate_credit_cost(job_config, media_metadata)
    - reserve_credits(user_id, amount)
    - consume_credits(user_id, job_id, amount)
    - refund_credits(user_id, job_id, amount)

# 4. Orchestration Service
class OrchestrationService:
    - select_processor(job_type, hardware_available)
    - route_job_to_queue(job, provider)
    - publish_progress_update(job_id, progress)

# 5. Payment Service
class PaymentService:
    - create_checkout_session(user_id, plan_id)
    - process_webhook(stripe_event)
    - upgrade_subscription(user_id, new_plan)
    - purchase_credits(user_id, credit_package)

# 6. Subscription Service
class SubscriptionService:
    - get_user_entitlements(user_id)
    - is_feature_allowed(user_id, feature)
    - check_rate_limits(user_id)
    - get_plan_info(plan_id)
```

---

## 10. Integration Strategy

### Step 1: Wrap Existing Scripts (Week 1)

**Goal:** Create Provider abstraction layer without modifying existing scripts

```python
# Create packages/backend/src/processors/local/
# - __init__.py
# - image_upscaler.py (wraps scripts/image/upscale_image.py)
# - video_upscaler.py (wraps scripts/video/upscale_video.py)

# Create worker tasks
# packages/backend/src/workers/
# - image_jobs.py
# - video_jobs.py

# DO NOT modify scripts/image/upscale_image.py or scripts/video/upscale_video.py
# Just call them via subprocess
```

### Step 2: Connect to FastAPI Backend (Week 2)

```python
# API endpoints that use providers:
POST /api/v1/jobs                    # Create job → queue to worker
GET  /api/v1/jobs/{id}               # Get job status
WebSocket /ws/jobs/{id}              # Real-time progress
```

### Step 3: Implement Real-Time Updates (Week 2)

```
- Backend publishes job events to Redis
- Frontend subscribes via WebSocket/SSE
- Shows live progress and completion
```

### Step 4: Storage Integration (Week 3)

```
- Local filesystem for development
- S3-compatible storage for production
- Signed upload URLs for browser uploads
- Resumable uploads for large files
```

---

## 11. Frontend Architecture

### Key Components (Next.js)

```
app/
├── auth/
│   ├── login/page.tsx
│   ├── register/page.tsx
│   └── layout.tsx
├── dashboard/page.tsx
├── enhance/
│   ├── image/page.tsx
│   ├── video/page.tsx
│   └── components/
│       ├── UploadZone.tsx
│       ├── EnhancementSettings.tsx
│       ├── PreviewComparison.tsx
│       └── ProgressMonitor.tsx
├── queue/page.tsx
├── history/page.tsx
├── pricing/page.tsx
├── billing/page.tsx
└── layout.tsx

lib/
├── api/
│   ├── auth.ts
│   ├── upload.ts
│   ├── jobs.ts
│   └── billing.ts
├── store/
│   ├── authStore.ts
│   ├── jobStore.ts
│   └── billingStore.ts
└── hooks/
    ├── useWebSocket.ts
    ├── useUpload.ts
    └── useCredits.ts
```

---

## 12. Potential Technical Risks & Mitigations

### Risk 1: Long Video Processing Times
**Issue:** 4K video processing can take hours
**Mitigation:**
- Implement job persistence (survives browser refresh)
- Use WebSocket/SSE for real-time updates
- Support browser notifications
- Allow offline job tracking

### Risk 2: GPU Memory Constraints
**Issue:** Large videos may exceed VRAM
**Mitigation:**
- Tile-based processing (Real-ESRGAN supports tiling)
- CPU fallback (FSRCNN)
- Queue management and concurrency limits
- Hardware capacity monitoring

### Risk 3: Storage Costs at Scale
**Issue:** S3 costs scale with data volume
**Mitigation:**
- Implement storage quotas per plan
- Automatic cleanup after retention period
- Compression for archival
- Regional S3 for cost optimization

### Risk 4: Credit Deduction Edge Cases
**Issue:** Double-charging or missing refunds
**Mitigation:**
- Transactional credit operations
- Immutable ledger (never update, only append)
- Idempotent operations (safe to retry)
- Strong foreign key constraints

### Risk 5: Subscription Enforcement
**Issue:** Users bypass limits in frontend
**Mitigation:**
- **Backend enforces all limits (critical!)**
- API checks subscription before processing
- Database constraints on entitlements
- Audit logging for suspicious activity

---

## 13. Infrastructure Requirements

### Development Machine
- 16GB RAM minimum (8GB usable for processing)
- 100GB+ free disk space
- GPU optional (CPU fallback works)

### Production Infrastructure
- PostgreSQL database (managed service)
- Redis (managed service)
- S3-compatible storage
- Multiple worker machines for horizontal scaling
- Load balancer (Nginx/HAProxy)
- Monitoring (Prometheus/Grafana)
- Logging (ELK/Loki)

### Docker Services (docker-compose)
```yaml
- api (FastAPI)
- frontend (Next.js)
- worker (Celery)
- postgres
- redis
- minio (S3-compatible, optional)
```

---

## 14. Detailed Implementation Roadmap

### Phase 1: Foundation (Weeks 1-2)
- [x] Monorepo structure (DONE)
- [ ] FastAPI backend scaffold
- [ ] PostgreSQL schema
- [ ] Authentication (JWT)
- [ ] Provider abstraction layer
- [ ] Worker setup (Celery)

### Phase 2: Integration (Weeks 3-4)
- [ ] Wrap existing image upscaler
- [ ] Wrap existing video upscaler
- [ ] Job creation & queueing
- [ ] Background processing
- [ ] Real-time progress updates

### Phase 3: Frontend (Weeks 5-6)
- [ ] User dashboard
- [ ] Media upload interface
- [ ] Enhancement settings
- [ ] Job monitoring
- [ ] Before/after comparison
- [ ] Result downloads

### Phase 4: Billing (Weeks 7-8)
- [ ] Credit wallet system
- [ ] Usage tracking
- [ ] Pricing plans
- [ ] Stripe integration
- [ ] Subscription management

### Phase 5: Polish & Testing (Weeks 9-10)
- [ ] Security hardening
- [ ] Performance optimization
- [ ] Automated testing
- [ ] Error handling
- [ ] Monitoring & logging

### Phase 6: Deployment (Week 11)
- [ ] Docker optimization
- [ ] Database migrations
- [ ] Deployment scripts
- [ ] CI/CD pipeline
- [ ] Production documentation

---

## 15. Next Steps

### Immediate Actions (This Week)
1. ✅ Repository inspection - COMPLETE
2. ✅ Architecture design - COMPLETE
3. → Start Phase 1: Backend Foundation

### This Document Answers
✅ Existing project structure and technology  
✅ Current image processing capabilities  
✅ Current video processing capabilities  
✅ How to invoke processing engines  
✅ Recommended frontend/backend architecture  
✅ Recommended database schema  
✅ Recommended background processing architecture  
✅ Integration strategy for existing AI engines  
✅ Potential technical risks  
✅ Detailed phased implementation plan  

### Decision Points (Ready for Approval)

**Q1: Should we use Celery or RQ for background jobs?**
- **Recommendation:** Celery (more mature, better scalability)
- **Alternative:** RQ (simpler, Redis-only)

**Q2: Should we implement S3 or use local filesystem for MVP?**
- **Recommendation:** Local filesystem for MVP, S3 for production
- **Plan:** Abstract storage layer so it's easy to switch

**Q3: When should we implement cloud GPU processing?**
- **Recommendation:** After local processing is stable
- **Plan:** Keep provider abstraction ready for future cloud providers

---

## Conclusion

Your existing codebase is production-quality:
- ✅ Robust image upscaling (Real-ESRGAN MLX)
- ✅ Robust video upscaling with audio preservation
- ✅ Smart fallback mechanisms (CPU/GPU)
- ✅ Efficient FFmpeg integration

**We will NOT rewrite these.** We will:
1. Wrap them with a provider abstraction
2. Integrate with FastAPI backend
3. Queue jobs with Celery
4. Build Next.js frontend on top
5. Add billing and monetization
6. Deploy as production SaaS

**Ready to begin Phase 1?** Let me know and I'll start building the FastAPI backend foundation.

