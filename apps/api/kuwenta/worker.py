"""Extraction worker.

Polls the documents table for `received` documents and processes them. On PostgreSQL it
uses SELECT ... FOR UPDATE SKIP LOCKED, so you can run several workers safely. Swap this
for Azure Service Bus when volume needs it; `process_document` stays the same.

Run:  python -m kuwenta.worker          (loop)
      python -m kuwenta.worker --once   (process what's waiting, then exit)
"""

import argparse
import logging
import time

from sqlalchemy import select

from .config import get_settings
from .db import SessionLocal, engine
from .models import DocStatus, Document
from .pipeline.process import process_document

log = logging.getLogger("kuwenta.worker")
MAX_ATTEMPTS = 3


def claim_next(db) -> Document | None:
    q = (
        select(Document)
        .where(Document.status == DocStatus.received)
        .order_by(Document.received_at)
        .limit(1)
    )
    if engine.dialect.name == "postgresql":
        q = q.with_for_update(skip_locked=True)
    doc = db.scalars(q).first()
    if doc:
        doc.status = DocStatus.processing
        doc.attempts += 1
        db.commit()
    return doc


def run_once() -> int:
    processed = 0
    while True:
        with SessionLocal() as db:
            doc = claim_next(db)
            if doc is None:
                return processed
            try:
                process_document(db, doc)
                db.commit()
            except Exception as e:  # keep the worker alive; retry a few times
                db.rollback()
                log.exception("failed to process %s", doc.id)
                doc = db.get(Document, doc.id)
                doc.status = DocStatus.received if doc.attempts < MAX_ATTEMPTS else DocStatus.failed
                doc.error = f"{type(e).__name__}: {e}"[:1000]
                db.commit()
            processed += 1


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.once:
        log.info("processed %d documents", run_once())
        return
    interval = get_settings().worker_poll_seconds
    log.info("worker started, polling every %.1fs", interval)
    while True:
        if run_once() == 0:
            time.sleep(interval)


if __name__ == "__main__":
    main()
