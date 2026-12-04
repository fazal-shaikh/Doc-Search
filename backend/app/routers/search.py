"""Keyword search and natural-language query endpoints."""

import time

from fastapi import APIRouter, Query

from app.errors import EmptyQueryError, QueryTooLongError, QueryTooShortError
from app.schemas import (
    KeywordSearchResponse,
    KeywordSearchResult,
    NaturalLanguageQueryResponse,
    NaturalLanguageResult,
    QueryRequest,
    ScoreBreakdownSchema,
)
from app.services.bm25 import bm25_index
from app.services.hybrid import execute_hybrid_query
from app.services.text_processing import STOPWORDS, TOKEN_PATTERN, process_query

router = APIRouter(prefix="/api", tags=["Search"])


def validate_query_text(raw_query: str | None) -> str:
    """Validate raw query string against empty, too-short, stopwords-only, and too-long rules."""
    if raw_query is None or not raw_query.strip():
        raise EmptyQueryError()

    cleaned = raw_query.strip()
    if len(cleaned) > 500:
        raise QueryTooLongError(length=len(cleaned), max_length=500)

    raw_tokens = TOKEN_PATTERN.findall(cleaned.lower())
    if not raw_tokens:
        raise QueryTooShortError(
            "Query must include at least 2 meaningful alphanumeric characters.",
            cleaned,
        )

    meaningful_tokens = [tok for tok in raw_tokens if tok not in STOPWORDS]
    if not meaningful_tokens:
        raise QueryTooShortError(
            "Query contains only common stopwords. Please include specific topic keywords.",
            cleaned,
        )

    meaningful_chars = sum(len(tok) for tok in meaningful_tokens)
    if meaningful_chars < 2:
        raise QueryTooShortError(
            "Query is too short. Please provide at least 2 meaningful characters.",
            cleaned,
        )

    # Also ensure process_query yields at least one concept
    concepts, _ = process_query(cleaned)
    if not concepts:
        raise QueryTooShortError(
            "Query is too short or lacks searchable keywords.",
            cleaned,
        )

    return cleaned


@router.get(
    "/documents/search",
    response_model=KeywordSearchResponse,
    summary="Keyword search using hand-written BM25F ranking",
)
def keyword_search(
    q: str | None = Query(default=None, description="Search query string"),
    limit: int = Query(default=10, ge=1, le=50, description="Maximum results to return"),
    category: str | None = Query(default=None, description="Optional category filter"),
) -> KeywordSearchResponse:
    cleaned_query = validate_query_text(q)
    start = time.perf_counter()

    matches, normalized_terms = bm25_index.search(
        query=cleaned_query,
        limit=limit,
        category=category,
        apply_threshold=True,
    )
    took_ms = round((time.perf_counter() - start) * 1000.0, 2)

    results = [
        KeywordSearchResult(
            id=m.doc.id,
            name=m.doc.name,
            category=m.doc.category,
            short_description=m.short_description,
            relevance_score=m.normalized_score,
            matched_terms=m.matched_terms,
            matched_fields=m.matched_fields,
            snippet=m.snippet,
        )
        for m in matches
    ]

    message = None
    suggestion = None
    if not results:
        message = f"No relevant documents found for '{cleaned_query}'."
        suggestion = (
            "Try broader terms, check spelling, remove the category filter, or switch to "
            "'Ask a question (AI)' for semantic matching."
        )

    return KeywordSearchResponse(
        query=cleaned_query,
        normalized_query_terms=normalized_terms,
        total_results=len(results),
        took_ms=took_ms,
        search_mode="bm25f_keyword",
        results=results,
        message=message,
        suggestion=suggestion,
    )


@router.post(
    "/query",
    response_model=NaturalLanguageQueryResponse,
    summary="Natural-language hybrid query combining BM25F and semantic similarity",
)
def natural_language_query(payload: QueryRequest) -> NaturalLanguageQueryResponse:
    cleaned_query = validate_query_text(payload.query)
    start = time.perf_counter()

    analysis, hybrid_results, search_mode = execute_hybrid_query(
        raw_query=cleaned_query,
        limit=payload.limit,
        category_filter=payload.category,
    )
    took_ms = round((time.perf_counter() - start) * 1000.0, 2)

    results = [
        NaturalLanguageResult(
            id=item.id,
            name=item.name,
            category=item.category,
            short_description=item.short_description,
            relevance_score=item.relevance_score,
            confidence=item.confidence,
            why_relevant=item.why_relevant,
            score_breakdown=ScoreBreakdownSchema(
                keyword_score=item.score_breakdown.keyword_score,
                semantic_score=item.score_breakdown.semantic_score,
                category_boost=item.score_breakdown.category_boost,
                final_score=item.score_breakdown.final_score,
            ),
            matched_terms=item.matched_terms,
            matched_fields=item.matched_fields,
            snippet=item.snippet,
        )
        for item in hybrid_results
    ]

    message = None
    suggestion = None
    if not results:
        message = f"No relevant documents found for '{cleaned_query}'."
        suggestion = (
            "Try rephrasing your question with different domain terms, checking the Documents "
            "tab for available topics, or removing any category filter."
        )

    return NaturalLanguageQueryResponse(
        original_query=analysis.original_query,
        interpreted_terms=analysis.interpreted_terms,
        detected_category=analysis.detected_category,
        detected_intent=analysis.detected_intent,
        search_mode=search_mode,
        total_results=len(results),
        took_ms=took_ms,
        results=results,
        message=message,
        suggestion=suggestion,
    )
