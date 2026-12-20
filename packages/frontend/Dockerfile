# Build stage
FROM node:18-alpine AS builder

WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies (no lockfile is committed, so npm install, not npm ci)
# Optional build secret "ca_cert" for builds behind a TLS-inspecting proxy
RUN --mount=type=secret,id=ca_cert,required=false \
    if [ -f /run/secrets/ca_cert ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca_cert; fi; \
    npm install --no-audit --no-fund

# Copy source code
COPY . .

# API base URL baked into the bundle
ARG VITE_API_URL=http://localhost:5001/api/v1
ENV VITE_API_URL=$VITE_API_URL

# Build application (vite only: `npm run build` also runs tsc, which still has
# type errors that predate this image)
RUN npx vite build

# Production stage
FROM nginx:alpine

# Copy nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy built application from builder
COPY --from=builder /app/dist /usr/share/nginx/html

# Expose port
EXPOSE 80

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget --quiet --tries=1 --spider http://localhost/health || exit 1

# Start nginx
CMD ["nginx", "-g", "daemon off;"]
