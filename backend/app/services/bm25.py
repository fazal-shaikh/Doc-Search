"""Hand-written BM25F ranking engine with an in-memory multi-field inverted index."""

from collections import Counter
from dataclasses import dataclass, field
import math
import re
from threading import RLock

from app.config import Settings, get_settings
from app.models import Document
from app.services.text_processing import (
    QueryConcept,
    extract_best_snippet,
    process_query,
    tokenize,
    truncate_description,
)

FIELDS = ("name", "category", "description", "content")


@dataclass
class IndexedDocument:
    """Precomputed token statistics and metadata for a single document."""

    id: int
    name: str
    category: str
    description: str
    content: str
    normalized_name: str
    normalized_description: str
    normalized_content: str
    field_tf: dict[str, Counter[str]]
    field_len: dict[str, int]
    all_stems: set[str]


@dataclass
class BM25Match:
    """Scored keyword search candidate produced by the BM25F index."""

    doc: IndexedDocument
    raw_score: float
    normalized_score: float
    matched_terms: list[str]
    matched_stems: set[str]
    matched_fields: list[str]
    snippet: str
    short_description: str


@dataclass
class BM25Index:
    """In-memory BM25F index rebuilt on startup and refreshed after every write."""

    docs: dict[int, IndexedDocument] = field(default_factory=dict)
    doc_freq: Counter[str] = field(default_factory=Counter)
    avg_field_len: dict[str, float] = field(default_factory=lambda: {f: 0.0 for f in FIELDS})
    num_docs: int = 0
    _lock: RLock = field(default_factory=RLock, repr=False)

    def rebuild(self, documents: list[Document]) -> None:
        """Rebuild all field lengths, term frequencies, and IDF counts from DB rows."""
        with self._lock:
            new_docs: dict[int, IndexedDocument] = {}
            new_df: Counter[str] = Counter()
            total_len = {f: 0 for f in FIELDS}

            for doc in documents:
                field_tokens = {
                    "name": tokenize(doc.name),
                    "category": tokenize(doc.category),
                    "description": tokenize(doc.description),
                    "content": tokenize(doc.content),
                }
                field_tf = {f: Counter(toks) for f, toks in field_tokens.items()}
                field_len = {f: len(toks) for f, toks in field_tokens.items()}
                all_stems: set[str] = set()
                for f in FIELDS:
                    total_len[f] += field_len[f]
                    all_stems.update(field_tf[f].keys())

                for stem in all_stems:
                    new_df[stem] += 1

                new_docs[doc.id] = IndexedDocument(
                    id=doc.id,
                    name=doc.name,
                    category=doc.category,
                    description=doc.description,
                    content=doc.content,
                    normalized_name=re.sub(r"\s+", " ", doc.name.strip().lower()),
                    normalized_description=re.sub(r"\s+", " ", doc.description.strip().lower()),
                    normalized_content=re.sub(r"\s+", " ", doc.content.strip().lower()),
                    field_tf=field_tf,
                    field_len=field_len,
                    all_stems=all_stems,
                )

            n = len(new_docs)
            self.docs = new_docs
            self.doc_freq = new_df
            self.num_docs = n
            self.avg_field_len = {
                f: (total_len[f] / n) if n > 0 else 0.0
                for f in FIELDS
            }

    def idf(self, stem: str) -> float:
        """Robertson-Sparck Jones IDF with +1 smoothing so common terms stay positive."""
        n = self.num_docs
        if n == 0:
            return 0.0
        df = self.doc_freq.get(stem, 0)
        return math.log(1.0 + (n - df + 0.5) / (df + 0.5))

    def _field_weights(self, settings: Settings) -> dict[str, float]:
        return {
            "name": settings.bm25_weight_name,
            "category": settings.bm25_weight_category,
            "description": settings.bm25_weight_description,
            "content": settings.bm25_weight_content,
        }

    def _score_document(
        self,
        indexed_doc: IndexedDocument,
        concepts: list[QueryConcept],
        clean_phrase: str,
        settings: Settings,
    ) -> tuple[float, list[str], set[str], list[str]]:
        """Compute BM25F score plus exact/coverage bonuses for a single document."""
        weights = self._field_weights(settings)
        k1 = settings.bm25_k1
        b = settings.bm25_b

        total_bm25 = 0.0
        matched_concepts = 0
        matched_terms: list[str] = []
        matched_stems: set[str] = set()
        matched_fields_set: set[str] = set()

        for concept in concepts:
            best_concept_score = 0.0
            best_stem_hit: str | None = None
            best_display: str | None = None
            concept_fields: set[str] = set()

            for idx, stem in enumerate(concept.expanded_stems):
                if stem not in indexed_doc.all_stems:
                    continue

                # Compute BM25F pseudo term-frequency across weighted fields
                weighted_tf = 0.0
                hit_fields: set[str] = set()
                for fname in FIELDS:
                    tf = indexed_doc.field_tf[fname].get(stem, 0)
                    if tf == 0:
                        continue
                    hit_fields.add(fname)
                    avgdl = max(self.avg_field_len[fname], 1.0)
                    dl = indexed_doc.field_len[fname]
                    norm_tf = tf / ((1.0 - b) + b * (dl / avgdl))
                    weighted_tf += weights[fname] * norm_tf

                if weighted_tf <= 0.0:
                    continue

                tf_saturation = (weighted_tf * (k1 + 1.0)) / (weighted_tf + k1)
                term_score = self.idf(stem) * tf_saturation

                # Slight preference for direct term over expanded synonym when scores tie
                if idx > 0:
                    term_score *= 0.92

                if term_score > best_concept_score:
                    best_concept_score = term_score
                    best_stem_hit = stem
                    best_display = concept.display_terms[min(idx, len(concept.display_terms) - 1)]
                    concept_fields = hit_fields

            if best_stem_hit is not None:
                total_bm25 += best_concept_score
                matched_concepts += 1
                matched_stems.add(best_stem_hit)
                if best_display and best_display not in matched_terms:
                    matched_terms.append(best_display)
                matched_fields_set.update(concept_fields)

        if matched_concepts == 0:
            return 0.0, [], set(), []

        raw_score = total_bm25

        # Bonus 1: Exact document name match
        if clean_phrase and indexed_doc.normalized_name == clean_phrase:
            raw_score += settings.bonus_exact_name

        # Bonus 2: Exact phrase match in name, description, or content (multi-word queries)
        if len(concepts) >= 2 and len(clean_phrase) >= 4:
            phrase_pattern = rf"\b{re.escape(clean_phrase)}\b"
            if (
                re.search(phrase_pattern, indexed_doc.normalized_name)
                or re.search(phrase_pattern, indexed_doc.normalized_description)
                or re.search(phrase_pattern, indexed_doc.normalized_content)
            ):
                raw_score += settings.bonus_exact_phrase

        # Bonus 3: Full query term coverage (all query concepts present)
        if len(concepts) >= 2 and matched_concepts == len(concepts):
            raw_score += settings.bonus_full_coverage

        ordered_fields = [f for f in FIELDS if f in matched_fields_set]
        return raw_score, matched_terms, matched_stems, ordered_fields

    def _calibrated_max(self, concepts: list[QueryConcept], settings: Settings) -> float:
        """Compute a theoretical strong-match ceiling so weak noise cannot normalize to 100."""
        idf_sum = 0.0
        for concept in concepts:
            # Prefer IDF of stems that actually exist in the corpus so unseen abbreviations
            # (e.g. 'db' -> 'database') don't inflate the ceiling with df=0 IDF.
            present_idfs = [
                self.idf(stem)
                for stem in concept.expanded_stems
                if self.doc_freq.get(stem, 0) > 0
            ]
            if present_idfs:
                idf_sum += max(present_idfs)
            else:
                idf_sum += self.idf(concept.primary_stem)

        # Strong match reaches ~88% of BM25F saturation (k1 + 1) across weighted fields
        base_ceiling = idf_sum * (settings.bm25_k1 + 1.0) * 0.88
        bonus_ceiling = 0.0
        if len(concepts) >= 2:
            bonus_ceiling += settings.bonus_exact_phrase + settings.bonus_full_coverage
        return max(base_ceiling + bonus_ceiling, 1.0)

    def search(
        self,
        query: str,
        limit: int = 10,
        category: str | None = None,
        apply_threshold: bool = True,
        settings: Settings | None = None,
    ) -> tuple[list[BM25Match], list[str]]:
        """Execute BM25F search across indexed documents.

        Returns:
            matches: ranked BM25Match list (filtered by threshold if apply_threshold=True)
            normalized_terms: processed query terms for response metadata
        """
        cfg = settings or get_settings()
        concepts, normalized_terms = process_query(query)
        if not concepts:
            return [], []

        clean_phrase = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", query.lower())).strip()
        category_filter = category.strip().lower() if category and category.strip() else None

        with self._lock:
            if self.num_docs == 0:
                return [], normalized_terms

            calibrated_max = self._calibrated_max(concepts, cfg)
            candidates: list[BM25Match] = []

            for indexed_doc in self.docs.values():
                if category_filter and indexed_doc.category.lower() != category_filter:
                    continue

                raw_score, matched_terms, matched_stems, matched_fields = self._score_document(
                    indexed_doc=indexed_doc,
                    concepts=concepts,
                    clean_phrase=clean_phrase,
                    settings=cfg,
                )
                if raw_score <= 0.0:
                    continue

                norm_score = min(100.0, round((raw_score / calibrated_max) * 100.0, 1))
                if apply_threshold and norm_score < cfg.keyword_min_threshold:
                    continue

                snippet = extract_best_snippet(
                    content=indexed_doc.content,
                    description=indexed_doc.description,
                    matched_stems=matched_stems,
                )
                candidates.append(
                    BM25Match(
                        doc=indexed_doc,
                        raw_score=raw_score,
                        normalized_score=norm_score,
                        matched_terms=matched_terms,
                        matched_stems=matched_stems,
                        matched_fields=matched_fields,
                        snippet=snippet,
                        short_description=truncate_description(indexed_doc.description, 160),
                    )
                )

            candidates.sort(key=lambda m: (-m.normalized_score, -m.raw_score, m.doc.id))
            return candidates[:limit], normalized_terms


# Process-wide singleton BM25F index
bm25_index = BM25Index()


def refresh_index_from_db(db) -> int:
    """Reload all documents from SQLAlchemy session and refresh BM25F + semantic cache."""
    from sqlalchemy import select
    from app.services.semantic import semantic_service

    docs = list(db.execute(select(Document)).scalars().all())
    bm25_index.rebuild(docs)
    semantic_service.refresh_cache(docs)
    return len(docs)
