# Upscale System - Monorepo Setup

This is a monorepo containing the Backend API and Frontend Web App for the Upscale Video 4K system.

## 📁 Project Structure

```
upscale-system/
├── packages/
│   ├── backend/          # Node.js + Express API
│   │   ├── src/
│   │   ├── Dockerfile
│   │   ├── package.json
│   │   └── tsconfig.json
│   └── frontend/         # React + Vite Web App
│       ├── src/
│       ├── Dockerfile
│       ├── package.json
│       ├── vite.config.ts
│       └── tailwind.config.ts
├── docker-compose.yml    # Local dev environment
├── package.json          # Monorepo root config
└── .env                  # Environment variables
```

## 🚀 Quick Start

### 1. Prerequisites

- **Docker** and **Docker Compose** installed
- **Node.js 18+** (for local development without Docker)
- **npm** or **pnpm**

### 2. Setup

```bash
# Clone/navigate to repository
cd /path/to/upscale-system

# Copy environment file
cp .env.example .env

# Install dependencies (from monorepo root)
npm install
```

### 3. Start Local Development

**Using Docker Compose (Recommended)**

```bash
# Start all services (from monorepo root)
npm run dev

# Or manually
docker-compose up -d

# View logs
npm run logs

# Stop services
npm run stop
```

The services will be available at:
- **Frontend:** http://localhost:5173
- **Backend API:** http://localhost:5000
- **PostgreSQL:** localhost:5432
- **Redis:** localhost:6379

**Without Docker (Local Development)**

```bash
# Terminal 1 - Start Backend
cd packages/backend
cp .env.example .env
npm install
npm run dev

# Terminal 2 - Start Frontend
cd packages/frontend
cp .env.example .env.local
npm install
npm run dev
```

## 📦 Package Scripts

### From Monorepo Root

```bash
# Development
npm run dev              # Start all services with docker-compose
npm run dev:detached    # Start in background

# Management
npm run stop            # Stop all services
npm run stop:clean      # Stop and remove volumes
npm run build           # Build all services
npm run ps              # Show running containers
npm run logs            # View all logs

# View specific logs
npm run logs:api        # Backend logs
npm run logs:frontend   # Frontend logs
npm run logs:db         # Database logs
npm run logs:worker     # Worker logs
```

### Backend (`packages/backend`)

```bash
npm run dev             # Start development server
npm run build           # Build TypeScript
npm run typecheck       # Type check only
npm run lint            # Lint code
npm run migrate         # Run database migrations
npm run seed            # Seed database
npm run test            # Run tests
```

### Frontend (`packages/frontend`)

```bash
npm run dev             # Start development server
npm run build           # Build for production
npm run preview         # Preview production build
npm run lint            # Lint code
npm run type-check      # Type check only
npm run test            # Run tests
```

## 🗄️ Database Management

### Initialize Database

```bash
# Run migrations
docker-compose exec api npm run migrate

# Seed with test data
docker-compose exec api npm run seed
```

### Access PostgreSQL

```bash
# Connect to database
docker-compose exec db psql -U upscale -d upscale

# Or use a SQL client
# Host: localhost
# Port: 5432
# User: upscale
# Password: password
# Database: upscale
```

### View Redis

```bash
# Interactive Redis CLI
docker-compose exec redis redis-cli

# Common commands
redis-cli keys '*'      # List all keys
redis-cli flushdb       # Clear database
redis-cli MONITOR       # Monitor commands in real-time
```

## 🔧 Configuration

### Environment Variables

**Root `.env`** (shared across services):
```
DB_USER=upscale
DB_PASSWORD=password
DB_NAME=upscale
JWT_SECRET=your-secret-key
```

**Backend `packages/backend/.env`**:
See `packages/backend/.env.example`

**Frontend `packages/frontend/.env.local`**:
See `packages/frontend/.env.example`

## 🧪 Testing

