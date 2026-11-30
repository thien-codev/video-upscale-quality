# Simplified Database Schema for Upscale SaaS

## Philosophy

**Simple One-Time Processing Flow:**
```
User uploads → Backend processes → User downloads → Files deleted after 24h
```

No file management, no history browsing, no storage accumulation.

---

## Simplified Database Schema

### Tables Needed: 6 (Down from 10)

```sql
-- 1. Users (unchanged)
CREATE TABLE users (
  id UUID PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL,
  username VARCHAR(255) UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  is_active BOOLEAN DEFAULT true,
  created_at TIMESTAMP,
  updated_at TIMESTAMP
);

-- 2. ProcessingJobs (CORE - tracks status only, not file storage)
CREATE TABLE processing_jobs (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  
  -- Input file info (temporary, deleted after retention)
  input_filename VARCHAR(255),
  input_file_type VARCHAR(50),  -- 'image' or 'video'
  input_file_path VARCHAR(1024),  -- local path or temp URL
  
  -- Output file info (temporary, deleted after retention)
  output_file_path VARCHAR(1024),  -- temporary path/URL
  
  -- Configuration
  job_type VARCHAR(50),  -- 'image_upscale', 'video_upscale'
  config JSONB,  -- {'scale': 4, 'denoise': true, ...}
  
  -- Status tracking
  status VARCHAR(50),  -- pending, queued, processing, completed, failed
  progress_percentage INT DEFAULT 0,
  error_message TEXT,
  
  -- Credits & Billing
  credits_reserved FLOAT,
  credits_consumed FLOAT,
  
  -- Timestamps
  created_at TIMESTAMP,
  started_at TIMESTAMP,
  completed_at TIMESTAMP,
  processing_time_seconds FLOAT,
  
  -- Auto-cleanup tracking
  retention_until TIMESTAMP,  -- Auto-delete after this time
  
  INDEX idx_user_status (user_id, status),
  INDEX idx_created_at (created_at)
);

-- 3. JobEvents (for real-time progress updates)
CREATE TABLE job_events (
  id UUID PRIMARY KEY,
  job_id UUID REFERENCES processing_jobs(id),
  event_type VARCHAR(50),  -- 'started', 'progress', 'completed', 'failed'
  progress_percentage INT,
  message TEXT,
  created_at TIMESTAMP,
  INDEX idx_job_id (job_id)
);

-- 4. Subscriptions (unchanged - tracks user's plan)
CREATE TABLE subscriptions (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) UNIQUE,
  plan_id VARCHAR(50),  -- 'free', 'pro', 'studio'
  status VARCHAR(50),
  current_period_start TIMESTAMP,
  current_period_end TIMESTAMP,
  created_at TIMESTAMP,
  updated_at TIMESTAMP
);

-- 5. CreditWallet (unchanged - tracks available credits)
CREATE TABLE credit_wallets (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id) UNIQUE,
  subscription_credits FLOAT DEFAULT 0,
  purchased_credits FLOAT DEFAULT 0,
  updated_at TIMESTAMP
);

-- 6. CreditTransactions (Immutable ledger - for auditing)
CREATE TABLE credit_transactions (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  job_id UUID REFERENCES processing_jobs(id),
  transaction_type VARCHAR(50),
  credit_amount FLOAT,
  balance_before FLOAT,
  balance_after FLOAT,
  description TEXT,
  created_at TIMESTAMP,
  INDEX idx_user_created (user_id, created_at)
);

-- 7. PricingPlans (configuration, not user data)
CREATE TABLE pricing_plans (
  id UUID PRIMARY KEY,
  name VARCHAR(50) UNIQUE,
  monthly_price FLOAT,
  annual_price FLOAT,
  monthly_credits INT,
  max_image_resolution VARCHAR(50),
  max_video_resolution VARCHAR(50),
  concurrent_jobs INT,
  batch_size_limit INT,
  features JSONB,
  is_active BOOLEAN DEFAULT true
);

-- 8. Payments (optional - only if you charge)
CREATE TABLE payments (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  amount FLOAT,
  currency VARCHAR(3),
  payment_type VARCHAR(50),
  status VARCHAR(50),
  external_id VARCHAR(255) UNIQUE,  -- Stripe payment ID
  created_at TIMESTAMP,
  updated_at TIMESTAMP
);
```

---

## What Changed

### ❌ REMOVED
- **MediaAssets** table - Don't need to track file metadata
- **JobEvent history** - Only keep events for active jobs (auto-delete)

### ✅ SIMPLIFIED
- **ProcessingJob** - Now stores:
  - Input filename only (not full asset record)
  - Output path only (not asset record)
  - Temporary file paths (auto-cleanup)
  - `retention_until` timestamp (auto-delete after 24h)

---

## User Flow (How It Works)

