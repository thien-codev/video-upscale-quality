# Upscale Frontend Web App

React + Vite + TypeScript SPA for the Upscale Video 4K system.

## Setup

```bash
# Install dependencies (from monorepo root)
npm install

# or specific to this package
cd packages/frontend
npm install

# Copy environment file
cp .env.example .env.local

# Update .env.local with your configuration
```

## Development

```bash
# Start development server (from monorepo root)
npm run dev

# or specific to this package
npm run dev
```

The app will be available at `http://localhost:5173`

## Project Structure

```
src/
├── components/      # React components
├── pages/          # Page components
├── services/       # API services
├── store/          # State management (Zustand)
├── types/          # TypeScript types
├── utils/          # Utility functions
├── App.tsx         # Root component
└── main.tsx        # Entry point
```

## Features

- ✅ User authentication (register/login)
- ✅ File upload with drag-and-drop
- ✅ Real-time job status tracking
- ✅ File download
- ✅ Responsive design (Tailwind CSS)
- ✅ Type-safe API client
- ✅ State management with Zustand

## Building

```bash
npm run build
npm run preview
```

## Testing

```bash
npm run test
npm run test:cov
```

## Environment Variables

See `.env.example` for all available configuration options.

Key variables:
- `VITE_API_URL` - Backend API URL
- `VITE_ENV` - Environment (development/production)

## Styling

The project uses Tailwind CSS for styling. Configuration is in `tailwind.config.ts`.
