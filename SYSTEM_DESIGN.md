# Upscale System Design - Complete Architecture

**Last Updated:** 2026-11-30  
**Project:** Upscale Video 4K - Multi-platform System  
**Author:** System Design

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [System Architecture](#system-architecture)
3. [Technology Stack](#technology-stack)
4. [Deployment Strategy](#deployment-strategy)
5. [Milestone 1: Web Application](#milestone-1-web-application)
6. [Milestone 2: Mobile Web](#milestone-2-mobile-web)
7. [Milestone 3: Native Mobile Apps](#milestone-3-native-mobile-apps)
8. [Implementation Roadmap](#implementation-roadmap)

---

## Executive Summary

This document outlines a complete system for deploying the upscale video processing engine as:
- **Web Application** (Milestone 1) - Desktop and responsive browser
- **Mobile Web** (Milestone 2) - Progressive Web App for mobile browsers
- **Native Mobile Apps** (Milestone 3) - iOS and Android with native API support

The system uses a **Backend-For-Frontend (BFF)** architecture with a shared REST/GraphQL API that all clients consume.

---

## System Architecture

### High-Level Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                           CLIENT LAYER                                │
├──────────────────┬──────────────────┬──────────────────────────────┤
│  Web Browser     │  Mobile Web      │  Native Mobile Apps          │
│  (React SPA)     │  (PWA/React)     │  (iOS, Android)              │
│  Monorepo        │  Monorepo        │  Separate Repo               │
│                  │                  │  (REST API calls only)       │
├──────────────────┴──────────────────┴──────────────────────────────┤
│                     API Gateway / Load Balancer                      │
├──────────────────────────────────────────────────────────────────┤
│                    BACKEND API LAYER                               │
│         (Node.js/Express or Python/FastAPI)                       │
│  ┌──────────────┬──────────────┬──────────────────────┐          │
│  │ Auth Service │ Upload Mgmt  │ Processing Queue     │          │
│  │ (JWT/OAuth)  │ (S3/Storage) │ (Redis/RabbitMQ)     │          │
│  └──────────────┴──────────────┴──────────────────────┘          │
├──────────────────────────────────────────────────────────────────┤
│                   PROCESSING LAYER                                │
│  ┌──────────────────────────────────────────────────┐            │
│  │  Upscale Worker Processes (Python)               │            │
│  │  - RealESRGAN processing                         │            │
│  │  - Video/Image upscaling                         │            │
│  │  - Format conversion                             │            │
│  └──────────────────────────────────────────────────┘            │
├──────────────────────────────────────────────────────────────────┤
│                  DATA & STORAGE LAYER                             │
│  ┌────────────┬────────────┬────────────┬──────────────┐         │
│  │ PostgreSQL │ S3 Storage │ Redis Cache│ File Storage │         │
│  │ (Users,    │ (Media)    │ (Sessions) │ (Temp Files) │         │
│  │  Jobs)     │            │            │              │         │
│  └────────────┴────────────┴────────────┴──────────────┘         │
└──────────────────────────────────────────────────────────────────┘
```

### Core Components

#### 1. **Backend API Service**
- **Language:** Node.js (Express/NestJS) or Python (FastAPI/Django)
- **Responsibilities:**
  - Authentication & Authorization
  - User management
  - Job/Task management (queue, status, results)
  - File upload/download coordination
  - Processing pipeline orchestration
  - WebSocket support for real-time updates

#### 2. **Processing Workers**
- **Language:** Python (existing codebase)
- **Responsibilities:**
  - Consume jobs from queue
  - Execute upscaling using RealESRGAN
  - Handle format conversions
  - Store results to cloud storage
  - Update job status

#### 3. **Storage Layer**
- **Database:** PostgreSQL (user data, job metadata, subscription info)
- **Object Storage:** AWS S3 or similar (source files, processed files)
- **Cache:** Redis (sessions, rate limiting, temporary data)
- **Queue:** Redis or RabbitMQ (job processing)

#### 4. **Client Applications**
- **Web (Milestone 1):** React/Vue SPA + responsive design
- **Mobile Web (Milestone 2):** PWA-optimized version or separate Next.js build
- **iOS App (Milestone 3):** React Native or SwiftUI
- **Android App (Milestone 3):** React Native or Kotlin

---

## Repository Structure (Monorepo vs Polyrepo)

### Recommended Approach: Hybrid

**Phase 1-2 (MVP + Mobile Web):** Monorepo
```
upscale-system/  ← Single Git repository
├── packages/
│   ├── backend/          ← Backend API (Node.js/Python)
│   │   ├── src/
│   │   ├── Dockerfile
│   │   └── package.json
│   ├── frontend/         ← Web App (React SPA)
│   │   ├── src/
│   │   ├── Dockerfile
│   │   └── package.json
│   └── shared/          ← Optional: Shared types/constants
│       ├── types.ts
│       └── constants.ts
├── docker-compose.yml    ← Local dev environment
├── package.json          ← Root workspace config
└── README.md
```

**Phase 3 (Native Mobile):** Add Separate Repos
```
upscale-system/  ← Backend + Web (unchanged)
│
mobile-app-rn/   ← React Native (iOS + Android)
│
mobile-app-ios/  ← Swift (optional, native only)
│
mobile-app-android/  ← Kotlin (optional, native only)
```

### Why This Approach?

#### Monorepo for Backend + Frontend ✅
- **Shared development**: `docker-compose up` runs everything
- **Shared types**: Frontend can import types from backend
- **Coordinated changes**: API changes reflected immediately in frontend
- **Single CI/CD pipeline**: Easier to test both together
- **Small team**: Less overhead for one person or small team
- **Easy to split later**: Can migrate to separate repos as team grows

#### Polyrepo for Mobile Apps ✅
- **Mobile communicates via REST API** - doesn't need backend source code
- **Independent releases**: Mobile can ship on different schedule (App Store/Play Store)
- **Separate tech stack**: Can use different languages (Swift, Kotlin, React Native)
- **Team independence**: Different teams can own mobile vs backend
- **Platform-specific concerns**: Build configuration, signing, certificates are different

### Key Insight: Mobile Only Needs the API

```
Mobile App does NOT need:
❌ Backend source code
❌ Backend database connection
❌ Shared TypeScript types (optional - generate from API spec)
❌ Backend package dependencies

Mobile App ONLY needs:
✅ REST API endpoint URLs
✅ API documentation (Swagger/OpenAPI)
✅ Authentication token format (JWT)
✅ Request/response schemas
```

### When to Migrate to Full Polyrepo

**Don't do it unless you have these conditions:**

| Condition | Monorepo OK | Need Polyrepo |
|-----------|-----------|---------------|
| **Team Size** | <10 people | 10+ engineers |
| **Microservices** | 2-3 services | 5+ services |
| **Release Cycles** | Same cadence | Different schedules |
| **Technology** | Shared stack | Multiple languages |
| **Code Sharing** | Common utilities | Minimal sharing |

For this project, **stay monorepo at MVP stage**. You can always split later.

---

## Technology Stack

### Backend (Recommended)

| Layer | Technology | Reasoning |
|-------|-----------|-----------|
| **API Framework** | Node.js + Express/NestJS | Fast, scalable, easy integration with existing Python workers |
| **Alternative API** | Python + FastAPI | Keeps everything in Python, good performance for async tasks |
| **Database** | PostgreSQL | Robust, relational data model fits job/user management |
| **Object Storage** | AWS S3 / DigitalOcean Spaces | Scalable, pay-as-you-go, global CDN options |
| **Queue System** | Redis (simple) or RabbitMQ (robust) | For job distribution to workers |
| **Cache** | Redis | Session storage, rate limiting, real-time data |
| **Job Scheduler** | Bull (Node.js) or Celery (Python) | Manages async job processing |

### Frontend (Recommended)

| Layer | Technology | Reasoning |
|-------|-----------|-----------|
| **Web Framework** | React or Vue.js | Strong ecosystem, component reuse across web/mobile |
| **State Management** | Redux, Zustand, or Pinia | Manage upload state, job status, auth |
| **Build Tool** | Vite or Next.js | Fast development, optimized production builds |
| **UI Library** | Material-UI, Tailwind CSS, Shadcn/ui | Pre-built components, responsive design |
| **Mobile Web** | React + PWA | Same codebase as web, offline capability |
| **Native Mobile** | React Native or Flutter | Code sharing between iOS/Android, faster development |

### DevOps & Deployment

| Tool | Purpose |
|------|---------|
| **Docker** | Containerization for consistent environments |
| **Docker Compose** | Local development with multiple services |
| **Kubernetes** | Orchestration for production (optional, start with Docker + Docker Compose) |
| **CI/CD** | GitHub Actions, GitLab CI, or AWS CodePipeline |
| **Monitoring** | Prometheus, Grafana, Sentry for error tracking |
| **Logging** | ELK Stack or LogRocket for frontend |

---

## Deployment Strategy

### Is Docker Necessary?

**Short Answer:** Not strictly necessary for MVP, but highly recommended for scaling.

#### Without Docker (Simple Deployment)
- ✅ Faster initial deployment
- ✅ Lower overhead for simple setups
- ❌ Harder to scale workers
- ❌ Environment inconsistency (dev ≠ prod)
- ❌ Difficult version management

#### With Docker (Recommended)
- ✅ Consistent across dev/staging/production
- ✅ Easy to scale workers horizontally
- ✅ Simple local development with Docker Compose
- ✅ Easier CI/CD integration
- ✅ Better resource isolation

**Recommendation:** Use Docker from the start. It adds minimal complexity but provides significant benefits for multi-service systems.

### Deployment Options by Milestone

#### Milestone 1: Web (MVP Phase)
**Deployment Target:** Single server or container platform

| Option | Cost | Complexity | Recommendation |
|--------|------|-----------|-----------------|
| **Heroku** | $50-200/month | Very Low | ✅ **Best for MVP** |
| **Railway.app** | $5-50+/month | Low | ✅ Good alternative |
| **Render** | Free-$500/month | Low | ✅ Good alternative |
| **DigitalOcean App Platform** | $12-500+/month | Low | ✅ Docker-friendly |
| **AWS (EC2 + RDS)** | $20-500+/month | Medium | ⚠️ Overkill for MVP |
| **Self-hosted VPS** | $5-50/month | High | ⚠️ Needs DevOps skills |

**MVP Recommendation:** **Heroku** or **Railway** with:
- Single dyno/container for API
- PostgreSQL database add-on
- Redis add-on for queue
- S3 for file storage

#### Milestone 2 & 3: Scaling
Migrate to Kubernetes or container platform:
- **AWS ECS** (Elastic Container Service)
- **Google Cloud Run**
- **DigitalOcean Kubernetes**
- **Self-hosted Kubernetes (k3s)**

---

## Milestone 1: Web Application

### 🎯 Goal
Deploy a production-ready web application allowing users to upload videos/images and receive upscaled outputs.

### Duration: 6-8 weeks

### Phase 1.1: Backend API Setup (Weeks 1-2)

#### Step 1: Choose API Framework

**Option A: Node.js + Express** (Recommended for speed)
```bash
# Initialize
npm init -y
npm install express cors dotenv multer pg redis bull
npm install -D typescript ts-node nodemon @types/node

# Project structure
backend/
├── src/
│   ├── config/
│   │   └── database.ts
│   │   └── redis.ts
│   │   └── aws.ts
│   ├── middleware/
│   │   └── auth.ts
│   │   └── errorHandler.ts
│   ├── controllers/
│   │   ├── authController.ts
│   │   ├── uploadController.ts
│   │   └── jobController.ts
│   ├── services/
│   │   ├── authService.ts
│   │   ├── processingService.ts
│   │   └── storageService.ts
│   ├── routes/
│   │   └── api.ts
│   └── app.ts
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

**Option B: Python + FastAPI** (If staying in Python)
```bash
# Initialize
pip install fastapi uvicorn sqlalchemy psycopg2-binary redis celery python-multipart python-dotenv

# Project structure
backend/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── models.py
│   ├── schemas.py
│   ├── api/
│   │   ├── auth.py
│   │   ├── upload.py
│   │   └── jobs.py
│   ├── services/
│   │   ├── auth.py
│   │   ├── processing.py
│   │   └── storage.py
│   └── workers/
│       └── upscale_worker.py
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

#### Step 2: Setup Docker & Local Environment

**docker-compose.yml** (Node.js example)
```yaml
version: '3.8'

services:
  api:
    build: ./backend
    ports:
      - "5000:5000"
    environment:
      DATABASE_URL: postgresql://user:password@db:5432/upscale
      REDIS_URL: redis://redis:6379
      AWS_S3_BUCKET: upscale-files
    depends_on:
      - db
      - redis
    volumes:
      - ./backend:/app
    command: npm run dev

  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: user
      POSTGRES_PASSWORD: password
      POSTGRES_DB: upscale
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  worker:
    build: ./worker
    environment:
      DATABASE_URL: postgresql://user:password@db:5432/upscale
      REDIS_URL: redis://redis:6379
      AWS_S3_BUCKET: upscale-files
    depends_on:
      - db
      - redis
    volumes:
      - ./worker:/app
    command: python worker.py

volumes:
  postgres_data:
```

**Local development:**
```bash
# Start all services
docker-compose up -d

# Check logs
docker-compose logs -f api

# Stop all
docker-compose down
```

#### Step 3: Database Schema

**Core Tables:**
```sql
-- Users table
CREATE TABLE users (
  id SERIAL PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  username VARCHAR(255) UNIQUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  subscription_tier VARCHAR(50) DEFAULT 'free',
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Jobs/Tasks table
CREATE TABLE jobs (
  id UUID PRIMARY KEY,
  user_id INTEGER REFERENCES users(id),
  status VARCHAR(50) DEFAULT 'pending', -- pending, processing, completed, failed
  input_file_url TEXT,
  output_file_url TEXT,
  processing_type VARCHAR(50), -- video_upscale, image_upscale
  upscale_factor INTEGER, -- 2x, 3x, 4x
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  started_at TIMESTAMP,
  completed_at TIMESTAMP,
  error_message TEXT,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- File uploads table
CREATE TABLE files (
  id UUID PRIMARY KEY,
  user_id INTEGER REFERENCES users(id),
  filename VARCHAR(255),
  file_size BIGINT,
  file_type VARCHAR(50), -- image, video
  s3_key TEXT UNIQUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes
CREATE INDEX idx_jobs_user_id ON jobs(user_id);
CREATE INDEX idx_jobs_status ON jobs(status);
CREATE INDEX idx_files_user_id ON files(user_id);
```

#### Step 4: Core API Endpoints

**Authentication:**
```
POST /api/auth/register        - Register new user
POST /api/auth/login           - Login, return JWT token
POST /api/auth/refresh         - Refresh expired token
POST /api/auth/logout          - Logout
```

**Upload & Processing:**
```
POST /api/upload               - Upload file, return file_id
POST /api/jobs                 - Create upscaling job
GET  /api/jobs/{id}            - Get job status
GET  /api/jobs                 - List user's jobs
DELETE /api/jobs/{id}          - Cancel job
GET  /api/jobs/{id}/download   - Download result
```

**User:**
```
GET  /api/users/profile        - Get user profile
PUT  /api/users/profile        - Update profile
GET  /api/users/stats          - Usage statistics
```

#### Step 5: Job Processing Pipeline

**Queue & Worker Setup (Node.js + Bull):**

```javascript
// queue.js
import Queue from 'bull';
import axios from 'axios';

const upscaleQueue = new Queue('upscale-jobs', {
  redis: {
    host: process.env.REDIS_HOST,
    port: process.env.REDIS_PORT
  }
});

// Process jobs
upscaleQueue.process(async (job) => {
  const { jobId, inputUrl, upscaleFactor } = job.data;
  
  try {
    // Download from S3
    // Send to Python worker
    // Poll for completion
    // Upload results back to S3
    // Update DB
    return { success: true };
  } catch (error) {
    throw error; // Trigger retry
  }
});

// Listen to events
upscaleQueue.on('completed', async (job) => {
  console.log(`Job ${job.id} completed`);
});

upscaleQueue.on('failed', async (job, err) => {
  console.log(`Job ${job.id} failed: ${err.message}`);
});
```

---

### Phase 1.2: Frontend Setup (Weeks 2-3)

#### Step 1: Create React App

```bash
# Option A: Vite (Recommended - faster)
npm create vite@latest upscale-web -- --template react-ts
cd upscale-web
npm install

# Option B: Next.js (If you want file-based routing + SSR)
npx create-next-app@latest upscale-web --typescript --tailwind

# Core dependencies
npm install axios zustand react-router-dom react-query @tanstack/react-query
npm install -D tailwindcss postcss autoprefixer
npm install uuid react-hot-toast
```

#### Step 2: Project Structure

```
frontend/
├── src/
│   ├── components/
│   │   ├── Upload/
│   │   │   ├── UploadZone.tsx
│   │   │   └── UploadProgress.tsx
│   │   ├── JobList/
│   │   │   └── JobCard.tsx
│   │   ├── Navbar.tsx
│   │   └── Layout.tsx
│   ├── pages/
│   │   ├── Login.tsx
│   │   ├── Register.tsx
│   │   ├── Dashboard.tsx
│   │   ├── Upload.tsx
│   │   └── JobDetail.tsx
│   ├── services/
│   │   ├── api.ts
│   │   └── auth.ts
│   ├── store/
│   │   ├── authStore.ts
│   │   └── jobStore.ts
│   ├── types/
│   │   └── index.ts
│   ├── App.tsx
│   └── main.tsx
├── Dockerfile
├── nginx.conf (for production)
├── docker-compose.yml
└── package.json
```

#### Step 3: Key Pages & Components

**Login/Register Page:**
- Simple form with email/password
- JWT token storage in localStorage/sessionStorage
- Redirect to dashboard on success

**Upload Page:**
- Drag-and-drop file upload zone
- Progress indicator
- File type validation (video/image)
- Max file size limit display

**Dashboard:**
- List of all user's jobs
- Real-time status updates (polling or WebSocket)
- Download completed files
- Cancel pending jobs

**Job Detail Page:**
- Detailed job information
- Processing logs
- Download/share options
- Original vs upscaled preview (if thumbnail available)

#### Step 4: API Service Layer

```typescript
// services/api.ts
import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:5000/api';

const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Add token to requests
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Handle token refresh
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401) {
      // Redirect to login
      localStorage.clear();
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export const authAPI = {
  register: (email: string, password: string) =>
    api.post('/auth/register', { email, password }),
  login: (email: string, password: string) =>
    api.post('/auth/login', { email, password }),
};

export const jobsAPI = {
  createJob: (fileId: string, upscaleFactor: number) =>
    api.post('/jobs', { fileId, upscaleFactor }),
  getJobs: () => api.get('/jobs'),
  getJobStatus: (jobId: string) => api.get(`/jobs/${jobId}`),
  downloadResult: (jobId: string) =>
    api.get(`/jobs/${jobId}/download`, { responseType: 'blob' }),
};

export const uploadAPI = {
  uploadFile: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (progressEvent) => {
        // Return progress for UI feedback
        return Math.round((progressEvent.loaded * 100) / progressEvent.total);
      },
    });
  },
};

export default api;
```

#### Step 5: Styling & UI

**TailwindCSS Setup:**
```bash
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
```

**Example Component (UploadZone):**
```tsx
import React, { useState } from 'react';
import { uploadAPI, jobsAPI } from '@/services/api';

export const UploadZone: React.FC = () => {
  const [isDragging, setIsDragging] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [upscaleFactor, setUpscaleFactor] = useState(2);

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    
    const files = e.dataTransfer.files;
    if (files.length > 0) {
      await handleUpload(files[0]);
    }
  };

  const handleUpload = async (file: File) => {
    try {
      setIsLoading(true);
      const uploadRes = await uploadAPI.uploadFile(file);
      const { fileId } = uploadRes.data;
      
      const jobRes = await jobsAPI.createJob(fileId, upscaleFactor);
      // Redirect to job detail or show success
    } catch (error) {
      console.error('Upload failed:', error);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div
      onDrop={handleDrop}
      onDragOver={(e) => {
        e.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      className={`border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition ${
        isDragging ? 'border-blue-500 bg-blue-50' : 'border-gray-300'
      }`}
    >
      <p className="text-lg font-medium mb-4">
        {isDragging ? 'Drop files here' : 'Drag & drop files here'}
      </p>
      <input
        type="file"
        onChange={(e) => e.target.files && handleUpload(e.target.files[0])}
        className="hidden"
        accept="video/*,image/*"
      />
      <button
        onClick={() => document.querySelector('input[type="file"]')?.click()}
        className="px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
      >
        Choose Files
      </button>
    </div>
  );
};
```

---

### Phase 1.3: Deployment (Week 4)

#### Option A: Deploy to Heroku (Recommended for MVP)

**Step 1: Prepare for Deployment**

```bash
# Backend Dockerfile
cat > backend/Dockerfile << 'EOF'
FROM node:18-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --only=production
COPY . .
EXPOSE 5000
CMD ["npm", "start"]
EOF

# Frontend Dockerfile
cat > frontend/Dockerfile << 'EOF'
FROM node:18-alpine as builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
EOF

# Frontend nginx.conf
cat > frontend/nginx.conf << 'EOF'
server {
  listen 80;
  root /usr/share/nginx/html;
  index index.html;

  location / {
    try_files $uri $uri/ /index.html;
  }

  location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg)$ {
    expires 1y;
    add_header Cache-Control "public, immutable";
  }
}
EOF
```

**Step 2: Heroku Setup**

```bash
# Install Heroku CLI
brew tap heroku/brew && brew install heroku

# Login
heroku login

# Create apps
heroku create upscale-api --buildpack heroku/nodejs
heroku create upscale-web --buildpack heroku/docker

# Set environment variables
heroku config:set -a upscale-api DATABASE_URL=postgresql://...
heroku config:set -a upscale-api REDIS_URL=redis://...
heroku config:set -a upscale-api AWS_ACCESS_KEY_ID=...
heroku config:set -a upscale-api AWS_SECRET_ACCESS_KEY=...
heroku config:set -a upscale-api AWS_S3_BUCKET=upscale-files

# Deploy
git push heroku main

# Monitor
heroku logs -a upscale-api -f
heroku logs -a upscale-web -f
```

#### Option B: Deploy to Railway.app

```bash
# Install Railway CLI
npm i -g @railway/cli

# Login
railway login

# Initialize project
railway init

# Link services and deploy
railway up

# Check environment
railway env
```

---

### Phase 1.4: Testing & Optimization (Week 4-5)

#### Step 1: Automated Testing

**Backend Unit Tests:**
```bash
npm install -D jest @types/jest ts-jest
npm install -D supertest @types/supertest
```

**Frontend Component Tests:**
```bash
npm install -D vitest @testing-library/react @testing-library/jest-dom
```

#### Step 2: Performance Optimization

- Implement response caching
- Add CDN for static files (CloudFlare)
- Optimize database queries
- Add request rate limiting

#### Step 3: Security Hardening

- Add CORS configuration
- Implement CSRF protection
- Sanitize file uploads
- Add request validation
- Implement rate limiting
- Use environment variables properly

---

## Milestone 2: Mobile Web

### Duration: 2-3 weeks

### Implementation Strategy

**Option A: PWA Enhancement**
1. Add service worker support
2. Offline capability
3. Home screen installation
4. Push notifications

**Option B: Separate Mobile Build**
1. Responsive mobile-first design
2. Touch-optimized UI
3. Separate deployment (optional)

**Recommended:** Option A (PWA) - Maximum code reuse

### Key Changes

```typescript
// vite.config.ts with PWA support
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'Upscale Video',
        short_name: 'Upscale',
        icons: [
          { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
        ],
        theme_color: '#ffffff',
      },
    }),
  ],
});
```

---

## Milestone 3: Native Mobile Apps

### Duration: 8-12 weeks (after Milestone 1 & 2)

### Important: Mobile Uses Separate Repository

Mobile apps communicate with the backend via REST API only. They should live in **separate git repositories**.

```
upscale-system/              ← Backend + Web (Monorepo)
├── packages/
│   ├── backend/
│   └── frontend/

mobile-app-rn/               ← React Native (Separate Repo)
├── ios/
├── android/
├── src/
├── app.json
├── eas.json
└── package.json

mobile-app-ios/              ← Swift (Optional, Separate Repo)
mobile-app-android/          ← Kotlin (Optional, Separate Repo)
```

### Why Separate Repo?

✅ **Different deployment pipeline** - App Store & Play Store releases
✅ **Independent release cycle** - Don't need to coordinate with backend
✅ **Different tech stack** - Can use Swift, Kotlin, or React Native
✅ **Team independence** - Mobile team can work independently
✅ **Source isolation** - Mobile source separate from backend

### Communicating with Backend

Mobile apps call the same REST API as the web app:

```typescript
// Mobile app API service (same interface as web)
const API_BASE = 'https://api.upscale.app';

export const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
});

// Use same endpoints as web
// POST /api/auth/login
// POST /api/upload
// POST /api/jobs
// etc.
```

### Technology Choice

**Option A: React Native** (Recommended for MVP)
- Code sharing principles with web team
- Single codebase for iOS + Android
- Faster time to market
- 70-80% code reuse with web

**Option B: Native Development**
- iOS: SwiftUI
- Android: Kotlin
- Best performance
- Best user experience per platform
- Longer development time

**Recommendation:** Start with React Native, migrate to native later if needed

### React Native Project Structure

```
mobile-app-rn/
├── src/
│   ├── screens/
│   │   ├── auth/
│   │   │   ├── LoginScreen.tsx
│   │   │   └── RegisterScreen.tsx
│   │   ├── main/
│   │   │   ├── DashboardScreen.tsx
│   │   │   ├── UploadScreen.tsx
│   │   │   └── JobDetailScreen.tsx
│   │   └── RootNavigator.tsx
│   ├── components/
│   │   ├── UploadZone.tsx
│   │   ├── JobCard.tsx
│   │   └── Button.tsx
│   ├── services/
│   │   ├── api.ts
│   │   └── auth.ts
│   ├── store/
│   │   ├── authStore.ts
│   │   └── jobStore.ts
│   ├── types/
│   │   └── index.ts
│   └── App.tsx
├── ios/
├── android/
├── app.json
├── eas.json
├── Dockerfile (for CI/CD)
└── package.json
```

### Development Setup

#### Option A: Expo (Simplest, Recommended)
```bash
# Create project
npx create-expo-app mobile-app-rn
cd mobile-app-rn

# Install dependencies
npm install expo-camera expo-file-system expo-notifications axios zustand
npm install @react-navigation/native @react-navigation/stack react-native-screens

# Start development
npm start

# Run on simulator/device
# Press 'i' for iOS or 'a' for Android
```

#### Option B: React Native CLI (More control)
```bash
# Create project
npx react-native init mobile-app-rn --version 0.74.0

# Install dependencies
npm install react-native-camera react-native-fs axios zustand
npm install @react-navigation/native @react-navigation/stack

# Start Metro bundler
npm start

# In another terminal, run on simulator
npx react-native run-ios      # iOS
npx react-native run-android  # Android
```

### Key Features

1. **Camera/Gallery Upload**
   - Direct camera capture or gallery selection
   - File picker integration
   - Preview before upload

2. **Background Processing**
   - Upload while user does other tasks
   - Background task handling
   - Resume on app restart

3. **Offline Queue**
   - Queue jobs when offline
   - Sync when connection restored
   - Local storage of pending jobs

4. **Push Notifications**
   - Notify when job completes
   - Track multiple jobs
   - Deep linking to job details

5. **Local Caching**
   - Cache recent jobs
   - Cache thumbnails
   - Reduce API calls

### Example: Upload Screen (React Native)

```typescript
import React, { useState } from 'react';
import { View, Button, Image, ActivityIndicator } from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import { apiClient } from '../services/api';

export const UploadScreen = () => {
  const [image, setImage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [upscaleFactor, setUpscaleFactor] = useState(2);

  const pickImage = async () => {
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      allowsEditing: true,
      quality: 1,
    });

    if (!result.canceled) {
      setImage(result.assets[0].uri);
    }
  };

  const handleUpload = async () => {
    if (!image) return;

    try {
      setLoading(true);
      const formData = new FormData();
      formData.append('file', {
        uri: image,
        type: 'image/jpeg',
        name: 'upload.jpg',
      } as any);

      const uploadRes = await apiClient.post('/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      const { fileId } = uploadRes.data;
      await apiClient.post('/jobs', {
        fileId,
        upscaleFactor,
      });

      // Navigate to job detail or success screen
    } catch (error) {
      console.error('Upload failed:', error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={{ flex: 1, padding: 20 }}>
      {image && <Image source={{ uri: image }} style={{ width: 200, height: 200 }} />}
      <Button title="Pick Image" onPress={pickImage} />
      <Button
        title="Upload & Upscale"
        onPress={handleUpload}
        disabled={!image || loading}
      />
      {loading && <ActivityIndicator size="large" />}
    </View>
  );
};
```

### Building for App Store/Play Store

#### iOS (App Store)

```bash
# Build with Expo (easiest)
eas build --platform ios

# Or native build
cd ios
pod install
cd ..
xcode-select --install
open ios/mobile-app-rn.xcworkspace

# In Xcode:
# 1. Select team
# 2. Set bundle identifier
# 3. Product > Archive
# 4. Distribute to App Store
```

#### Android (Play Store)

```bash
# Build with Expo
eas build --platform android

# Or native build
cd android
./gradlew assembleRelease

# Sign APK
jarsigner -verbose -sigalg SHA1withRSA -digestalg SHA1 \
  -keystore my-release-key.jks \
  app/build/outputs/apk/release/app-release-unsigned.apk \
  alias_name

# Align APK
zipalign -v 4 app-release-unsigned.apk app-release.apk

# Upload to Google Play Console
```

### CI/CD for Mobile

```yaml
# .github/workflows/mobile-build.yml
name: Mobile Build

on:
  push:
    branches: [main]

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Setup Node
        uses: actions/setup-node@v3
        with:
          node-version: 18
      
      - name: Install dependencies
        run: npm ci
      
      - name: Build Android
        run: eas build --platform android --non-interactive
      
      - name: Build iOS
        run: eas build --platform ios --non-interactive
```

---

## Implementation Roadmap

### Timeline Overview

```
Week 1-2:    Backend Setup + Database
Week 2-3:    Frontend Core Pages
Week 3-4:    API Integration
Week 4-5:    Testing & Deployment
Week 5-6:    Post-Launch Polish

Milestone 1 Total: 6 weeks (MVP)

Week 7-8:    Mobile Web PWA
Week 9-12:   Native Mobile Apps
```

### Detailed Week-by-Week Checklist

#### Week 1: Backend Foundation
- [ ] Choose API framework (Node.js or Python)
- [ ] Setup Docker & Docker Compose
- [ ] Create PostgreSQL schema
- [ ] Setup Redis cache
- [ ] Implement authentication (JWT)
- [ ] Create basic API scaffolding

#### Week 2: Backend Features
- [ ] Upload endpoint with S3 integration
- [ ] Job creation and queue setup
- [ ] Job status tracking
- [ ] Worker process integration
- [ ] Error handling & logging

#### Week 3: Frontend Core
- [ ] Setup React with Vite/Next.js
- [ ] Create authentication pages
- [ ] Build upload component
- [ ] Create dashboard page
- [ ] Setup API service layer

#### Week 4: Integration & Polish
- [ ] Connect frontend to backend
- [ ] Real-time job status updates
- [ ] File download functionality
- [ ] Error handling UI
- [ ] Loading states and animations

#### Week 5: Testing & Security
- [ ] Unit tests for critical paths
- [ ] Integration tests
- [ ] Security audit
- [ ] Performance optimization
- [ ] Rate limiting implementation

#### Week 6: Deployment
- [ ] Database backup strategy
- [ ] SSL/TLS setup
- [ ] CI/CD pipeline
- [ ] Monitoring setup
- [ ] Production deployment

---

## Development Best Practices

### Code Organization
- Keep API requests in service layer
- Use env variables for config
- Separate business logic from UI
- Use TypeScript for type safety

### Version Control
```bash
# Branch strategy
main                 # Production
├── staging          # Pre-production
└── develop          # Development

# Commit message format
feat: Add upload progress indicator
fix: Handle empty job list
docs: Update API documentation
```

### Database Migrations
```bash
# Keep track of schema changes
migrations/
├── 001_initial_schema.sql
├── 002_add_user_subscription.sql
└── 003_add_job_logs.sql
```

### Environment Management
```env
# .env.local (development)
VITE_API_URL=http://localhost:5000/api
VITE_ENV=development

# .env.production
VITE_API_URL=https://api.upscale.app
VITE_ENV=production
```

---

## Scaling Considerations

### For 100s of Users
- Current setup is sufficient
- Monitor database performance
- Setup basic monitoring

### For 1000s of Users
- Implement database read replicas
- Add CDN for media files
- Horizontal scaling of workers
- Implement caching layer

### For 10,000+ Users
- Migrate to microservices
- Kubernetes orchestration
- Multi-region deployment
- Advanced monitoring & alerting

---

## Cost Estimation

### Monthly costs (MVP phase)

| Service | Cost | Notes |
|---------|------|-------|
| **Heroku Dynos** | $50 | 2x Standard (API + Worker) |
| **PostgreSQL** | $50 | Standard plan on Heroku |
| **Redis** | $15 | Heroku add-on |
| **AWS S3** | $5-50 | Depends on storage |
| **CloudFlare** | Free | CDN for static files |
| **Domain** | $12/year | domain.com or similar |
| **Total** | **$120-200/month** | |

### As you scale
- Kubernetes: +$100-500/month
- Database clusters: +$100-500/month
- Monitoring/APM: +$50-200/month
- Load balancing: +$50-100/month

---

## Appendix: Quick Start Commands

### Initial Monorepo Setup

```bash
# 1. Create monorepo structure
mkdir upscale-system
cd upscale-system
git init

# 2. Create workspace config (using pnpm or yarn)
cat > pnpm-workspace.yaml << 'EOF'
packages:
  - 'packages/*'
EOF

# 3. Create root package.json
cat > package.json << 'EOF'
{
  "name": "upscale-system",
  "version": "1.0.0",
  "private": true,
  "scripts": {
    "dev": "docker-compose up -d",
    "stop": "docker-compose down",
    "logs": "docker-compose logs -f"
  }
}
EOF

# 4. Create docker-compose.yml (see example below)
# 5. Initialize backend and frontend packages
mkdir -p packages/{backend,frontend}
```

### Backend Setup (Monorepo)
```bash
cd packages/backend
npm init -y
npm install express cors dotenv multer pg redis bull axios
npm install -D typescript ts-node nodemon @types/node

# Create .env
cat > .env << 'EOF'
PORT=5000
DATABASE_URL=postgresql://user:password@db:5432/upscale
REDIS_URL=redis://redis:6379
NODE_ENV=development
JWT_SECRET=your-secret-key
AWS_S3_BUCKET=upscale-files
EOF

# Copy Dockerfile
cp /path/to/Dockerfile.backend ./Dockerfile
```

### Frontend Setup (Monorepo)
```bash
cd packages/frontend

# Create with Vite
npm create vite@latest . -- --template react-ts
npm install

# Install dependencies
npm install axios zustand react-router-dom @tanstack/react-query uuid react-hot-toast
npm install -D tailwindcss postcss autoprefixer

# Setup Tailwind
npx tailwindcss init -p

# Create .env.local
cat > .env.local << 'EOF'
VITE_API_URL=http://localhost:5000/api
VITE_ENV=development
EOF

# Copy Dockerfile and nginx.conf
cp /path/to/Dockerfile.frontend ./Dockerfile
cp /path/to/nginx.conf ./nginx.conf
```

### Complete docker-compose.yml (Root)
```yaml
version: '3.8'

services:
  api:
    build: ./packages/backend
    ports:
      - "5000:5000"
    environment:
      DATABASE_URL: postgresql://upscale:password@db:5432/upscale
      REDIS_URL: redis://redis:6379
      NODE_ENV: development
      JWT_SECRET: dev-secret-key
      AWS_S3_BUCKET: upscale-files
    depends_on:
      - db
      - redis
    volumes:
      - ./packages/backend/src:/app/src
    command: npm run dev
    networks:
      - upscale

  frontend:
    build: ./packages/frontend
    ports:
      - "5173:5173"
    environment:
      VITE_API_URL: http://localhost:5000/api
    depends_on:
      - api
    volumes:
      - ./packages/frontend/src:/app/src
    command: npm run dev
    networks:
      - upscale

  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: upscale
      POSTGRES_PASSWORD: password
      POSTGRES_DB: upscale
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    networks:
      - upscale

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    networks:
      - upscale

  worker:
    build: ./worker  # Your existing Python upscaler
    environment:
      DATABASE_URL: postgresql://upscale:password@db:5432/upscale
      REDIS_URL: redis://redis:6379
    depends_on:
      - db
      - redis
    volumes:
      - ./worker:/app
    command: python worker.py
    networks:
      - upscale

volumes:
  postgres_data:

networks:
  upscale:
    driver: bridge
```

### Local Development Workflow

```bash
# Start everything (from root directory)
docker-compose up -d

# Check logs
docker-compose logs -f api      # Backend logs
docker-compose logs -f frontend # Frontend logs
docker-compose logs -f worker   # Worker logs

# Access services
# Frontend: http://localhost:5173
# Backend: http://localhost:5000
# API Docs: http://localhost:5000/api/docs (if Swagger enabled)

# Stop everything
docker-compose down

# Stop and remove data
docker-compose down -v
```

### Local Testing

```bash
# 1. Register a user
curl -X POST http://localhost:5000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email":"test@example.com",
    "password":"test123"
  }'

# 2. Login
curl -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email":"test@example.com",
    "password":"test123"
  }'

# 3. Open frontend
# Open http://localhost:5173 in browser

# 4. Test upload
# Use the UI to upload a file
```

### Production Deployment

#### Deploy Backend to Heroku
```bash
# Create Heroku app
heroku create upscale-api --buildpack heroku/nodejs

# Set environment variables
heroku config:set -a upscale-api DATABASE_URL=postgresql://...
heroku config:set -a upscale-api REDIS_URL=redis://...
heroku config:set -a upscale-api JWT_SECRET=production-secret
heroku config:set -a upscale-api AWS_S3_BUCKET=upscale-prod
heroku config:set -a upscale-api AWS_ACCESS_KEY_ID=...
heroku config:set -a upscale-api AWS_SECRET_ACCESS_KEY=...

# Deploy from packages/backend
cd packages/backend
git push heroku main
```

#### Deploy Frontend to Heroku/Railway
```bash
# Create Heroku app
heroku create upscale-web --buildpack heroku/docker

# Set environment variables
heroku config:set -a upscale-web VITE_API_URL=https://upscale-api.herokuapp.com/api

# Deploy
cd packages/frontend
git push heroku main
```

#### Deploy Mobile App (Future)
```bash
# Mobile apps go in separate repos
# See Milestone 3 for details

# React Native:
# - Build for iOS: eas build --platform ios
# - Build for Android: eas build --platform android

# Or native:
# - iOS: Xcode build and App Store Connect
# - Android: Android Studio and Google Play Console
```

---

## Resources & References

### Documentation
- [Express.js Documentation](https://expressjs.com/)
- [React Documentation](https://react.dev/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)
- [AWS S3 Guide](https://docs.aws.amazon.com/s3/)
- [Heroku Deployment Guide](https://devcenter.heroku.com/)

### Libraries & Tools
- **API**: Express, NestJS, FastAPI
- **Frontend**: React, Vite, Next.js
- **Database**: PostgreSQL, Redis
- **Storage**: AWS S3, DigitalOcean Spaces
- **Testing**: Jest, Vitest, React Testing Library
- **Deployment**: Docker, Heroku, Railway, AWS

### Learning Resources
- System Design Primer
- Node.js Best Practices
- React Patterns & Best Practices
- PostgreSQL Performance Tuning

---

## Document Metadata

| Property | Value |
|----------|-------|
| **Status** | Final - Ready for Implementation |
| **Last Updated** | 2026-11-30 |
| **Architecture** | Monorepo (Backend + Frontend) + Polyrepo (Mobile) |
| **MVP Deployment** | Heroku / Railway |
| **Initial Timeline** | 6-8 weeks (Milestone 1) |
| **Owner** | Development Team |
| **Key Decision** | Mobile apps communicate via REST API in separate repos |

## Key Architecture Decisions

✅ **Decision 1: Monorepo for Backend + Frontend**
- Backend (Node.js/Python) + Frontend (React) in single repo
- Use `docker-compose` for local development
- Single CI/CD pipeline for coordinated releases

✅ **Decision 2: Polyrepo for Mobile Apps**
- Mobile apps (iOS/Android/React Native) in separate repos
- Communicate via REST API only
- Independent release cycles (App Store / Play Store)

✅ **Decision 3: Docker from the Start**
- Consistent dev/staging/prod environments
- Easy to scale workers horizontally
- Simplifies CI/CD integration

✅ **Decision 4: Heroku/Railway for MVP**
- Low setup complexity
- Built-in PostgreSQL and Redis add-ons
- Easy to migrate to Kubernetes later

