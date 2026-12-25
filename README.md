# AI Media Studio

Web app for upscaling images and videos. **FastAPI** + **Celery** backend, **React + Vite + TypeScript** frontend, and upscaling scripts in `scripts/` that the worker runs.

## Tech stack

- **Backend**: FastAPI, SQLAlchemy + Alembic, Celery with Redis (`packages/backend`)
- **Frontend**: React 18, Vite, TypeScript, Tailwind (`packages/frontend`)
- **Upscaling**: `scripts/image` and `scripts/video` (Pillow/FFmpeg in CPU mode, Real-ESRGAN MLX in GPU mode on Apple Silicon)
- **Storage**: local disk or any S3-compatible bucket (`STORAGE_BACKEND`)
- **Auth**: email and password, JWT access tokens with rotating refresh tokens

## Run everything with Docker

```bash
docker compose up --build
```

- API: http://localhost:5001 (docs at http://localhost:5001/docs)
- Frontend: http://localhost:8080

This starts Postgres, Redis, an S3-compatible store, the migrations, the API, a Celery worker, Celery beat and the frontend.

## Run locally without Docker

Requirements: Python 3.10+, Node 18+, FFmpeg, and Redis (only to process jobs).

### 1. Backend

```bash
cd packages/backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # optional; the defaults use SQLite

# API on http://localhost:5001
PYTHONPATH=. UPSCALE_MODE=cpu python -m uvicorn src.main:app --port 5001
```

Jobs are processed by a Celery worker, so start Redis and a worker in two more terminals:

```bash
redis-server
cd packages/backend && source venv/bin/activate
PYTHONPATH=. UPSCALE_MODE=cpu celery -A src.celery_app worker --loglevel=INFO
# optional: hourly cleanup of expired files
PYTHONPATH=. celery -A src.celery_app beat --loglevel=INFO
```

`UPSCALE_MODE=cpu` uses Pillow and FFmpeg and works anywhere. `UPSCALE_MODE=gpu` needs Apple Silicon and the Real-ESRGAN MLX setup (see `CPU_GPU_MODE_CONFIG.md`). The server reports its mode; it cannot be changed from the Settings page.

### 2. Frontend

```bash
cd packages/frontend
npm install
npm run dev                       # http://localhost:5173
```

The dev server talks to `http://localhost:5001/api/v1`. Set `VITE_API_URL` to use another API.

## Main flow

1. **Sign up** at the frontend (http://localhost:5173 in dev). The form takes an email and password and derives the username from the email. Google sign-in is also available when configured. New accounts get 30 welcome credits, which cover about one small job.
2. **Upload** a video (or image) on the Workspace page. Unsupported file types are rejected in the UI before upload.
3. **Pick a scale.** For video, 2x / 3x / 4x map to the 1080p / 2K / 4K output tiers, not literal multipliers.
4. **Watch progress** on the Processing page. A failed job stays there with a plain error message and a Retry button.
5. **Result.** The Results page previews the video. Use Download to save it.

Plan note: the free plan allows output up to 2K. 4x / 4K needs a paid plan.

The web session renews itself with the refresh token. Logging out revokes the refresh token on the server.

In CPU mode (`UPSCALE_MODE=cpu`) video is upscaled with FFmpeg Lanczos, not Real-ESRGAN.

### End-to-end test

Needs ffmpeg, Playwright, and a running API, Celery worker, Redis and the Vite dev server (`npm run dev` in `packages/frontend`).

```bash
cd packages/frontend
NODE_PATH=<dir containing playwright> node e2e/main-flow.spec.mjs
```

Optional environment overrides: `API`, `WEB`, `QA_DIR`, `EVIDENCE_DIR`, `PY`, `BACKEND_DIR`, `DATABASE_URL`, `WORKER_LOG`. The defaults assume a SQLite database at `/tmp/run/app.db` and a worker log at `/tmp/run/worker.log`, so set these to match your setup.

## Tests and checks

```bash
# Backend
cd packages/backend && pip install -r requirements-dev.txt
python -m pytest

# Frontend
cd packages/frontend
npx tsc --noEmit                  # type check
npx vitest run                    # unit tests
npm run build                     # type check + production build
```

## Project structure

```
packages/
  backend/
    src/
      app.py, main.py     FastAPI app and entry point
      config.py, db.py    settings and database
      models.py           SQLAlchemy models
      routes/             auth, jobs, uploads, billing, admin, ...
      processors/         wrappers around the upscaling scripts
      workers.py          Celery job tasks
      tasks.py            hourly cleanup task (Celery beat)
    alembic/              database migrations
    tests/                pytest suite
  frontend/
    src/pages/            Home, Workspace, Processing, Results, History, Settings, Admin
    src/services/api.ts   API client
scripts/                  image and video upscaling scripts
docker-compose.yml        full stack
```

## API

Interactive docs: http://localhost:5001/docs (OpenAPI at `/openapi.json`). Main endpoints under `/api/v1`:

- `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`
- `POST /jobs` (one file) and `POST /jobs/batch` (several files)
- `GET /jobs` (cursor pagination), `GET /jobs/{id}`, `POST /jobs/{id}/cancel`, `DELETE /jobs/{id}`
- `GET /jobs/{id}/download`
- `GET /jobs/credits/wallet`, `GET /jobs/credits/transactions`
- `GET /app/config` (features, limits and the server's processing mode)

Mobile client notes are in `packages/backend/docs/MOBILE_API.md`.

## Upscaling scales

| Type  | Free (not signed in) | Signed in (plan limits apply) |
|-------|----------------------|-------------------------------|
| Image | 2x (HD)              | 2x HD, 4x 2K, 8x 8K           |
| Video | 2x (1080p)           | 2x 1080p, 3x 2K, 4x 4K        |

## Configuration

Settings are read from environment variables or `packages/backend/.env`. See `packages/backend/.env.example` for the full list. Never commit `.env`.

## License

See the LICENSE file.
