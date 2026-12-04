"""Pydantic v2 schemas for document CRUD, categories, health, and search endpoints."""

from datetime import datetime
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

ACRONYMS = {"hr", "ai", "ml", "it", "ui", "ux", "api", "sql", "db", "qa", "devops"}


def normalize_whitespace(text: str) -> str:
    """Trim leading/trailing whitespace and collapse internal spacing."""
    return re.sub(r"\s+", " ", text.strip())


def normalize_category_name(raw_category: str) -> str:
    """Normalize category casing while preserving common acronyms (e.g. 'hr & policy' -> 'HR & Policy')."""
    cleaned = normalize_whitespace(raw_category)
    parts: list[str] = []
    for word in cleaned.split(" "):
        if word == "&":
            parts.append("&")
        elif word.lower() in ACRONYMS:
            parts.append(word.upper())
        elif "-" in word:
            subparts = [
                sub.upper() if sub.lower() in ACRONYMS else sub.capitalize()
                for sub in word.split("-")
            ]
            parts.append("-".join(subparts))
        else:
            parts.append(word.capitalize())
    return " ".join(parts)


class DocumentBase(BaseModel):
    """Shared field constraints for creating and fully updating a document."""

    name: str = Field(..., min_length=3, max_length=200, description="Unique document title (3-200 chars)")
    category: str = Field(..., min_length=2, max_length=50, description="Document category (2-50 chars)")
    description: str = Field(..., min_length=10, max_length=500, description="Short summary (10-500 chars)")
    content: str = Field(..., min_length=50, description="Full document body (min 50 chars)")

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Name must be a string.")
        cleaned = normalize_whitespace(v)
        if len(cleaned) < 3 or len(cleaned) > 200:
            raise ValueError("Name must be between 3 and 200 characters after trimming.")
        return cleaned

    @field_validator("category", mode="before")
    @classmethod
    def validate_category(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Category must be a string.")
        cleaned = normalize_category_name(v)
        if len(cleaned) < 2 or len(cleaned) > 50:
            raise ValueError("Category must be between 2 and 50 characters after trimming.")
        return cleaned

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Description must be a string.")
        cleaned = normalize_whitespace(v)
        if len(cleaned) < 10 or len(cleaned) > 500:
            raise ValueError("Description must be between 10 and 500 characters after trimming.")
        return cleaned

    @field_validator("content", mode="before")
    @classmethod
    def validate_content(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Content must be a string.")
        cleaned = v.strip()
        if len(cleaned) < 50:
            raise ValueError("Content must be at least 50 characters after trimming.")
        return cleaned


class DocumentCreate(DocumentBase):
    """Payload for creating a new document."""


class DocumentUpdate(DocumentBase):
    """Payload for full document replacement (PUT)."""


class DocumentPatch(BaseModel):
    """Payload for partial document update (PATCH)."""

    name: str | None = Field(default=None, min_length=3, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=50)
    description: str | None = Field(default=None, min_length=10, max_length=500)
    content: str | None = Field(default=None, min_length=50)

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, v: Any) -> str | None:
        if v is None:
            return None
        return DocumentBase.validate_name(v)

    @field_validator("category", mode="before")
    @classmethod
    def validate_category(cls, v: Any) -> str | None:
        if v is None:
            return None
        return DocumentBase.validate_category(v)

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Any) -> str | None:
        if v is None:
            return None
        return DocumentBase.validate_description(v)

    @field_validator("content", mode="before")
    @classmethod
    def validate_content(cls, v: Any) -> str | None:
        if v is None:
            return None
        return DocumentBase.validate_content(v)


class DocumentResponse(BaseModel):
    """Full document representation returned by CRUD endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    description: str
    content: str
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    """Paginated list of documents."""

    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class CategoryCount(BaseModel):
    """Category name with number of documents in that category."""

    category: str
    count: int


class CategoriesResponse(BaseModel):
    """Response for GET /api/categories."""

    categories: list[CategoryCount]
    total_documents: int


class HealthResponse(BaseModel):
    """Response for GET /api/health."""

    status: str
    database: str
    semantic_model_loaded: bool
    semantic_model_name: str
    document_count: int


class KeywordSearchResult(BaseModel):
    """Single ranked document returned by keyword search."""

    id: int
    name: str
    category: str
    short_description: str
    relevance_score: float
    matched_terms: list[str]
    matched_fields: list[str]
    snippet: str


class KeywordSearchResponse(BaseModel):
    """Response envelope for GET /api/documents/search."""

    query: str
    normalized_query_terms: list[str]
    total_results: int
    took_ms: float
    search_mode: str
    results: list[KeywordSearchResult]
    message: str | None = None
    suggestion: str | None = None


class QueryRequest(BaseModel):
    """Request body for POST /api/query."""

    query: str = Field(..., description="Natural-language question or search query")
    limit: int = Field(default=5, ge=1, le=50, description="Maximum results to return")
    category: str | None = Field(default=None, description="Optional category filter")


class ScoreBreakdownSchema(BaseModel):
    """Component scores contributing to the final hybrid relevance score."""

    keyword_score: float
    semantic_score: float
    category_boost: float
    final_score: float


class NaturalLanguageResult(BaseModel):
    """Single ranked document returned by the hybrid natural-language query endpoint."""

    id: int
    name: str
    category: str
    short_description: str
    relevance_score: float
    confidence: str
    why_relevant: str
    score_breakdown: ScoreBreakdownSchema
    matched_terms: list[str]
    matched_fields: list[str]
    snippet: str


class NaturalLanguageQueryResponse(BaseModel):
    """Response envelope for POST /api/query."""

    original_query: str
    interpreted_terms: list[str]
    detected_category: str | None
    detected_intent: str
    search_mode: str
    total_results: int
    took_ms: float
    results: list[NaturalLanguageResult]
    message: str | None = None
    suggestion: str | None = None


