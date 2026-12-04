# Technical Decisions & Trade-offs (`DECISIONS.md`)

Plain-English interview guide explaining *why* each architectural choice was made and what trade-offs it carries.

---

### 1. Hand-Written BM25F Instead of a Search Library (`rank_bm25` / Whoosh / Elasticsearch)
- **Decision:** Implemented BM25F from scratch in `backend/app/services/bm25.py` with explicit field weights (`name ×3.0`, `category ×2.0`, `description ×1.5`, `content ×1.0`), length normalization (`b = 0.75`), term saturation (`k1 = 1.5`), and `+1`-smoothed Robertson-Sparck Jones IDF.
- **Why:**
  1. Standard single-field BM25 treats title words and body words equally; BM25F normalizes length per field *before* applying field weights, preventing long body text from drowning out short title matches.
  2. `+1` IDF smoothing ensures terms appearing in more than half of a small 15-doc corpus never produce negative or zero IDF.
  3. Complete control over exact-match bonuses, `<mark>` snippet extraction, and explainable matched fields.
- **Trade-off:** Full in-memory rebuild on writes (`O(N)`) is slower than an incremental inverted index at 100k+ docs, but instantaneous (<5 ms) for hundreds/thousands of docs.

---

### 2. Calibrated Max Normalization Instead of Min-Max / Top-Score Normalization
- **Decision:** Normalize raw BM25F scores against a query-specific theoretical strong-match ceiling (`_calibrated_max`), rather than dividing every result by `max_score` in the result set.
- **Why:** Dividing by the top result's raw score forces the best match to `100.0` even if it only matched one weak keyword by accident. Calibrated normalization preserves absolute confidence: a weak partial match scores ~20–30 instead of 100, so relevance thresholds reliably drop off-topic results.
- **Trade-off:** Requires tuning the ceiling multiplier (88% saturation + multi-term bonuses) and corpus-present IDF handling so unseen abbreviations (e.g., `db` with `df=0` expanding to `database`) don't artificially inflate the ceiling.

---

### 3. SQLite + BLOB Embeddings Instead of an External Vector Database
- **Decision:** Store `all-MiniLM-L6-v2` float32 embeddings directly in SQLite (`embedding BLOB`), cache them in memory on startup, and compute cosine similarity with NumPy.
- **Why:** Zero external infrastructure (no Docker, Qdrant, Pinecone, or Chroma server required). For 15–5,000 documents, a vectorized NumPy dot product over unit-normalized float32 vectors finishes in <1 ms and keeps ACID consistency between document text and its embedding in a single database row.
- **Trade-off:** Linear `O(N)` scan per query. Beyond ~50k documents, migrating to `pgvector` (HNSW index) or FAISS would be warranted.

---

### 4. Rule-Based Query Understanding Instead of an LLM Call
- **Decision:** Use deterministic regex prefix stripping, stopword filtering, synonym expansion, and keyword-based category hint detection in `query_understanding.py`.
- **Why:** Zero latency (<1 ms), zero API keys/cost, 100% deterministic and testable in CI, and works offline. Combined with dense embeddings in the hybrid scorer, we still capture semantic intent (`"how do we keep customer data safe"` → `Customer Data Protection and Encryption Standards`) without an LLM dependency.
- **Trade-off:** Cannot rewrite complex multi-hop queries or resolve pronouns across conversational turns; easy to layer an optional LLM rewriter on top later.

---

### 5. Hybrid Fusion (`0.6 × BM25F + 0.4 × Semantic + Category Boost`) & Graceful Fallback
- **Decision:** Combine calibrated BM25F (60%) with calibrated MiniLM cosine similarity (40%) plus a small `+8.0` category hint boost (only when genuine keyword or semantic signal exists), and fall back to `"keyword_fallback"` if MiniLM is disabled or unavailable.
- **Why:**
  - Pure semantic search can miss exact acronyms, error codes, or specific identifiers; pure keyword search misses paraphrases. Hybrid fusion gives precision on exact terms *and* recall on conceptual phrasing.
  - Because `all-MiniLM-L6-v2` passage cosine scores typically cap around `~0.75` for 300-word documents, scaling `cos / 0.75` to `0–100` keeps keyword and semantic scores on comparable scales while still displaying the true raw cosine value in `why_relevant`.
  - Graceful fallback guarantees the service stays 100% operational even without GPU/model weights.

---

### 6. Content Normalization & SHA-256 Duplicate Prevention
- **Decision:** Normalize whitespace and case before computing `content_hash` (`SHA-256`), and check `name` case-insensitively before insert/update, returning `409 DUPLICATE_DOCUMENT`.
- **Why:** Prevents accidental re-uploads that differ only by trailing spaces or casing from polluting search results and skewing IDF statistics.
- **Trade-off:** Near-duplicate documents with minor wording edits still pass; fuzzy deduplication (e.g., MinHash or cosine > 0.98 check) could be added if needed.

---

### 7. Unified Error Envelope & Route Ordering in FastAPI
- **Decision:** Register global exception handlers (`errors.py`) so `400`, `404`, `409`, `422`, `503`, and `500` all return `{"error": {"code": ..., "message": ..., "details": ...}}`, and register `search.router` before `documents.router` so `/api/documents/search` is matched before `/api/documents/{doc_id}`.
- **Why:** Gives the React frontend one predictable error-parsing path (`ApiClientError`) and ensures SQLAlchemy errors never leak internal stack traces (`503 DATABASE_UNAVAILABLE`).
