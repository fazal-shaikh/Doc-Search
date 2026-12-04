"""Business logic for document CRUD, duplicate checks, and category aggregation."""

from datetime import datetime, timezone
import hashlib
import math
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import DocumentNotFoundError, DuplicateDocumentError
from app.models import Document
from app.schemas import DocumentCreate, DocumentPatch, DocumentUpdate


def compute_content_hash(content: str) -> str:
    """Return SHA-256 hex digest of whitespace- and case-normalized content."""
    normalized = re.sub(r"\s+", " ", content.strip()).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _check_duplicates(
    db: Session,
    name: str,
    content_hash: str,
    exclude_id: int | None = None,
) -> None:
    """Reject duplicate document names (case-insensitive) or identical normalized content."""
    name_stmt = select(Document).where(func.lower(Document.name) == name.lower())
    if exclude_id is not None:
        name_stmt = name_stmt.where(Document.id != exclude_id)
    existing_by_name = db.execute(name_stmt).scalar_one_or_none()
    if existing_by_name is not None:
        raise DuplicateDocumentError(
            message=f"A document named '{existing_by_name.name}' already exists.",
            field="name",
            value=name,
        )

    hash_stmt = select(Document).where(Document.content_hash == content_hash)
    if exclude_id is not None:
        hash_stmt = hash_stmt.where(Document.id != exclude_id)
    existing_by_content = db.execute(hash_stmt).scalar_one_or_none()
    if existing_by_content is not None:
        raise DuplicateDocumentError(
            message=(
                f"Identical content already exists in document '{existing_by_content.name}' "
                f"(ID {existing_by_content.id})."
            ),
            field="content",
        )


def create_document(
    db: Session,
    payload: DocumentCreate,
    embedding_bytes: bytes | None = None,
) -> Document:
    """Create and persist a new document after duplicate verification."""
    content_hash = compute_content_hash(payload.content)
    _check_duplicates(db, payload.name, content_hash)

    now = datetime.now(timezone.utc)
    doc = Document(
        name=payload.name,
        category=payload.category,
        description=payload.description,
        content=payload.content,
        content_hash=content_hash,
        embedding=embedding_bytes,
        created_at=now,
        updated_at=now,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def list_documents(
    db: Session,
    category: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Document], int, int]:
    """Return paginated documents sorted by updated_at desc, plus total count and total pages."""
    base_stmt = select(Document)
    count_stmt = select(func.count()).select_from(Document)

    if category and category.strip():
        cat_clean = category.strip().lower()
        base_stmt = base_stmt.where(func.lower(Document.category) == cat_clean)
        count_stmt = count_stmt.where(func.lower(Document.category) == cat_clean)

    total = db.execute(count_stmt).scalar_one()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    offset = (page - 1) * page_size
    stmt = (
        base_stmt.order_by(Document.updated_at.desc(), Document.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total, total_pages


def get_document_by_id(db: Session, doc_id: int) -> Document:
    """Fetch a single document by ID or raise 404 DocumentNotFoundError."""
    doc = db.get(Document, doc_id)
    if doc is None:
        raise DocumentNotFoundError(doc_id)
    return doc


def update_document(
    db: Session,
    doc_id: int,
    payload: DocumentUpdate,
    embedding_bytes: bytes | None = None,
) -> Document:
    """Full replacement update (PUT) of an existing document."""
    doc = get_document_by_id(db, doc_id)
    content_hash = compute_content_hash(payload.content)
    _check_duplicates(db, payload.name, content_hash, exclude_id=doc_id)

    doc.name = payload.name
    doc.category = payload.category
    doc.description = payload.description
    doc.content = payload.content
    doc.content_hash = content_hash
    doc.embedding = embedding_bytes
    doc.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(doc)
    return doc


def patch_document(
    db: Session,
    doc_id: int,
    payload: DocumentPatch,
    embedding_fn=None,
) -> Document:
    """Partial update (PATCH) of an existing document."""
    doc = get_document_by_id(db, doc_id)

    new_name = payload.name if payload.name is not None else doc.name
    new_category = payload.category if payload.category is not None else doc.category
    new_description = payload.description if payload.description is not None else doc.description
    new_content = payload.content if payload.content is not None else doc.content
    new_hash = compute_content_hash(new_content)

    _check_duplicates(db, new_name, new_hash, exclude_id=doc_id)

    text_changed = (
        new_name != doc.name
        or new_description != doc.description
        or new_content != doc.content
    )

    doc.name = new_name
    doc.category = new_category
    doc.description = new_description
    doc.content = new_content
    doc.content_hash = new_hash
    if text_changed and embedding_fn is not None:
        doc.embedding = embedding_fn(new_name, new_description, new_content)
    doc.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(doc)
    return doc


def delete_document(db: Session, doc_id: int) -> None:
    """Delete a document by ID or raise 404 if absent."""
    doc = get_document_by_id(db, doc_id)
    db.delete(doc)
    db.commit()


def get_categories(db: Session) -> tuple[list[tuple[str, int]], int]:
    """Return (category, count) pairs sorted by count desc then name asc, and total docs."""
    stmt = (
        select(Document.category, func.count(Document.id).label("cnt"))
        .group_by(Document.category)
        .order_by(func.count(Document.id).desc(), Document.category.asc())
    )
    rows = [(row[0], int(row[1])) for row in db.execute(stmt).all()]
    total = sum(cnt for _, cnt in rows)
    return rows, total
