"""Hybrid search pipeline: BM25F + Semantic cosine similarity + Category boost + Explanations."""

from dataclasses import dataclass
from typing import Literal

from app.config import Settings, get_settings
from app.services.bm25 import BM25Match, bm25_index
from app.services.query_understanding import QueryAnalysis, analyze_query
from app.services.semantic import semantic_service
from app.services.text_processing import extract_best_snippet, truncate_description

FIELD_DISPLAY_NAMES = {
    "name": "title",
    "category": "category",
    "description": "description",
    "content": "content",
}


@dataclass
class ScoreBreakdown:
    """Transparent component breakdown for a hybrid search result."""

    keyword_score: float
    semantic_score: float
    category_boost: float
    final_score: float


@dataclass
class HybridResult:
    """Ranked result returned by the natural-language query pipeline."""

    id: int
    name: str
    category: str
    short_description: str
    relevance_score: float
    confidence: Literal["High", "Medium", "Low"]
    why_relevant: str
    score_breakdown: ScoreBreakdown
    matched_terms: list[str]
    matched_fields: list[str]
    snippet: str


def _format_human_list(items: list[str]) -> str:
    """Format ['a', 'b', 'c'] as \"'a', 'b', and 'c'\" or field names cleanly."""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def _confidence_label(score: float, settings: Settings) -> Literal["High", "Medium", "Low"]:
    if score >= settings.confidence_high_threshold:
        return "High"
    if score >= settings.confidence_medium_threshold:
        return "Medium"
    return "Low"


def _build_explanation(
    matched_terms: list[str],
    matched_fields: list[str],
    raw_cosine: float | None,
    category: str,
    category_boost: float,
    semantic_active: bool,
) -> str:
    """Construct a plain-English `why_relevant` explanation sentence."""
    clauses: list[str] = []

    if matched_terms:
        quoted_terms = _format_human_list([f"'{t}'" for t in matched_terms[:5]])
        readable_fields = _format_human_list(
            [FIELD_DISPLAY_NAMES.get(f, f) for f in matched_fields]
        )
        clauses.append(f"Matched {quoted_terms} in the {readable_fields}")
    elif semantic_active and raw_cosine is not None:
        clauses.append("No exact keyword overlap, but strong conceptual alignment with your question")

    if semantic_active and raw_cosine is not None and raw_cosine > 0.0:
        clauses.append(f"semantically similar to your question ({raw_cosine:.2f})")
    elif not semantic_active:
        clauses.append("ranked via keyword fallback (semantic model unavailable)")

    if category_boost > 0.0:
        clauses.append(f"category '{category}' matches your topic")

    if not clauses:
        return "Relevant to your search terms."

    sentence = "; ".join(clauses)
    return sentence[0].upper() + sentence[1:] + "."


def execute_hybrid_query(
    raw_query: str,
    limit: int = 5,
    category_filter: str | None = None,
    settings: Settings | None = None,
) -> tuple[QueryAnalysis, list[HybridResult], str]:
    """Run Query -> Understanding -> Retrieval -> Ranking -> Explanation."""
    cfg = settings or get_settings()
    analysis = analyze_query(raw_query)

    # Step 1: Retrieve all BM25F matches without applying keyword threshold yet
    bm25_matches, _ = bm25_index.search(
        query=analysis.keywords_query,
        limit=max(bm25_index.num_docs, 1),
        category=category_filter,
        apply_threshold=False,
        settings=cfg,
    )
    bm25_by_id: dict[int, BM25Match] = {m.doc.id: m for m in bm25_matches}

    # Step 2: Determine candidate docs (respecting optional category filter)
    candidate_docs = list(bm25_index.docs.values())
    if category_filter and category_filter.strip():
        cat_clean = category_filter.strip().lower()
        candidate_docs = [d for d in candidate_docs if d.category.lower() == cat_clean]

    candidate_ids = [d.id for d in candidate_docs]

    # Step 3: Semantic similarity scoring (with graceful fallback)
    cosine_by_id = semantic_service.similarity_scores(analysis.original_query, candidate_ids)
    semantic_active = bool(cfg.enable_semantic and semantic_service.is_loaded and cosine_by_id)
    search_mode = "hybrid" if semantic_active else "keyword_fallback"

    results: list[HybridResult] = []
    min_threshold = (
        cfg.hybrid_min_threshold if semantic_active else cfg.hybrid_keyword_only_min_threshold
    )

    for indexed_doc in candidate_docs:
        bm25_match = bm25_by_id.get(indexed_doc.id)
        kw_score = bm25_match.normalized_score if bm25_match else 0.0
        raw_cos = cosine_by_id.get(indexed_doc.id) if semantic_active else None
        # MiniLM cosine similarity on full passages peaks around ~0.75; calibrate to 0-100
        sem_score = (
            min(100.0, round((max(0.0, raw_cos) / 0.75) * 100.0, 1))
            if raw_cos is not None
            else 0.0
        )

        # Skip pure noise documents before applying category boost
        if kw_score == 0.0 and (not semantic_active or (raw_cos is not None and raw_cos < 0.28)):
            continue

        # Apply small boost if document's category matches detected category hint
        # and there is a genuine keyword or semantic signal
        cat_boost = 0.0
        if (
            analysis.detected_category
            and indexed_doc.category.lower() == analysis.detected_category.lower()
            and (kw_score >= 12.0 or (raw_cos is not None and raw_cos >= 0.30))
        ):
            cat_boost = cfg.hybrid_category_boost

        if semantic_active:
            combined = (
                cfg.hybrid_keyword_weight * kw_score
                + cfg.hybrid_semantic_weight * sem_score
                + cat_boost
            )
        else:
            combined = kw_score + cat_boost

        final_score = min(100.0, round(combined, 1))
        if final_score < min_threshold:
            continue

        matched_terms = bm25_match.matched_terms if bm25_match else []
        matched_fields = bm25_match.matched_fields if bm25_match else []
        matched_stems = bm25_match.matched_stems if bm25_match else set()

        snippet = (
            bm25_match.snippet
            if bm25_match
            else extract_best_snippet(
                content=indexed_doc.content,
                description=indexed_doc.description,
                matched_stems={c.primary_stem for c in analysis.concepts},
            )
        )

        explanation = _build_explanation(
            matched_terms=matched_terms,
            matched_fields=matched_fields,
            raw_cosine=raw_cos,
            category=indexed_doc.category,
            category_boost=cat_boost,
            semantic_active=semantic_active,
        )

        results.append(
            HybridResult(
                id=indexed_doc.id,
                name=indexed_doc.name,
                category=indexed_doc.category,
                short_description=truncate_description(indexed_doc.description, 160),
                relevance_score=final_score,
                confidence=_confidence_label(final_score, cfg),
                why_relevant=explanation,
                score_breakdown=ScoreBreakdown(
                    keyword_score=round(kw_score, 1),
                    semantic_score=round(sem_score, 1),
                    category_boost=round(cat_boost, 1),
                    final_score=final_score,
                ),
                matched_terms=matched_terms,
                matched_fields=matched_fields,
                snippet=snippet,
            )
        )

    results.sort(key=lambda r: (-r.relevance_score, -r.score_breakdown.semantic_score, r.id))
    return analysis, results[:limit], search_mode