```
┌──────────────────────────────────────────────────────────────┐
│ Step 1: User Uploads (POST /api/v1/jobs)                   │
├──────────────────────────────────────────────────────────────┤
│                                                                │
│ Mobile/Frontend:                                              │
│ ├─ Selects image/video                                       │
│ ├─ Sends to backend                                          │
│ └─ Waits for response                                        │
│                                                                │
│ Backend:                                                      │
│ ├─ Receives file (multipart upload)                          │
│ ├─ Validates file (is it really jpg/mp4?)                   │
│ ├─ Saves to temp location: /tmp/upscale/jobs/{job_id}       │
│ ├─ Creates ProcessingJob record:                            │
│ │  ├─ input_filename: "photo.jpg"                           │
│ │  ├─ input_file_path: "/tmp/upscale/jobs/{job_id}/input.jpg"│
│ │  ├─ status: "pending"                                     │
│ │  ├─ retention_until: NOW() + 24h                          │
│ │  └─ credits_reserved: 2.5                                 │
│ ├─ Publishes to Redis queue                                 │
│ └─ Returns: { job_id, status, estimated_time }              │
│                                                                │
│ Mobile/Frontend:                                              │
│ └─ Shows: "Processing... estimated 2 minutes"                │
│                                                                │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ Step 2: Backend Processes (Celery Worker)                   │
├──────────────────────────────────────────────────────────────┤
│                                                                │
│ Worker:                                                       │
│ ├─ Picks up job from queue                                  │
│ ├─ Updates status: "processing"                             │
│ ├─ Publishes progress: "0%"                                 │
│ ├─ Loads image from /tmp/upscale/jobs/{job_id}/input.jpg   │
│ ├─ Runs upscaling: Real-ESRGAN                              │
│ ├─ Publishes progress: "50%", "75%", "90%"                 │
│ ├─ Saves result: /tmp/upscale/jobs/{job_id}/output.jpg     │
│ ├─ Updates ProcessingJob:                                   │
│ │  ├─ status: "completed"                                  │
│ │  ├─ output_file_path: "/tmp/upscale/jobs/{job_id}/output.jpg"│
│ │  ├─ completed_at: NOW()                                  │
│ │  └─ credits_consumed: 2.5                                │
│ ├─ Publishes event: "completed"                            │
│ └─ Finalizes credit deduction                              │
│                                                                │
│ Mobile/Frontend (listening via WebSocket):                   │
│ └─ Receives: { event: "completed", status: "ready" }        │
│                                                                │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ Step 3: User Downloads (GET /api/v1/jobs/{id}/download)    │
├──────────────────────────────────────────────────────────────┤
│                                                                │
│ Mobile/Frontend:                                              │
│ ├─ Taps "Download"                                          │
│ └─ Sends GET /api/v1/jobs/{id}/download                    │
│                                                                │
│ Backend:                                                      │
│ ├─ Finds ProcessingJob record                               │
│ ├─ Verifies status == "completed"                          │
│ ├─ Sends file from: /tmp/upscale/jobs/{job_id}/output.jpg  │
│ └─ Closes connection                                        │
│                                                                │
│ Mobile/Frontend:                                              │
│ └─ Saves to phone's photo library/files                     │
│                                                                │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ Step 4: Auto-Cleanup (Daily Background Job)                │
├──────────────────────────────────────────────────────────────┤
│                                                                │
│ Cleanup Task (runs every hour):                             │
│ ├─ Query: SELECT * FROM processing_jobs                    │
│ │          WHERE retention_until <= NOW()                  │
│ ├─ For each expired job:                                    │
│ │  ├─ Delete /tmp/upscale/jobs/{job_id}/  (all files)      │
│ │  └─ DELETE FROM processing_jobs WHERE ...                │
│ └─ Result: Old jobs & files cleaned up                     │
│                                                                │
└──────────────────────────────────────────────────────────────┘
```

---

## Storage Management

### Temporary File Storage

```
/tmp/upscale/jobs/
├── {job_id_1}/
│   ├── input.jpg          (5 MB, deleted after 24h)
│   └── output.jpg         (15 MB, deleted after 24h)
├── {job_id_2}/
│   ├── input.mp4          (500 MB, deleted after 24h)
│   ├── output_1080p.mp4   (1.5 GB, deleted after 24h)
│   └── output_4k.mp4      (3 GB, deleted after 24h)
└── ...
```

### Disk Space Calculation

```
Example: 100 concurrent users processing 4K videos

Per job:
├── Input: 500 MB (average video)
├── Output 1080p: 1.5 GB
├── Output 4K: 3 GB
└── Total per job: ~5 GB

With 24h retention:
├── If 100 jobs/day: 100 × 5 GB = 500 GB needed
├── After 24h: Old jobs auto-delete
└── Storage stays at ~500 GB (steady state)

vs. Without cleanup:
├── After 30 days: 30 × 500 GB = 15 TB!! ❌
```

---

## API Changes (Simpler)

