# 🚀 Upscale Video 4K - AI Image/Video Upscaling SaaS

Production-ready AI image and video upscaling platform with freemium model using Real-ESRGAN MLX, FastAPI, and Celery.

## ✨ Features

- **Free Tier (HD)**: Upload and upscale images to 1280x720 without login
- **Pro Tier (2K/4K)**: Authentication-based upscaling to 2560x1440 or 3840x2160
- **Real-time Job Tracking**: Monitor upscaling progress in real-time
- **Auto Cleanup**: Files automatically deleted after 24 hours
- **Modern Web UI**: Beautiful responsive frontend with plan selection
- **Background Processing**: Celery workers for async job processing

## 📋 Prerequisites

- **Python 3.11+** (tested on 3.15)
- **Redis** (for Celery broker)
- **PostgreSQL** (for job database)

## 🔧 Installation

### 1. Install System Dependencies

**macOS:**
```bash
# Install Redis
brew install redis

# Install PostgreSQL (if not already installed)
brew install postgresql

# Start PostgreSQL
brew services start postgresql
```

**Linux:**
```bash
sudo apt install redis-server postgresql postgresql-contrib
```

### 2. Setup Python Virtual Environment

```bash
cd packages/backend

# Create venv
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Install Real-ESRGAN MLX
cd ../..
pip install -e ./realesrgan-mlx
```

### 3. Setup Database

```bash
# Create PostgreSQL user and database
createuser upscale -P  # Set password to: password
createdb upscale -O upscale
```

### 4. Create Environment File

Create `.env` in project root:

```bash
# Database
DATABASE_URL=postgresql+psycopg2://upscale:password@localhost:5432/upscale

# Redis & Celery
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND_URL=redis://localhost:6379/0

# File Storage
TEMP_DIR=/tmp/upscale/jobs
FILE_RETENTION_HOURS=24

# API
JWT_SECRET=your-secret-key-change-in-production
LOG_LEVEL=INFO
PORT=5001
```

## 🚀 Running the Project

### Quick Start (3 terminals)

**Terminal 1: Start Redis**
```bash
redis-server
```

**Terminal 2: Start Backend**
```bash
cd packages/backend
source venv/bin/activate
python -m uvicorn src.main:app --host 0.0.0.0 --port 5001 --reload
```

**Terminal 3: Start Celery Worker**
```bash
cd packages/backend
source venv/bin/activate
celery -A src.celery_app worker --loglevel=info
```

**Terminal 4: Start Frontend (optional)**
```bash
cd packages/frontend
python3 -m http.server 8000
```

**Then open:**
```bash
# Option 1: Direct file
open packages/frontend/index.html

# Option 2: Local server
open http://localhost:8000
```

## 📸 Testing the Application

### Free Tier (No Login Required)

1. Select 🆓 **Free** (HD option)
2. Upload an image file
3. Click "Create Upscaling Job"
4. Watch progress in real-time
5. Click "Download" when complete

### Pro Tier (Requires Login)

1. Select ⭐ **Pro** (2K/4K options)
2. Try to upload → Redirected to login
3. Use test credentials:
   - Email: `test@example.com`
   - Password: `TestPassword123`
4. Upload and upscale to 2K/4K
5. Download result

### Monitor Celery Worker

Watch Terminal 3 output:
```
Received task: src.workers.process_image_upscale
Starting image upscaling job: [job-id]
Image upscaling completed: [job-id]
```

## 🐛 Troubleshooting

### Redis Not Running
```bash
redis-cli ping  # Should return: PONG
redis-server    # Start if not running
```

### Database Connection Error
```bash
psql -U upscale -d upscale  # Test connection
brew services start postgresql  # Start if needed
```

### Celery Tasks Not Processing
```bash
pkill -f celery          # Kill old processes
# Then restart worker with debug logs
celery -A src.celery_app worker --loglevel=debug
```

### Upload Failing with 500 Error
1. Check backend terminal for error logs
2. Verify Redis: `redis-cli ping`
3. Verify Celery worker is running
4. Create temp dir: `mkdir -p /tmp/upscale/jobs`

## 📁 Project Structure

```
upscale_video_4k/
├── packages/
│   ├── backend/          # FastAPI server
│   │   ├── src/
│   │   │   ├── routes/   # API endpoints
│   │   │   ├── processors/  # Upscaling abstraction
│   │   │   └── workers.py   # Celery tasks
│   │   └── requirements.txt
│   └── frontend/         # HTML/JS UI
│       └── index.html
├── scripts/
│   ├── image/            # Image upscaling scripts
│   └── video/            # Video upscaling scripts
├── realesrgan-mlx/       # Real-ESRGAN MLX submodule
└── README.md
```

## 🔌 API Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/api/v1/auth/register` | ❌ | Register user |
| POST | `/api/v1/auth/login` | ❌ | Login user |
| POST | `/api/v1/jobs` | ⭐ | Create upscaling job |
| GET | `/api/v1/jobs` | ✅ | List user's jobs |
| GET | `/api/v1/jobs/{id}` | ⭐ | Get job status |
| GET | `/api/v1/jobs/{id}/download` | ✅ | Download result |

**Legend:** ❌ = Optional, ✅ = Required, ⭐ = Required for Pro tier only

## 📊 Database Schema

**Key Tables:**
- `users` - User accounts
- `processing_jobs` - Upscaling jobs  
- `job_events` - Job progress events

## 🎯 Roadmap (Phase 3+)

- [ ] WebSocket real-time updates
- [ ] Stripe payment integration
- [ ] Subscription enforcement
- [ ] Face enhancement & denoising
- [ ] Video upscaling support
- [ ] Mobile native apps

## 📝 License

MIT License

---

**Happy Upscaling!** 🎉
