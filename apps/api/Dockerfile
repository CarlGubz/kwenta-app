# Build from the repo root:  docker build -f apps/api/Dockerfile -t kuwenta-api .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/apps/api

COPY apps/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/api/ /app/apps/api/
COPY evals/ /app/evals/

RUN useradd --create-home kuwenta && mkdir -p /app/apps/api/data && chown -R kuwenta /app/apps/api/data
USER kuwenta

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn kuwenta.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
