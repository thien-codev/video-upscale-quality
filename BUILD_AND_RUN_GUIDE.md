# Upscale Video 4K - Build & Run Guide

A professional AI-powered video and image upscaling platform with a modern web interface.

**Tech Stack:**
- **Backend:** FastAPI (Python) + PostgreSQL + Redis + Real-ESRGAN
- **Frontend:** React 18 + Vite + TypeScript + Tailwind CSS
- **Job Queue:** Celery + Redis
- **Authentication:** JWT tokens

---

## 📋 Prerequisites

### Required Software
- **Python 3.9+** - Backend runtime
- **Node.js 18+** - Frontend runtime  
- **PostgreSQL 15+** - Database
- **Redis 7+** - Caching & job queue
- **Docker** (optional) - For PostgreSQL and Redis

### Verify Installations
```bash
python --version    # Should be 3.9+
node --version      # Should be 18+
npm --version       # Should be 8+
psql --version      # PostgreSQL
redis-cli --version # Redis
```

---

## 🚀 Quick Start (5 minutes)

### Step 1: Start PostgreSQL & Redis
```bash
# Option A: Using Docker (Recommended)
docker run -d -p 5432:5432 \
  -e POSTGRES_USER=upscale \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=upscale \
  --name upscale-db \
  postgres:15-alpine

docker run -d -p 6379:6379 \
  --name upscale-redis \
  redis:7-alpine

# Option B: Local installation (macOS)
brew install postgresql@15 redis
brew services start postgresql@15
brew services start redis
createdb -U postgres upscale
```

### Step 2: Setup Backend
```bash
cd packages/backend

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create directories
mkdir -p uploads temp /tmp/upscale/jobs

# Start backend server
python src/main.py
```

Backend runs on: **http://localhost:5001**

### Step 3: Setup Frontend (New Terminal)
```bash
cd packages/frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

Frontend runs on: **http://localhost:5173**

### Step 4: Access Application
- **Frontend:** http://localhost:5173
- **API Docs:** http://localhost:5001/docs
- **ReDoc:** http://localhost:5001/redoc

---

## 🏗️ Project Structure

```
upscale_video_4k/
├── packages/
│   ├── backend/                           # FastAPI Backend
│   │   ├── src/
│   │   │   ├── main.py                   # Entry point
│   │   │   ├── app.py                    # FastAPI app factory
│   │   │   ├── config.py                 # Settings from .env
│   │   │   ├── db.py                     # Database session
│   │   │   ├── models.py                 # SQLAlchemy ORM models
│   │   │   ├── schemas.py                # Pydantic request/response schemas
│   │   │   ├── security.py               # JWT authentication
│   │   │   ├── routes/
│   │   │   │   ├── auth.py              # Register, login, logout
│   │   │   │   └── jobs.py              # Create, list, delete, download jobs
│   │   │   └── processors/              # Upscaling logic
│   │   ├── requirements.txt              # Python dependencies
│   │   ├── .env                          # Environment variables
│   │   └── venv/                         # Virtual environment
│   │
│   └── frontend/                          # React + Vite Frontend
│       ├── src/
│       │   ├── App.tsx                   # Root component
│       │   ├── main.tsx                  # Entry point
│       │   ├── components/               # Reusable React components
│       │   ├── pages/                    # Page components
│       │   ├── services/                 # API client services
│       │   ├── store/                    # Zustand state management
│       │   ├── types/                    # TypeScript interfaces
│       │   └── styles/                   # Global styles
│       ├── package.json                  # Node dependencies
│       ├── vite.config.ts                # Vite configuration
│       ├── tsconfig.json                 # TypeScript configuration
│       └── tailwind.config.ts            # Tailwind CSS configuration
│
├── .env                                  # Root environment (Docker)
├── docker-compose.yml                    # Docker Compose config
└── README.md                             # Project documentation
```

---

## 🔧 Detailed Setup

### Backend Setup (FastAPI)

#### 1. Navigate to Backend
```bash
cd packages/backend
```

#### 2. Create Virtual Environment
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

#### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

**Key dependencies:**
- `fastapi` - Web framework
- `uvicorn` - ASGI server
- `sqlalchemy` - ORM
- `psycopg2` - PostgreSQL adapter
- `redis` - Cache client
- `pydantic` - Data validation
- `python-jose` - JWT tokens
- `pillow` - Image processing
- `torch` - PyTorch for upscaling
- `realesrgan` - Real-ESRGAN model

#### 4. Configure Environment
```bash
# Check/edit .env
cat .env

