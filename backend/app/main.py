"""FastAPI application entrypoint, lifespan setup, CORS, and error handling."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import get_settings
import app.database as db_module
from app.errors import register_exception_handlers
from app.models import Document
from app.routers import documents, search
from app.seed.seed import seed_database
from app.services.bm25 import refresh_index_from_db
from app.services.semantic import semantic_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("docsearch.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize DB, load semantic model (with graceful fallback), seed data, and build indexes."""
    settings = get_settings()
    db_module.init_db()
    semantic_service.initialize(settings)

    db = db_module.SessionLocal()
    try:
        embedding_fn = (
            semantic_service.encode_document_bytes if semantic_service.is_loaded else None
        )
        if settings.seed_on_startup:
            seed_database(db, embedding_fn=embedding_fn)

        if semantic_service.is_loaded:
            all_docs = list(db.execute(select(Document)).scalars().all())
            semantic_service.backfill_missing_embeddings(db, all_docs)

        indexed_count = refresh_index_from_db(db)
        logger.info(
            "Startup complete: %d documents indexed (semantic_loaded=%s).",
            indexed_count,
            semantic_service.is_loaded,
        )
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    """Application factory used by uvicorn and pytest."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Document Intelligence & Search System with hand-written BM25F and hybrid semantic ranking.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    # Register search router BEFORE documents router so /api/documents/search precedes /api/documents/{doc_id}
    app.include_router(search.router)
    app.include_router(documents.router)

    return app


app = create_app()