### Upload & Process (Simplified)

```
POST /api/v1/jobs/process
{
  "file": <multipart upload>,
  "config": {
    "scale": 4,
    "denoise": true
  }
}

Response:
{
  "job_id": "abc-123",
  "status": "queued",
  "estimated_time_seconds": 120,
  "credit_cost": 2.5
}
```

### Get Status

```
GET /api/v1/jobs/{job_id}

Response:
{
  "job_id": "abc-123",
  "status": "processing",
  "progress_percentage": 65,
  "estimated_remaining_seconds": 45
}
```

### Download Result

```
GET /api/v1/jobs/{job_id}/download

Response: File binary (auto-downloaded to phone/browser)
```

### No Other Endpoints Needed!
- ❌ No "list all jobs" (we don't store history)
- ❌ No "delete job" (auto-deleted after 24h)
- ❌ No "re-download" (files are gone)
- ❌ No "view previous upscales" (not stored)

---

## What Still Needs Tracking

✅ **Keep:**
- User authentication
- Credit balance
- Subscription status
- Job status (while processing)
- Credit transactions (for auditing)

❌ **Remove:**
- File metadata for every upload
- Processing history indefinitely
- User media library
- File versioning

---

## Implementation Changes Needed

### In SQLAlchemy Models

```python
# BEFORE (Over-engineered)
class MediaAsset(Base):
    __tablename__ = "media_assets"
    id = Column(UUID, primary_key=True)
    user_id = Column(UUID, ForeignKey("users.id"))
    filename = Column(String)
    file_type = Column(String)
    file_size = Column(Integer)
    # ... 10 more columns ...

# AFTER (Simplified)
# No MediaAsset table at all!
# Just store temporary paths in ProcessingJob
```

### Updated ProcessingJob Model

```python
class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    
    id = Column(UUID, primary_key=True)
    user_id = Column(UUID, ForeignKey("users.id"))
    
    # Input file (temporary)
    input_filename = Column(String)
    input_file_type = Column(String)  # 'image' or 'video'
    input_file_path = Column(String)  # /tmp/upscale/jobs/{id}/input.jpg
    
    # Output file (temporary)
    output_file_path = Column(String)  # /tmp/upscale/jobs/{id}/output.jpg
    
    # Configuration
    job_type = Column(String)
    config = Column(JSON)
    
    # Status
    status = Column(String)
    progress_percentage = Column(Integer)
    error_message = Column(Text)
    
    # Credits
    credits_reserved = Column(Float)
    credits_consumed = Column(Float)
    
    # Timing
    created_at = Column(DateTime)
    completed_at = Column(DateTime)
    retention_until = Column(DateTime)  # ← NEW: auto-delete time
    
    # No relationships to MediaAsset!
```

---

## Cleanup Job (Background Task)

```python
@celery_app.task
def cleanup_expired_jobs():
    """Delete files and DB records for jobs past retention time."""
    
    # Find expired jobs
    expired_jobs = db.query(ProcessingJob).filter(
        ProcessingJob.retention_until <= datetime.utcnow()
    ).all()
    
    for job in expired_jobs:
        # Delete temporary files
        try:
            if job.input_file_path:
                os.remove(job.input_file_path)
            if job.output_file_path:
                os.remove(job.output_file_path)
        except FileNotFoundError:
            pass  # Already deleted
        
        # Delete from database
        db.delete(job)
    
    db.commit()

# Schedule to run hourly
from celery.schedules import crontab
celery_app.conf.beat_schedule = {
    'cleanup-every-hour': {
        'task': 'cleanup_expired_jobs',
        'schedule': crontab(minute=0),  # Every hour
    },
}
```

---

## Cost Comparison

### Your Simplified Approach
```
Storage:        ~500 GB (steady state)
Database:       ~500 MB (only active jobs + users)
Bandwidth:      Only downloads (not re-serves)
Complexity:     ⬇️ MUCH simpler
```

### Over-engineered Approach
```
Storage:        5-10 TB (grows forever!)
Database:       10+ GB (all history)
Bandwidth:      Downloads + re-downloads
Complexity:     🤯 Complex file management
```

**You save:** 90% on storage and complexity!

---

## Summary of Changes

| Aspect | Before | After |
|--------|--------|-------|
| Tables | 10 | 8 (no MediaAsset) |
| File Storage | Permanent | Temporary (24h) |
| History | Forever | Only active jobs |
| Re-download | Yes | No |
| File Management | Complex | Simple (auto-delete) |
| Database Size | Grows forever | Stays small |
| Implementation | Complex | Simple |

---

## Updated SQLAlchemy Models Code

I'll update the models.py file to remove MediaAsset and simplify ProcessingJob. This will reduce code by ~100 lines and make everything clearer.

**Should I:**
1. Update models.py to remove MediaAsset?
2. Remove media upload endpoints (not needed)?
3. Update docker-compose with cleanup job?