# Key settings:
PORT=5001
DATABASE_URL=postgresql://upscale:password@localhost:5432/upscale
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
JWT_SECRET=your-secret-key-change-in-production
LOG_LEVEL=debug
```

#### 5. Create Required Directories
```bash
mkdir -p uploads temp /tmp/upscale/jobs
```

#### 6. Run Backend
```bash
python src/main.py
```

Expected output:
```
INFO:     Uvicorn running on http://0.0.0.0:5001 (Press CTRL+C to quit)
INFO:     Application startup complete
```

---

### Frontend Setup (React + Vite)

#### 1. Navigate to Frontend
```bash
cd packages/frontend
```

#### 2. Install Dependencies
```bash
npm install
```

**Key dependencies:**
- `react` - UI library
- `vite` - Build tool
- `typescript` - Type checking
- `tailwindcss` - Utility CSS
- `axios` - HTTP client
- `react-router-dom` - Routing
- `zustand` - State management
- `react-query` - Data fetching

#### 3. Configure Environment
```bash
# Create .env.local if needed
cat .env.local

# Key settings:
VITE_API_URL=http://localhost:5001/api
VITE_ENV=development
VITE_ENABLE_DEBUG=true
```

#### 4. Run Dev Server
```bash
npm run dev
```

Expected output:
```
  ➜  Local:   http://localhost:5173/
  ➜  Network: use --host to access
```

---

## 🏢 Building for Production

### Build Frontend
```bash
cd packages/frontend

# Build static files
npm run build

# Output: dist/ folder with production assets
```

### Build Backend
```bash
cd packages/backend

# No build needed - FastAPI runs Python directly
# For deployment, use Gunicorn:
pip install gunicorn
gunicorn -w 4 -k uvicorn.workers.UvicornWorker src.app:app --bind 0.0.0.0:5001
```

---

## 🔌 API Endpoints

### Authentication

#### Register User
```
POST /api/v1/auth/register
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "SecurePassword123"
}

Response: { "user_id": "...", "email": "..." }
```

#### Login
```
POST /api/v1/auth/login
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "SecurePassword123"
}

Response: { "access_token": "jwt_token", "token_type": "bearer" }
```

#### Logout
```
POST /api/v1/auth/logout
Authorization: Bearer <token>
```

### Jobs (Upscaling)

#### Create Upscaling Job
```
POST /api/v1/jobs/create
Authorization: Bearer <token>
Content-Type: multipart/form-data

Form Data:
  - file: <image/video file>
  - scale: 2|4|8 (upscale factor)
  - denoise: 0-3 (denoising level)

Response: { "job_id": "...", "status": "processing", ... }
```

#### List Jobs
```
GET /api/v1/jobs/
Authorization: Bearer <token>

Response: [ { "job_id": "...", "status": "completed", ... } ]
```

#### Get Job Status
```
GET /api/v1/jobs/{job_id}
Authorization: Bearer <token>

Response: { "job_id": "...", "status": "processing", "progress": 45 }
```

#### Download Result
```
GET /api/v1/jobs/{job_id}/download
Authorization: Bearer <token>

Response: Binary file (image/video)
```

#### Delete Job
```
DELETE /api/v1/jobs/{job_id}
Authorization: Bearer <token>
```

#### Health Check
```
GET /health

Response: { "status": "ok", "version": "1.0.0" }
```

---

## 📊 Database Models

### User
```python
- id: UUID
- email: str (unique)
- password_hash: str
- created_at: datetime
- updated_at: datetime
```

### Job
```python
- id: UUID
- user_id: UUID (foreign key)
- original_file_path: str
- output_file_path: str
- file_type: str (image|video)
- scale_factor: int (2|4|8)
- denoise_level: int (0-3)
- status: str (pending|processing|completed|failed)
- progress: float (0-100)
- error_message: str (nullable)
- created_at: datetime
- updated_at: datetime
- completed_at: datetime (nullable)
```

---

## 🧪 Testing

### Backend Tests
```bash
cd packages/backend

# Run all tests
pytest

# Run specific test file
pytest tests/test_auth.py -v

# With coverage
pytest --cov=src
```

### Frontend Tests
```bash
cd packages/frontend

# Run tests
npm run test

# Run with coverage
npm run test:cov
```

---

## 🔍 Troubleshooting

### Backend Issues

#### PostgreSQL Connection Error
```
Error: psycopg2.OperationalError: could not connect to server
```

**Solution:**
```bash
# Check PostgreSQL is running
psql -U upscale -d upscale -c "SELECT 1"

