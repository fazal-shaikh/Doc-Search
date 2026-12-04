"""Semantic embedding service using sentence-transformers with graceful fallback."""

import logging
from threading import RLock

import numpy as np

from app.config import Settings, get_settings
from app.models import Document

logger = logging.getLogger("docsearch.semantic")


def build_embedding_text(name: str, description: str, content: str) -> str:
    """Combine document fields into the text used for sentence embedding."""
    return f"{name.strip()}\n{description.strip()}\n{content.strip()}"


def embedding_to_bytes(vector: np.ndarray) -> bytes:
    """Serialize a float32 numpy vector into raw bytes for SQLite BLOB storage."""
    return np.asarray(vector, dtype=np.float32).tobytes()


def bytes_to_embedding(blob: bytes) -> np.ndarray:
    """Deserialize float32 bytes back into a 1D numpy vector."""
    return np.frombuffer(blob, dtype=np.float32)


def compute_cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Compute cosine similarity between two 1D vectors safely."""
    norm_a = float(np.linalg.norm(vec_a))
    norm_b = float(np.linalg.norm(vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    sim = float(np.dot(vec_a, vec_b) / (norm_a * norm_b))
    return max(-1.0, min(1.0, sim))


class SemanticService:
    """Manages the SentenceTransformer model and in-memory embedding cache."""

    def __init__(self) -> None:
        self._model = None
        self._loaded = False
        self._load_error: str | None = None
        self._embeddings: dict[int, np.ndarray] = {}
        self._lock = RLock()

    @property
    def is_loaded(self) -> bool:
        return self._loaded and self._model is not None

    @property
    def load_error(self) -> str | None:
        return self._load_error

    def initialize(self, settings: Settings | None = None) -> bool:
        """Attempt to load the configured sentence-transformers model.

        Never raises: logs any failure and marks semantic search unavailable so
        the system automatically falls back to keyword-only ranking.
        """
        cfg = settings or get_settings()
        with self._lock:
            if not cfg.enable_semantic:
                self._model = None
                self._loaded = False
                self._load_error = "Semantic search disabled via configuration."
                logger.info("Semantic model loading skipped (ENABLE_SEMANTIC=false).")
                return False

            if self._loaded and self._model is not None:
                return True

            try:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading semantic model '%s'...", cfg.semantic_model_name)
                try:
                    # Try local cache first so offline/test startups avoid slow Hub network retries
                    self._model = SentenceTransformer(
                        cfg.semantic_model_name,
                        local_files_only=True,
                    )
                except Exception:
                    self._model = SentenceTransformer(cfg.semantic_model_name)
                self._loaded = True
                self._load_error = None
                logger.info("Semantic model '%s' loaded successfully.", cfg.semantic_model_name)
                return True
            except Exception as exc:
                self._model = None
                self._loaded = False
                self._load_error = str(exc)
                logger.warning(
                    "Failed to load semantic model '%s'; falling back to keyword-only search: %s",
                    cfg.semantic_model_name,
                    exc,
                )
                return False

    def reset(self) -> None:
        """Reset model state and clear cached embeddings (useful in tests)."""
        with self._lock:
            self._model = None
            self._loaded = False
            self._load_error = None
            self._embeddings.clear()

    def encode(self, text: str) -> np.ndarray | None:
        """Encode a single text string into a normalized float32 vector."""
        cfg = get_settings()
        if not cfg.enable_semantic:
            return None
        if not self.is_loaded:
            if not self.initialize(cfg):
                return None

        try:
            vec = self._model.encode(text, normalize_embeddings=True)
            return np.asarray(vec, dtype=np.float32)
        except Exception as exc:
            logger.warning("Semantic encoding failed; disabling semantic mode: %s", exc)
            with self._lock:
                self._loaded = False
                self._load_error = str(exc)
            return None

    def encode_document_bytes(self, name: str, description: str, content: str) -> bytes | None:
        """Compute and serialize a document's embedding blob, or return None on fallback."""
        vec = self.encode(build_embedding_text(name, description, content))
        if vec is None:
            return None
        return embedding_to_bytes(vec)

    def refresh_cache(self, documents: list[Document]) -> None:
        """Populate in-memory embedding vectors from stored SQLite BLOBs."""
        with self._lock:
            cache: dict[int, np.ndarray] = {}
            for doc in documents:
                if doc.embedding:
                    try:
                        vec = bytes_to_embedding(doc.embedding)
                        if vec.size > 0:
                            cache[doc.id] = vec
                    except Exception as exc:
                        logger.warning("Corrupt embedding blob for doc %d: %s", doc.id, exc)
            self._embeddings = cache

    def backfill_missing_embeddings(self, db, documents: list[Document]) -> int:
        """Generate and persist embeddings for documents missing an embedding BLOB."""
        if not self.is_loaded:
            return 0
        updated = 0
        for doc in documents:
            if doc.embedding is None:
                emb_bytes = self.encode_document_bytes(doc.name, doc.description, doc.content)
                if emb_bytes is not None:
                    doc.embedding = emb_bytes
                    updated += 1
        if updated > 0:
            db.commit()
            logger.info("Backfilled embeddings for %d existing documents.", updated)
        return updated

    def similarity_scores(self, query: str, doc_ids: list[int]) -> dict[int, float]:
        """Compute cosine similarity against cached embeddings for the given document IDs."""
        cfg = get_settings()
        if not cfg.enable_semantic or not self.is_loaded:
            return {}

        query_vec = self.encode(query)
        if query_vec is None:
            return {}

        scores: dict[int, float] = {}
        with self._lock:
            for doc_id in doc_ids:
                doc_vec = self._embeddings.get(doc_id)
                if doc_vec is not None and doc_vec.shape == query_vec.shape:
                    scores[doc_id] = compute_cosine_similarity(query_vec, doc_vec)
        return scores


# Process-wide singleton semantic service
semantic_service = SemanticService()
