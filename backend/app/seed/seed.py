"""Idempotent seed loader for initial 15 fictional knowledge-base documents."""

import json
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document
from app.schemas import DocumentCreate
from app.services.document_service import create_document

logger = logging.getLogger("docsearch.seed")

SAMPLE_DATA_PATH = Path(__file__).resolve().parent / "sample_documents.json"


def load_sample_documents() -> list[dict]:
    """Read raw sample document definitions from JSON."""
    with SAMPLE_DATA_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def seed_database(db: Session, embedding_fn=None) -> int:
    """Seed the database with sample documents if it is currently empty.

    Returns the number of newly inserted documents. Safe to call repeatedly.
    """
    existing_count = db.execute(select(func.count()).select_from(Document)).scalar_one()
    if existing_count > 0:
        logger.info("Database already contains %d documents; skipping seed.", existing_count)
        return 0

    raw_docs = load_sample_documents()
    inserted = 0
    for item in raw_docs:
        payload = DocumentCreate(**item)
        emb_bytes = None
        if embedding_fn is not None:
            emb_bytes = embedding_fn(payload.name, payload.description, payload.content)
        create_document(db, payload, embedding_bytes=emb_bytes)
        inserted += 1

    logger.info("Seeded %d sample documents into database.", inserted)
    return inserted