# Or restart with Docker
docker restart upscale-db
```

#### Redis Connection Error
```
Error: redis.exceptions.ConnectionError
```

**Solution:**
```bash
# Check Redis is running
redis-cli ping

# Or restart with Docker
docker restart upscale-redis
```

#### Port Already in Use
```
Error: Address already in use: ('0.0.0.0', 5001)
```

**Solution:**
```bash
# Kill process using port 5001
lsof -ti:5001 | xargs kill -9

# Or use different port
python src/main.py --port 5002
```

#### Missing Python Modules
```
Error: ModuleNotFoundError: No module named 'fastapi'
```

**Solution:**
```bash
# Reinstall requirements
pip install -r requirements.txt

# Or upgrade pip
pip install --upgrade pip
```

### Frontend Issues

#### Port Already in Use
```
Error: Port 5173 is in use
```

**Solution:**
```bash
# Kill process using port 5173
lsof -ti:5173 | xargs kill -9

# Or use different port
npm run dev -- --port 5174
```

#### Node Modules Issues
```
Error: Cannot find module '@react/...'
```

**Solution:**
```bash
# Clean install
rm -rf node_modules package-lock.json
npm install
```

#### API Connection Issues
```
Error: Failed to fetch from http://localhost:5001/api
```

**Solution:**
1. Verify backend is running: `http://localhost:5001/health`
2. Check `.env.local` has correct `VITE_API_URL`
3. Ensure CORS is enabled in backend

---

## 📝 Common Commands

### Backend
```bash
# Start development server
python src/main.py

# Run tests
pytest

# Check code style
flake8 src

# Format code
black src

# Activate venv
source venv/bin/activate

# Install new package
pip install <package-name>

# Generate requirements
pip freeze > requirements.txt
```

### Frontend
```bash
# Start dev server
npm run dev

# Build for production
npm run build

# Run production preview
npm run preview

# Run tests
npm run test

# Type check
npm run type-check

# Lint code
npm run lint
```

### Docker
```bash
# Start PostgreSQL
docker run -d -p 5432:5432 \
  -e POSTGRES_USER=upscale \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=upscale \
  postgres:15-alpine

# Start Redis
docker run -d -p 6379:6379 redis:7-alpine

# List running containers
docker ps

# Stop container
docker stop <container-id>

# View logs
docker logs <container-id>
```

---

## 🎯 Development Workflow

### 1. Backend Development
1. Modify files in `packages/backend/src/`
2. Backend auto-reloads with Uvicorn (reload=True)
3. Test changes via API docs: http://localhost:5001/docs

### 2. Frontend Development
1. Modify files in `packages/frontend/src/`
2. Frontend auto-refreshes with Vite HMR
3. See changes immediately in browser

### 3. Database Changes
1. Update models in `packages/backend/src/models.py`
2. Backend auto-creates tables on startup
3. For migrations, use Alembic (optional)

### 4. Testing
```bash
# Backend
cd packages/backend
pytest

# Frontend
cd packages/frontend
npm test
```

---

## 🚢 Deployment

### Docker Deployment
```bash
# Build Docker image
docker build -t upscale-api:latest packages/backend/

# Run container
docker run -d \
  -p 5001:5001 \
  -e DATABASE_URL=postgresql://user:pass@db:5432/upscale \
  -e REDIS_URL=redis://redis:6379/0 \
  upscale-api:latest
```

### Environment Variables for Production
```bash
# Backend
PORT=5001
API_ENV=production
DEBUG=false
WORKERS=4
DATABASE_URL=postgresql://user:pass@prod-db:5432/upscale
REDIS_URL=redis://prod-redis:6379/0
JWT_SECRET=<strong-secret-key>
ALLOWED_ORIGINS=["https://yourdomain.com"]

# Frontend
VITE_API_URL=https://yourdomain.com/api
VITE_ENV=production
```

---

## 📚 Additional Resources

- **FastAPI Docs:** https://fastapi.tiangolo.com/
- **React Docs:** https://react.dev/
- **Vite Docs:** https://vitejs.dev/
- **PostgreSQL Docs:** https://www.postgresql.org/docs/
- **Redis Docs:** https://redis.io/documentation/
- **Real-ESRGAN:** https://github.com/ai-forever/Real-ESRGAN

---

## 🤝 Contributing

1. Create a feature branch: `git checkout -b feature/my-feature`
2. Make changes and test locally
3. Commit with meaningful message: `git commit -m "feat: add my feature"`
4. Push and create a pull request

---

**Last Updated:** December 2026  
**Status:** Production Ready ✅
