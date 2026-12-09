FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# Install Python dependencies for both pipeline and backend
COPY pipeline/requirements.txt /app/pipeline/requirements.txt
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/pipeline/requirements.txt -r /app/backend/requirements.txt

# Copy database migrations, ETL pipeline, and FastAPI backend
COPY db /app/db
COPY pipeline /app/pipeline
COPY backend /app/backend

RUN mkdir -p /app/data

EXPOSE 8000

# Seed idempotently if needed, then start FastAPI
CMD ["sh", "-c", "python -m pipeline.seed_sample_snapshot && cd /app/backend && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
