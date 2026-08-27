# Backend service image. Build context is the backend/ folder.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATABASE_PATH=/data/backend.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# SQLite lives on a mounted volume at /data so leads survive redeploys.
# (On Railway/Fly, attach a volume at /data. Locally, `-v ttw_data:/data`.)
RUN mkdir -p /data
VOLUME ["/data"]

# Platforms inject $PORT; default to 8000 for local `docker run`.
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