### Backend Tests

```bash
cd packages/backend
npm run test
npm run test:cov
```

### Frontend Tests

```bash
cd packages/frontend
npm run test
npm run test:cov
```

## 🐛 Troubleshooting

### Port Already in Use

```bash
# Kill process on port 5000 (backend)
lsof -ti:5000 | xargs kill -9

# Kill process on port 5173 (frontend)
lsof -ti:5173 | xargs kill -9

# Kill process on port 5432 (postgres)
lsof -ti:5432 | xargs kill -9
```

### Docker Issues

```bash
# Remove all containers and volumes
docker-compose down -v

# Rebuild services
docker-compose build --no-cache

# Start fresh
docker-compose up -d
```

### Database Connection Issues

```bash
# Check database is running
docker-compose logs db

# Check connection string in .env
# Should be: postgresql://upscale:password@db:5432/upscale

# Restart database
docker-compose restart db
```

### Frontend Not Loading

```bash
# Check frontend logs
npm run logs:frontend

# Verify API URL is correct
# In packages/frontend/.env.local: VITE_API_URL=http://localhost:5000/api

# Clear browser cache and reload
```

## 📝 Development Workflow

### Adding a New Backend Feature

1. Create a route in `packages/backend/src/routes/`
2. Create a controller in `packages/backend/src/controllers/`
3. Create a service in `packages/backend/src/services/`
4. Update types in `packages/backend/src/types/`
5. Test the endpoint with curl or Postman

### Adding a New Frontend Page

1. Create a component in `packages/frontend/src/pages/`
2. Add route in `packages/frontend/src/App.tsx`
3. Create service layer in `packages/frontend/src/services/`
4. Use Zustand store for state management
5. Style with Tailwind CSS

## 🚢 Deployment

### Build for Production

```bash
# Backend
cd packages/backend
npm run build
docker build -t upscale-api:latest .

# Frontend
cd packages/frontend
npm run build
docker build -t upscale-web:latest .
```

### Push to Registry

```bash
# Docker Hub
docker tag upscale-api:latest yourusername/upscale-api:latest
docker push yourusername/upscale-api:latest

docker tag upscale-web:latest yourusername/upscale-web:latest
docker push yourusername/upscale-web:latest
```

### Deploy to Heroku

See [SYSTEM_DESIGN.md](./SYSTEM_DESIGN.md#milestone-1-web-application) for detailed deployment instructions.

## 📚 Documentation

- [System Design](./SYSTEM_DESIGN.md) - Full architecture and design decisions
- [Backend README](./packages/backend/README.md) - Backend-specific setup
- [Frontend README](./packages/frontend/README.md) - Frontend-specific setup

## 🤝 Contributing

1. Create a feature branch: `git checkout -b feature/my-feature`
2. Make your changes
3. Commit: `git commit -m "feat: add my feature"`
4. Push: `git push origin feature/my-feature`
5. Create a Pull Request

## 📄 License

See LICENSE file in root directory.

## ❓ FAQ

### How do I add new npm packages?

Backend:
```bash
cd packages/backend
npm install package-name
```

Frontend:
```bash
cd packages/frontend
npm install package-name
```

### Can I use different package managers?

Yes, but stick to one for consistency:
- npm (default)
- pnpm (faster)
- yarn

Don't mix them in the same monorepo.

### How do I debug the backend?

```bash
# Enable debug logs
docker-compose exec api DEBUG=* npm run dev

# Or use Node debugger
node --inspect-brk --loader ts-node/esm src/app.ts
```

### How do I run only the database?

```bash
docker-compose up -d db redis
```

## 📞 Support

For issues or questions:
1. Check [SYSTEM_DESIGN.md](./SYSTEM_DESIGN.md)
2. Review package-specific READMEs
3. Check GitHub issues
4. Create a new issue with details

---

**Last Updated:** 2026-11-30  
**Status:** Ready for Development
