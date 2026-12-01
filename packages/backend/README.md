# Backend API - AI Media Studio

FastAPI-based REST API for the AI Media Studio upscaling platform.

## Setup

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file
cp .env.example .env

# Update .env with your configuration
```

## Development

```bash
# Start development server
python main.py
```

The API will be available at `http://localhost:5001`

## Project Structure

```
src/
├── __init__.py
├── app.py           # FastAPI app factory
├── main.py          # Entry point
├── config.py        # Settings
├── db.py            # Database init
├── models.py        # SQLAlchemy models
├── schemas.py       # Pydantic schemas
├── utils.py         # Utilities
├── workers.py       # Celery workers
├── celery_app.py    # Celery config
└── routes/
    ├── __init__.py
    ├── auth.py      # Authentication
    └── jobs.py      # Job management
```

## API Endpoints

### Authentication (`/api/v1/auth/`)
- `POST /register` - Register new user
- `POST /login` - Login and get JWT token
- `POST /logout` - Logout

### Jobs (`/api/v1/jobs/`)
- `POST /create` - Create upscaling job (file upload)
- `GET /` - List user's jobs
- `DELETE /{job_id}` - Delete job
- `GET /{job_id}/download` - Download result

### Health Check
- `GET /health` - API status

## Database

The app uses SQLite by default (auto-initialized on startup).

```bash
# Access database
sqlite3 upscale.db

# Reset database
rm upscale.db
```

## Testing

```bash
# Run tests
pytest

# With coverage
pytest --cov=src

# Specific test file
pytest tests/test_filename_generation.py -v
```

## Deployment

```bash
# Production dependencies
pip install -r requirements-prod.txt

# Run with Gunicorn
gunicorn -w 4 -k uvicorn.workers.UvicornWorker src.app:app --bind 0.0.0.0:5001
```

## Environment Variables

See `.env.example` for all available configuration options.

Key variables:
- `API_PORT` - Server port (default: 5001)
- `DATABASE_URL` - Database connection (default: SQLite)
- `JWT_SECRET` - Secret for JWT signing (CHANGE IN PRODUCTION!)
- `MAX_FILE_SIZE_MB` - Max upload size (default: 5000MB)
- `ESRGAN_DEVICE` - CPU or CUDA for processing
