FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Shared library first (build-context is the repo root; see docker-compose).
COPY libs/common /libs/common
RUN pip install --no-cache-dir /libs/common

COPY services/payments /app
RUN pip install --no-cache-dir .

EXPOSE 8000
# Tables are created on startup; no migration step.
CMD uvicorn app.main:app --host 0.0.0.0 --port 8000
