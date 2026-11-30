# Phase 2 Testing Guide - Step by Step

**Goal:** Test the entire upscaling pipeline from upload to completion

---

## Prerequisites

✅ Docker & Docker Compose running  
✅ Project cloned locally  
✅ `.env` file configured  
✅ `python 3.9+` installed (for local worker testing)

---

## Quick Start

### 1. Start Docker Services (5 minutes)

```bash
cd /Users/ndthien01/Documents/FunnyStuff/upscale_video_4k

# Start all services
docker-compose up -d

# Verify services are running
docker-compose ps

# Should show:
# - upscale-db       (PostgreSQL)
# - upscale-redis    (Redis)
# - upscale-api      (Backend)
# - upscale-frontend (React dev server)

# Wait for database to initialize
sleep 10

# Check health
curl http://localhost:5000/health
# Response: {"status":"ok","version":"0.1.0"}
```

### 2. Create Test User (2 minutes)

```bash
# Register user
curl -X POST http://localhost:5000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "testuser@example.com",
    "password": "TestPassword123",
    "username": "testuser"
  }'

# Response:
# {"access_token":"eyJ...","token_type":"bearer","expires_in":86400}

# Login to get token
TOKEN=$(curl -s -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "testuser@example.com",
    "password": "TestPassword123"
  }' | jq -r '.access_token')

echo "Token saved: $TOKEN"

# Verify profile
curl http://localhost:5000/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN" | jq '.email'
# Response: "testuser@example.com"
```

### 3. Create Test Image (Optional - Use Existing)

```bash
# If you have an image, use it
# Otherwise create a simple test image:

python3 << 'EOF'
from PIL import Image
import numpy as np

# Create a simple 400x300 test image
img_array = np.random.randint(0, 256, (300, 400, 3), dtype=np.uint8)
img = Image.fromarray(img_array)
img.save('/tmp/test_image.jpg')
print("Created: /tmp/test_image.jpg")
EOF
```

### 4. Upload & Create Job (5 minutes)

```bash
# Create upscaling job with file upload
JOB_RESPONSE=$(curl -s -X POST http://localhost:5000/api/v1/jobs \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@/tmp/test_image.jpg" \
  -F "scale=4" \
  -F "denoise_enabled=true")

echo $JOB_RESPONSE | jq '.'

# Save job ID
JOB_ID=$(echo $JOB_RESPONSE | jq -r '.id')
echo "Job ID: $JOB_ID"

# Response should be:
# {
#   "id": "job-123",
#   "status": "pending",
#   "job_type": "image_upscale",
#   "input_filename": "test_image.jpg",
#   "progress_percentage": 0,
#   "credits_reserved": 0,
#   "credits_consumed": 0,
#   "created_at": "2026-11-30T15:00:00"
# }
```

### 5. Start Celery Worker (In Separate Terminal)

```bash
cd packages/backend

# Option A: Run in foreground (see all logs)
celery -A workers worker --loglevel=info

# Option B: Run in background
celery -A workers worker --loglevel=info &

# Output should show:
# - Connected to Redis
# - Waiting for tasks
# - Ready for processing
```

### 6. Monitor Job Status (Polling - Every 2 seconds)

```bash
# In main terminal, monitor job progress
while true; do
  curl -s http://localhost:5000/api/v1/jobs/$JOB_ID \
    -H "Authorization: Bearer $TOKEN" | \
    jq '{status, progress: .progress_percentage, error: .error_message}'
  sleep 2
done

# Output progression:
# 1. {status: "pending", progress: 0, error: null}
# 2. {status: "queued", progress: 0, error: null}
# 3. {status: "processing", progress: 0, error: null}
# 4. {status: "processing", progress: 25, error: null}
# 5. {status: "processing", progress: 50, error: null}
# 6. {status: "processing", progress: 75, error: null}
# 7. {status: "processing", progress: 100, error: null}
# 8. {status: "completed", progress: 100, error: null}
```

### 7. Download Result (When Complete)

```bash
# When status = "completed"
curl -s http://localhost:5000/api/v1/jobs/$JOB_ID/download \
  -H "Authorization: Bearer $TOKEN" \
  -o upscaled_result.jpg

# Verify file
ls -lh upscaled_result.jpg
# Should show file exists (larger than original)

# View in image viewer
open upscaled_result.jpg  # macOS
```

---

## Comprehensive Test Checklist

### ✅ Authentication
```bash
[ ] User registration successful
[ ] JWT token returned
[ ] Token allows API access
[ ] Invalid token rejected (401)
```

### ✅ Job Creation
```bash
[ ] File upload accepted
[ ] Job created in DB
[ ] Job ID returned
[ ] Initial status = "pending"
[ ] File saved to /tmp/upscale/jobs/
```

### ✅ Job Processing
```bash
[ ] Celery worker picks up job
[ ] Status changes to "processing"
[ ] Progress updates visible
[ ] No errors in worker logs
[ ] Processing completes successfully
[ ] Status changes to "completed"
```

### ✅ Results
```bash
[ ] Output file created
[ ] Output file accessible
[ ] File can be downloaded
[ ] Image dimensions increased (4x)
[ ] File size reasonable
```

