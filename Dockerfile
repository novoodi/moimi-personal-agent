# Stage 1: Build Astryx React Web UI into /app/src/moimi_agent/web/static
FROM node:22-slim AS web-builder
WORKDIR /app/web-ui
COPY web-ui/package*.json ./
RUN npm ci
COPY web-ui/ ./
RUN npm run build

# Stage 2: Production FastAPI + LangChain Deep Agents Runtime
FROM python:3.12-slim AS runtime
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/
COPY data/scenarios/ ./scenarios/
COPY --from=web-builder /app/src/moimi_agent/web/static ./src/moimi_agent/web/static

RUN uv sync --frozen --no-dev && mkdir -p /app/data

ENV PORT=8001
ENV MOIMI_SCENARIOS_DIR=/app/scenarios
ENV MOIMI_DB_PATH=/app/data/moimi_app.db
ENV DATA_SOURCE_MODE=live
ENV LLM_MODE=auto
ENV PUBLIC_BETA_DAILY_LLM_CAP=200
ENV PUBLIC_BETA_IP_RPM=15

EXPOSE 8001

CMD ["sh", "-c", "echo Starting Moimi on port ${PORT:-8001} && /app/.venv/bin/uvicorn moimi_agent.web.app:app --host 0.0.0.0 --port ${PORT:-8001}"]
