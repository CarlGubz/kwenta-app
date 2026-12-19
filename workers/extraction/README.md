# Extraction worker

The worker's code lives in the shared Python package at `apps/api/kuwenta/` so the API
and worker always use the same models and pipeline:

- `kuwenta/worker.py`: polling loop (`SELECT … FOR UPDATE SKIP LOCKED` on PostgreSQL)
- `kuwenta/pipeline/`: OCR → structuring → categorization → confidence

This folder only holds the worker's Dockerfile. Run locally with:

```bash
cd apps/api
python -m kuwenta.worker          # loop
python -m kuwenta.worker --once   # process what's waiting, then exit
```

Scale horizontally by running more worker containers; each claims different rows.
