# Image: React + Vite front end served by nginx (decision D-050).
# Build from the repository root:  docker build -f frontend_svc/Dockerfile -t <registry>/frontend:<tag> .

FROM node:20-bookworm-slim AS build
WORKDIR /build
COPY frontend_svc/package.json frontend_svc/package-lock.json ./
RUN npm ci
COPY frontend_svc/ ./
# The API prefix is compiled into the bundle. The load balancer serves /api on the same host.
ARG VITE_API_BASE=/api
ENV VITE_API_BASE=${VITE_API_BASE}
RUN npm run build

FROM nginx:1.27-alpine AS runtime
ENV PORT=8000
COPY deployment/docker/frontend/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /build/dist /usr/share/nginx/html

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null "http://127.0.0.1:${PORT}/" || exit 1