### ✅ Error Handling
```bash
[ ] Invalid file format rejected
[ ] Oversized file rejected
[ ] Missing token returns 401
[ ] Non-existent job returns 404
```

### ✅ Database
```bash
[ ] Job record created
[ ] Job events logged
[ ] Progress tracked
[ ] Timestamps recorded
[ ] Status transitions logged
```

---

## Expected Output Sizes

### For Test Image (400x300)
```
4x upscaled:
├─ Input: 1600 × 1200 pixels
├─ Output file: ~100-200 KB (JPEG)
└─ Processing time: 10-20 seconds
```

---

## Troubleshooting

### Worker Not Starting

```bash
# Check if Celery/Redis available
python -c "from celery_app import celery_app; print('Celery OK')"

# Check Redis connection
docker-compose exec redis redis-cli ping
# Response: PONG

# Check database
docker-compose exec db psql -U upscale -d upscale -c "SELECT 1"
# Response: 1
```

### Job Stuck in "Pending"

```bash
# Check if worker is running
ps aux | grep celery

# Check worker logs
docker-compose logs worker

# Restart worker
docker-compose restart worker
```

### Worker Crashes During Processing

```bash
# Check worker logs for errors
docker-compose logs -f worker

# Common issues:
# - Script not found: check UPSCALE_SCRIPT_DIR in .env
# - Memory exhausted: image too large
# - GPU not available: should fallback to CPU
```

### File Not Found

```bash
# Check if file was saved
ls -la /tmp/upscale/jobs/

# If not found, check upload endpoint
curl -s http://localhost:5000/api/v1/jobs/$JOB_ID \
  -H "Authorization: Bearer $TOKEN" | jq '.input_file_path'
```

---

## Advanced Testing

### Test with Video

```bash
# Download a small test video
curl -o /tmp/test_video.mp4 https://sample-videos.com/small.mp4

# Create video job (warning: takes 30-60 minutes)
curl -X POST http://localhost:5000/api/v1/jobs \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@/tmp/test_video.mp4" \
  -F "scale=4"

# Monitor same way as image
```

### Test Multiple Jobs

```bash
# Create 5 jobs quickly
for i in {1..5}; do
  curl -s -X POST http://localhost:5000/api/v1/jobs \
    -H "Authorization: Bearer $TOKEN" \
    -F "file=@/tmp/test_image.jpg" \
    -F "scale=4" | jq '.id' &
  sleep 1
done

# Monitor all jobs
for i in {1..5}; do
  curl -s http://localhost:5000/api/v1/jobs/$JOB_ID_$i \
    -H "Authorization: Bearer $TOKEN" | jq '.status'
done
```

### Stress Test

```bash
# Monitor system while processing
watch -n 1 'docker stats'

# Check memory/CPU usage
while true; do
  free -h
  sleep 2
done
```

---

## Database Inspection

```bash
# Connect to database
docker-compose exec db psql -U upscale -d upscale

# Check jobs
SELECT id, status, progress_percentage, created_at FROM processing_jobs;

# Check job events
SELECT job_id, event_type, progress_percentage FROM job_events ORDER BY created_at DESC LIMIT 20;

# Check users
SELECT id, email FROM users;

# Check file storage
SELECT id, input_file_path, output_file_path FROM processing_jobs;
```

---

## Performance Benchmarks

### Test Results Expected

```
Test Image: 400x300 PNG
├─ Upload time: 1-2 seconds
├─ Queue time: <1 second
├─ Processing time: 10-20 seconds
├─ Download time: 1-2 seconds
└─ Total end-to-end: ~15-25 seconds

Logs to verify:
├─ FastAPI: "Job queued successfully"
├─ Celery: "Starting image upscaling"
├─ Celery: "Progress: 25%, 50%, 75%"
├─ Celery: "Upscaling completed"
└─ Database: Job status changed to "completed"
```

---

## Success Criteria

✅ All steps complete without errors  
✅ Job progresses from pending → processing → completed  
✅ Output file created and downloadable  
✅ Database records all events  
✅ No worker crashes or hangs  
✅ Proper error handling for edge cases  

---

## Cleanup

```bash
# Stop services
docker-compose down

# Stop worker (if running in foreground)
# Ctrl+C

# Clean temporary files
rm -rf /tmp/upscale/jobs/
rm -f upscaled_result.jpg /tmp/test_image.jpg

# View cleanup in DB
docker-compose exec db psql -U upscale -d upscale -c \
  "SELECT COUNT(*) FROM processing_jobs WHERE status='completed'"
```

---

## Next Steps After Testing

If all tests pass:
- ✅ Phase 2 is working!
- → Start Phase 3: Real-time updates + subscription enforcement
- → Begin frontend integration
- → Plan mobile app development

If issues arise:
- Check worker logs: `docker-compose logs worker`
- Check API logs: `docker-compose logs api`
- Verify file paths exist: `ls -la /tmp/upscale/jobs/`
- Check DB: `docker-compose exec db psql -U upscale -d upscale`

