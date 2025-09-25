FROM python:3.12-slim

WORKDIR /app

# Install system dependencies required for building wheels
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install uv for dependency resolution
RUN pip install --no-cache-dir uv

# Copy dependency files first (better layer caching)
COPY pyproject.toml ./
COPY uv.lock ./

# Install project dependencies into the system environment
RUN uv pip install --system .

# Copy application source
COPY . .

# Expose FastAPI default port
EXPOSE 8000

# Run database migrations and start the FastAPI application with Uvicorn
CMD ["bash", "-lc", "cd db/migrations && alembic upgrade head && cd /app && uvicorn main:app --host 0.0.0.0 --port 8000"]
