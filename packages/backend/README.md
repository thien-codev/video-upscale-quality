# Upscale Backend API

Node.js + Express REST API for the Upscale Video 4K system.

## Setup

```bash
# Install dependencies (from monorepo root)
npm install

# or specific to this package
cd packages/backend
npm install

# Copy environment file
cp .env.example .env

# Update .env with your configuration
```

## Development

```bash
# Start development server (from monorepo root)
npm run dev

# or specific to this package
npm run dev
```

The API will be available at `http://localhost:5000`

## Project Structure

```
src/
├── config/          # Configuration files
├── middleware/      # Express middleware
├── routes/          # API routes
├── controllers/     # Request handlers
├── services/        # Business logic
├── models/          # Data models
├── types/           # TypeScript types
├── db/              # Database setup
└── app.ts           # Express app setup
```

## API Endpoints

### Authentication
- `POST /api/auth/register` - Register new user
- `POST /api/auth/login` - Login and get JWT token
- `POST /api/auth/refresh` - Refresh JWT token
- `POST /api/auth/logout` - Logout

### Upload
- `POST /api/upload` - Upload file
- `GET /api/files/:id` - Get file info

### Jobs
- `POST /api/jobs` - Create upscaling job
- `GET /api/jobs` - List user's jobs
- `GET /api/jobs/:id` - Get job status
- `DELETE /api/jobs/:id` - Cancel job
- `GET /api/jobs/:id/download` - Download result

### User
- `GET /api/users/profile` - Get profile
- `PUT /api/users/profile` - Update profile

## Database

Initialize database:

```bash
npm run migrate
```

Seed with test data:

```bash
npm run seed
```

## Testing

```bash
npm run test
npm run test:cov
```

## Building

```bash
npm run build
npm start
```

## Environment Variables

See `.env.example` for all available configuration options.

Key variables:
- `DATABASE_URL` - PostgreSQL connection string
- `REDIS_URL` - Redis connection string
- `JWT_SECRET` - Secret for JWT signing
- `AWS_S3_BUCKET` - S3 bucket name for file storage
