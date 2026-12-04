"""Document CRUD, category summary, and health endpoints."""

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import check_db_health, get_db
from app.models import Document
from app.schemas import (
    CategoriesResponse,
    CategoryCount,
    DocumentCreate,
    DocumentListResponse,
    DocumentPatch,
    DocumentResponse,
    DocumentUpdate,
    HealthResponse,
)
from app.services import document_service
from app.services.bm25 import refresh_index_from_db
from app.services.semantic import semantic_service

router = APIRouter(prefix="/api", tags=["Documents"])


@router.post(
    "/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new document",
)
def create_document(
    payload: DocumentCreate,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    emb_bytes = semantic_service.encode_document_bytes(
        payload.name,
        payload.description,
        payload.content,
    )
    doc = document_service.create_document(db, payload, embedding_bytes=emb_bytes)
    refresh_index_from_db(db)
    return DocumentResponse.model_validate(doc)


@router.get(
    "/documents",
    response_model=DocumentListResponse,
    summary="List documents with optional category filter and pagination",
)
def list_documents(
    category: str | None = Query(default=None, description="Filter by category (case-insensitive)"),
    page: int = Query(default=1, ge=1, description="1-based page number"),
    page_size: int = Query(default=20, ge=1, le=50, description="Items per page (max 50)"),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    items, total, total_pages = document_service.list_documents(
        db=db,
        category=category,
        page=page,
        page_size=page_size,
    )
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/documents/{doc_id}",
    response_model=DocumentResponse,
    summary="Get full document by ID",
)
def get_document(
    doc_id: int,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    doc = document_service.get_document_by_id(db, doc_id)
    return DocumentResponse.model_validate(doc)


@router.put(
    "/documents/{doc_id}",
    response_model=DocumentResponse,
    summary="Full update of an existing document",
)
def update_document(
    doc_id: int,
    payload: DocumentUpdate,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    emb_bytes = semantic_service.encode_document_bytes(
        payload.name,
        payload.description,
        payload.content,
    )
    doc = document_service.update_document(db, doc_id, payload, embedding_bytes=emb_bytes)
    refresh_index_from_db(db)
    return DocumentResponse.model_validate(doc)


@router.patch(
    "/documents/{doc_id}",
    response_model=DocumentResponse,
    summary="Partial update of an existing document",
)
def patch_document(
    doc_id: int,
    payload: DocumentPatch,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    doc = document_service.patch_document(
        db,
        doc_id,
        payload,
        embedding_fn=semantic_service.encode_document_bytes,
    )
    refresh_index_from_db(db)
    return DocumentResponse.model_validate(doc)


@router.delete(
    "/documents/{doc_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document by ID",
)
def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
) -> Response:
    document_service.delete_document(db, doc_id)
    refresh_index_from_db(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/categories",
    response_model=CategoriesResponse,
    summary="List distinct categories with document counts",
)
def list_categories(db: Session = Depends(get_db)) -> CategoriesResponse:
    rows, total = document_service.get_categories(db)
    return CategoriesResponse(
        categories=[CategoryCount(category=cat, count=cnt) for cat, cnt in rows],
        total_documents=total,
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check database connectivity and semantic model status",
)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    check_db_health(db)
    doc_count = db.execute(select(func.count()).select_from(Document)).scalar_one()
    return HealthResponse(
        status="ok",
        database="connected",
        semantic_model_loaded=semantic_service.is_loaded,
        semantic_model_name=settings.semantic_model_name,
        document_count=int(doc_count),
    )
