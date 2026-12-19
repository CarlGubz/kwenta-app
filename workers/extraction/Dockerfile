# Build from the repo root:  docker build -f workers/extraction/Dockerfile -t kuwenta-worker .
# The worker shares the `kuwenta` package with the API; it runs kuwenta.worker.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/apps/api

COPY apps/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/api/ /app/apps/api/

RUN useradd --create-home kuwenta && mkdir -p /app/apps/api/data && chown -R kuwenta /app/apps/api/data
USER kuwenta

CMD ["python", "-m", "kuwenta.worker"]
