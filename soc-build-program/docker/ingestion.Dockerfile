# docker/ingestion.Dockerfile
# Phase 1: Ingestion pipeline services (gateway, workers, probe)
#
# This single Dockerfile is used by all ingestion services (gateway, poller-worker,
# flow-worker, rollup-worker, mock-probe). They share the same image; the entrypoint
# is chosen via the docker-compose `command:` directive.

FROM python:3.12-slim

# Install system deps (curl for healthcheck, gcc for asyncpg, nmap for subnet scanning)
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        gcc \
        libpq-dev \
        nmap \
        iputils-ping \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps (Phase 1 + Phase 2)
RUN pip install --no-cache-dir \
        fastapi==0.115.6 \
        "uvicorn[standard]==0.32.1" \
        "redis>=5.0.0,<6.0.0" \
        "asyncpg>=0.30.0" \
        "aiohttp>=3.10.0" \
        "pydantic>=2.9.0" \
        httpx \
        "fakeredis>=2.20.0" \
        "pytest>=8.0.0" \
        "pytest-asyncio>=0.24.0" \
        "pysnmp>=7.0.0" \
        "networkx>=3.4" \
        "python-nmap>=0.7"

# Copy the ingestion module + the rest of the project
WORKDIR /app
COPY . /app/

# Default to running the gateway; override in docker-compose for workers
CMD ["uvicorn", "ingestion.gateway.main:app", "--host", "0.0.0.0", "--port", "8080"]
