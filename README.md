# AI Media Studio - Professional Upscaling Platform

A modern web application for upscaling images and videos with AI, built with **FastAPI** (Python) backend and **vanilla HTML/CSS/JS** frontend.

## 🎯 Tech Stack

- **Backend**: FastAPI + Python + Celery + Real-ESRGAN MLX
- **Frontend**: Vanilla HTML/CSS/JS (Barlow typography, responsive design)
- **Storage**: Local filesystem (no S3/database needed)
- **Authentication**: JWT tokens
- **Job Processing**: Async Celery workers

## 🚀 Quick Start

### Prerequisites
```bash
# Python 3.9+
# Backend dependencies: FastAPI, Celery, Real-ESRGAN
```

### 1. Backend Setup

```bash
cd packages/backend
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows

# Install dependencies
pip install -r requirements.txt

# Start API server
python main.py  # Runs on http://localhost:5001
```

### 2. Frontend (Served by Backend)

The frontend is automatically served by FastAPI via `StaticFiles` middleware.

**Access**: http://localhost:5001

## 📁 Project Structure

```
upscale-video-4k/
├── packages/
│   ├── backend/
│   │   └── src/
│   │       ├── app.py           # FastAPI app factory
│   │       ├── main.py          # Entry point
│   │       ├── config.py        # Settings
│   │       ├── db.py            # Database init
│   │       ├── models.py        # SQLAlchemy models
│   │       ├── schemas.py       # Pydantic schemas
│   │       ├── utils.py         # Utility functions
│   │       ├── workers.py       # Celery workers
│   │       ├── celery_app.py    # Celery config
│   │       └── routes/
│   │           ├── auth.py      # Login/Register/Logout
│   │           └── jobs.py      # Upload/List/Delete/Download
│   │
│   └── frontend/
│       ├── index.html           # Main app (all-in-one file)
│       └── final-design.html    # Backup reference
│
└── README.md
```

## 🔌 API Endpoints

### Authentication (`/api/v1/auth/`)
- `POST /register` - Create account
- `POST /login` - Login and get JWT
- `POST /logout` - Logout

### Jobs (`/api/v1/jobs/`)
- `GET /` - List user's jobs
- `POST /create` - Create upscaling job (file upload)
- `DELETE /{job_id}` - Delete job
- `GET /{job_id}/download` - Download result

## 🎨 Frontend Features

✅ **Professional Design**
- Barlow & Barlow Condensed typography
- Light gray background (#f2f2f3) with blue accents (#5980a6)
- Responsive layout (mobile-first)
- Light/dark theme support

✅ **User Flows**
1. 🏠 **Home** - Upload images/videos
2. 🎬 **Workspace** - Configure upscaling settings
3. ⚙️ **Processing** - Real-time progress tracking
4. 📊 **Results** - Compare original vs enhanced
5. 💾 **Download** - Export upscaled media

✅ **Features**
- File upload (drag-and-drop, file picker)
- Plan selection (Free/Pro tier)
- Enhancement settings (factor, denoising, sharpening)
- Face enhancement toggle
- Real-time progress visualization
- Comparison preview (slider mode)
- Download upscaled files

## 🔒 Authentication

**Demo Account**:
```
Email: test@example.com
Password: TestPassword123
```

Tokens are stored in localStorage and sent with API requests.

## 📊 Upscaling Scales

- **Free Tier**: 2× upscaling
- **Pro Tier**: 2×, 4×, 8× upscaling + 2K/4K export

## ⚡ Performance

- **Local filesystem storage** - Fast, no cloud latency
- **Async job processing** - Celery workers handle upscaling
- **Real-time progress** - WebSocket or polling
- **Compressed responses** - GZip middleware enabled

## 🧪 Testing

```bash
# Start backend
cd packages/backend
python main.py

# Open browser
http://localhost:5001

# Manual testing workflow:
# 1. Click "Upload Image" button
# 2. Select an image file
# 3. Configure settings (factor, denoising, etc.)
# 4. Click "Enhance" to start processing
# 5. Watch progress bar fill
# 6. Download result when complete
```

## 📝 Development

### Adding a Backend Route

1. Create handler in `src/routes/`
2. Add Pydantic schema in `src/schemas.py`
3. Include router in `src/app.py`
4. Test with curl/Postman

### Modifying Frontend

1. Edit `packages/frontend/index.html`
2. All CSS is embedded in the HTML file
3. Reload at http://localhost:5001

## 🚢 Deployment

### Docker

```bash
# Build backend
cd packages/backend
docker build -t upscale-api:latest .

# Run
docker run -p 5001:5001 upscale-api:latest
```

### Environment Variables

Create `.env` in `packages/backend/`:
```
API_HOST=0.0.0.0
API_PORT=5001
API_ENV=development
JWT_SECRET=your-secret-key
DATABASE_URL=sqlite:///upscale.db
CORS_ORIGINS=["*"]
```

## 📚 Documentation

- **API Docs**: http://localhost:5001/docs (Swagger UI)
- **ReDoc**: http://localhost:5001/redoc
- **OpenAPI Schema**: http://localhost:5001/openapi.json

## 🤝 Contributing

```bash
# 1. Create feature branch
git checkout -b feature/my-feature

# 2. Make changes
# 3. Test locally
# 4. Commit with attribution
git commit -m "feat: add my feature

Co-Authored-By: Claude Haiku 4.5 <noreply@anthropic.com>"

# 5. Push
git push origin feature/my-feature
```

## 📄 License

See LICENSE file in root directory.

---

**Last Updated**: 2026-12-01  
**Status**: Production Ready ✅
