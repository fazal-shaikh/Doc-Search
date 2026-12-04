# DocSearch — Document Intelligence & Search System

## 1. Overview

DocSearch is a full-stack document knowledge base and hybrid search engine designed for transparent, explainable retrieval. It combines a **hand-written multi-field BM25F ranking engine** with optional **dense semantic embeddings (`all-MiniLM-L6-v2`)**, deterministic natural-language query understanding, human-readable relevance explanations, and a clean React + Tailwind management UI.

---

## 2. Technology Stack & Selection Rationale

| Layer | Choice | Why It Was Selected |
|---|---|---|
| **API Framework** | **FastAPI + Pydantic v2** | High performance, strict runtime type validation, clean dependency injection, and automatic interactive OpenAPI (`/docs`) documentation. |
| **Database & ORM** | **SQLite + SQLAlchemy 2.0** | Zero-setup embedded storage that is ideal for small-to-medium internal knowledge bases; SQLAlchemy 2.0 keeps models portable so migrating to PostgreSQL requires only changing `DATABASE_URL`. |
| **Keyword Ranking** | **Hand-written BM25F** | Full transparency and interview-ready explainability over field weights, length normalization, saturation, exact bonuses, and score calibration without black-box library defaults. |
| **Semantic Search** | **`sentence-transformers` (`all-MiniLM-L6-v2`) + NumPy** | Lightweight 384-dimensional model (~90 MB) that runs smoothly on CPU. Embeddings are stored as `float32` BLOBs directly in SQLite and compared via NumPy cosine similarity—no external vector DB needed. |
| **Frontend** | **React 18 + Vite + TypeScript + Tailwind CSS** | Fast HMR developer experience, type-safe API contracts, and clean responsive styling without heavy UI framework overhead. |
| **Testing** | **pytest + FastAPI `TestClient`** | Fast, isolated end-to-end HTTP testing using temporary SQLite databases. |

---

## 3. Project Architecture

```
+-------------------------------------------------------------------+
|                     React + TypeScript UI (Vite)                  |
|      [ Search Page (Keyword / AI Mode) ]   [ Documents CRUD ]     |
+---------------------------------+---------------------------------+
                                  | HTTP / JSON (/api/*)
                                  v
+-------------------------------------------------------------------+
|                        FastAPI Application                        |
|   main.py (CORS, lifespan, global exception handlers -> JSON)     |
|   routers/search.py              routers/documents.py             |
+-----------------+-------------------------------+-----------------+
                  |                               |
                  v                               v
+-----------------------------------+   +---------------------------+
|          Search Services          |   |     Document Service      |
|  - query_understanding.py         |   |  - validation & hashing   |
|  - text_processing.py             |   |  - duplicate checks (409) |
|  - bm25.py (in-memory BM25F)      |   |  - pagination & CRUD      |
|  - semantic.py (MiniLM + NumPy)   |   +-------------+-------------+
|  - hybrid.py (fusion + why)       |                 |
+-----------------+-----------------+                 |
                  |                                   |
                  +-----------------+-----------------+
                                    v
+-------------------------------------------------------------------+
|                 SQLite (`backend/data/documents.db`)              |
|   `documents` table (metadata, content, content_hash, embedding)  |
|   + In-memory BM25F index & float32 embedding cache (synced)      |
+-------------------------------------------------------------------+
```

---

## 4. Database Structure

Table: `documents` (defined in `backend/app/models.py`)

| Column | Type | Constraints | Purpose |
|---|---|---|---|
| `id` | `INTEGER` | Primary Key, Autoincrement | Unique document identifier |
| `name` | `TEXT(200)` | `NOT NULL`, `UNIQUE`, Indexed, 3–200 chars | Document title (duplicate names rejected with `409`) |
| `category` | `TEXT(50)` | `NOT NULL`, Indexed, 2–50 chars | Normalized category label (e.g., `"HR & Policy"`, `"Database"`) |
| `description` | `TEXT(500)` | `NOT NULL`, 10–500 chars | Concise summary displayed in search cards |
| `content` | `TEXT` | `NOT NULL`, min 50 chars | Full body text |
| `content_hash` | `TEXT(64)` | `NOT NULL`, `UNIQUE` | SHA-256 of whitespace/case-normalized content (`409` on duplicates) |
| `embedding` | `BLOB` | Nullable | `float32` MiniLM vector of `name + description + content` |
| `created_at` | `DATETIME` | `NOT NULL`, UTC | Creation timestamp |
| `updated_at` | `DATETIME` | `NOT NULL`, UTC, auto-updates | Last modification timestamp |

---

## 5. API Endpoints

All endpoints are prefixed with `/api`. The assignment's example `GET /documents/search?q=database` is served at `GET /api/documents/search?q=database` (the prefix keeps API routes separate from the frontend's dev-server proxy).

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/documents` | Create a document (`201 Created`; validates fields, computes embedding, refreshes index) |
| `GET` | `/api/documents` | List documents with `?category=`, `?page=`, `?page_size=` (max 50), sorted by `updated_at DESC` |
| `GET` | `/api/documents/{id}` | Retrieve full document by ID (`404` if missing) |
| `PUT` | `/api/documents/{id}` | Full replacement update (re-validates, re-embeds, refreshes index) |
| `PATCH` | `/api/documents/{id}` | Partial update |
| `DELETE` | `/api/documents/{id}` | Delete document (`204 No Content`) and refresh index |
| `GET` | `/api/categories` | Distinct categories with document counts |
| `GET` | `/api/health` | Database connectivity status and whether the semantic model is loaded |
| `GET` | `/api/documents/search` | Hand-written BM25F keyword search (`?q=`, `?limit=`, `?category=`) |
| `POST` | `/api/query` | Hybrid natural-language query (`{"query": "...", "limit": 5}`) |

### Example Keyword Search (`GET /api/documents/search?q=db+indexing&limit=5`)

```json
{
  "query": "db indexing",
  "normalized_query_terms": ["db", "database", "indexing"],
  "total_results": 4,
  "took_ms": 1.42,
  "search_mode": "bm25f_keyword",
  "results": [
    {
      "id": 2,
      "name": "Database Indexing and Query Optimization Guide",
      "category": "Database",
      "short_description": "How to design B-tree and composite indexes, read query execution plans, and eliminate slow full-table scans.",
      "relevance_score": 82.0,
      "matched_terms": ["database", "indexing"],
      "matched_fields": ["name", "category", "description", "content"],
      "snippet": "Effective <mark>database</mark> <mark>indexing</mark> is the fastest way to reduce query latency without scaling hardware."
    }
  ],
  "message": null,
  "suggestion": null
}
```

### Example Natural-Language Query (`POST /api/query`)

Request:
```json
{
  "query": "Where can I find information about database design?",
  "limit": 5
}
```

Response:
```json
{
  "original_query": "Where can I find information about database design?",
  "interpreted_terms": ["database", "design"],
  "detected_category": "Database",
  "detected_intent": "lookup",
  "search_mode": "hybrid",
  "total_results": 3,
  "took_ms": 18.6,
  "results": [
    {
      "id": 1,
      "name": "Relational Database Schema Design Guide",
      "category": "Database",
      "short_description": "Best practices for relational schema modeling, normalization, foreign key constraints, and zero-downtime schema evolution.",
      "relevance_score": 82.9,
      "confidence": "High",
      "why_relevant": "Matched 'database' and 'design' in the title, category, and content; semantically similar to your question (0.36); category 'Database' matches your topic.",
      "score_breakdown": {
        "keyword_score": 92.8,
        "semantic_score": 48.1,
        "category_boost": 8.0,
        "final_score": 82.9
      },
      "matched_terms": ["database", "design"],
      "matched_fields": ["name", "category", "content"],
      "snippet": "Well-structured relational <mark>database</mark> <mark>design</mark> begins with clear entity modeling and disciplined normalization."
    }
  ],
  "message": null,
  "suggestion": null
}
```

### Consistent Error Envelope

```json
{
  "error": {
    "code": "QUERY_TOO_SHORT",
    "message": "Query contains only common stopwords. Please include specific topic keywords.",
    "details": {
      "query": "the and is of",
      "hint": "Try a specific topic such as 'database indexing', 'password reset', or 'remote work policy'."
    }
  }
}
```

---

## 6. Search & Ranking Approach

### 6.1 Text Processing (`text_processing.py`)
1. Lowercasing and regex alphanumeric tokenization (`[a-z0-9]+`).
2. Stopword removal (English stopwords + query filler words like `find`, `keep`).
3. Lightweight deterministic suffix stemming (special domain stems like `databases -> database`, `indexing -> index`, plus `-ies`, `-ing`, `-ed`, `-tion`, `-ment`, `-s` rules).
4. Curated synonym expansion grouped per query concept (`db -> database`, `sql -> database/query`, `auth -> authentication/password/security`, `ml -> machine learning`, `hr -> human resources/employee/policy`, `safe -> security/protection/safeguard`).

### 6.2 Hand-Written BM25F (`bm25.py`)
Field weights (`config.py`):
- `name`: **3.0**
- `category`: **2.0**
- `description`: **1.5**
- `content`: **1.0**

Parameters: `k1 = 1.5`, `b = 0.75`.

For each document $d$, field $f$, and query stem $t$:
$$\tilde{tf}_{d,f}(t) = \frac{tf_{d,f}(t)}{(1 - b) + b \cdot \frac{L_{d,f}}{\text{avgdl}_f}}$$

$$\tilde{tf}_d(t) = \sum_{f} w_f \cdot \tilde{tf}_{d,f}(t)$$

$$\text{IDF}(t) = \ln\left(1 + \frac{N - df(t) + 0.5}{df(t) + 0.5}\right)$$

$$\text{BM25F}(d, Q) = \sum_{t \in Q} \text{IDF}(t) \cdot \frac{\tilde{tf}_d(t) \cdot (k_1 + 1)}{\tilde{tf}_d(t) + k_1}$$

### 6.3 Bonuses, Calibration & Thresholds
- **Exact title match** (`+3.0`): normalized query matches document `name` exactly.
- **Exact phrase match** (`+1.5`): multi-word query phrase appears verbatim in `name`, `description`, or `content`.
- **Full coverage bonus** (`+1.2`): document contains matches for all meaningful query concepts.
- **Calibrated normalization (0–100)**: raw scores are divided by a query-dependent theoretical ceiling (using corpus-present term IDFs at 88% BM25 saturation plus applicable multi-term bonuses) rather than dividing by `max(results)`, preventing weak noise matches from inflating to 100.
- **Minimum relevance threshold**: keyword results below `18.0` are dropped (`results: []` with a helpful suggestion instead of returning unrelated docs).

### 6.4 Hybrid Natural-Language Pipeline (`query_understanding.py`, `semantic.py`, `hybrid.py`)
1. **Query understanding**: strips leading conversational prefixes (`"where can I find information about"`, `"how do we"`, `"what is"`), extracts keywords + synonyms, classifies intent (`procedure`, `policy`, `lookup`, `definition`, `informational`), and detects a `category_hint`.
2. **Score fusion**:
   $$\text{Final} = \min\Big(100,\; 0.6 \times \text{BM25F}_{\text{norm}} + 0.4 \times \text{Semantic}_{0\text{–}100} + \text{CategoryBoost}\Big)$$
   where $\text{Semantic}_{0\text{–}100} = \min(100,\; \frac{\max(0, \cos)}{0.75} \times 100)$ and `CategoryBoost` (`+8.0`) applies when the document category matches `detected_category` and there is genuine keyword or semantic signal.
3. **Graceful fallback**: if `ENABLE_SEMANTIC=false` or the model fails to load, `POST /api/query` automatically switches to `search_mode = "keyword_fallback"`.
4. **Confidence & explanations**: scores map to `High` ($\ge 68$), `Medium` ($\ge 42$), or `Low` ($< 42$); results below threshold (`26.0` hybrid / `20.0` fallback) are dropped; each result builds a human-readable `why_relevant` sentence and `score_breakdown`.

---

## 7. Sample Data & Test Scenarios

The seed loader (`backend/app/seed/sample_documents.json`) populates 15 fictional documents across 7 categories (`Database`, `Security`, `Engineering`, `HR & Policy`, `Finance`, `Product`, `Data Science`).

| Scenario | Example Query | Mode | Expected Outcome |
|---|---|---|---|
| Single high-relevance doc | `password reset procedure` | Keyword | Only `Account Security and Password Reset Procedure` ranks high (~97.1) |
| Multiple relevant docs | `database design` | Keyword | `Relational Database Schema Design Guide` #1, followed by `Database Indexing` & `Database Backup` |
| Broad multi-doc topic | `database` | Keyword | All 3 `Database` docs occupy ranks #1–#3 (>90 score) |
| Synonym expansion | `db indexing` | Keyword | `Database Indexing and Query Optimization Guide` ranks #1 (~82.0) |
| Natural-language lookup | `Where can I find information about database design?` | NL Hybrid | `Relational Database Schema Design Guide` #1 (`High` confidence, `Database` hint) |
| Semantic intent match | `how do we keep customer data safe` | NL Hybrid | `Customer Data Protection and Encryption Standards` (`Security`) ranks #1 |
| Unrelated / no match | `chocolate cake recipe` / `football world cup` | Both | Empty `results: []` (`200 OK`) with helpful message & suggestion |

---

## 8. How to Run

### Backend
```bash
cd doc-search/backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- Swagger UI: `http://127.0.0.1:8000/docs`
- First startup automatically creates `backend/data/documents.db`, seeds 15 documents, and downloads the ~90 MB `all-MiniLM-L6-v2` model from HuggingFace (cached locally for subsequent runs).
- To disable semantic search and run purely in fast keyword fallback mode:
  ```bash
  # PowerShell:
  $env:ENABLE_SEMANTIC="false"
  uvicorn app.main:app --reload --port 8000
  ```

### Frontend
```bash
cd doc-search/frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

### Automated Tests
```bash
cd doc-search/backend
pytest tests -v
```
> Tests that check semantic (hybrid) ranking need the `all-MiniLM-L6-v2` model. If it is not cached and cannot be downloaded (offline machine), those tests are **skipped** rather than failed; all keyword, CRUD, validation and fallback tests still run.

---

## 9. Key Assumptions
- Single-tenant internal knowledge base without user authentication or per-document ACLs.
- Documents are English prose ranging from short guides to medium-length SOPs (~150–400 words).
- Corpus size is small-to-moderate (tens to low thousands of documents), fitting comfortably in process memory.

---

## 10. Known Limitations
- **Full in-memory index rebuild**: every create/update/delete reloads all documents from SQLite to rebuild the BM25F index, which does not scale to millions of documents.
- **Linear semantic scan**: cosine similarity is computed against all cached document vectors in NumPy (`O(N)` per query).
- **English-only lightweight stemming**: suffix rules and the curated synonym dictionary are tailored to English technical/business terminology.
- **Rule-based query understanding**: prefix stripping and category hint rules are deterministic and fast, but cannot interpret complex multi-clause reasoning.
- **SQLite write concurrency**: SQLite serializes concurrent writes; fine for single-node demos, limiting under heavy multi-worker write loads.

---

## 11. Future Improvements
- **PostgreSQL + `tsvector` + `pgvector`**: move persistence, full-text indexing, and HNSW vector indexing out of process memory for horizontal scalability.
- **Cross-encoder re-ranking**: re-score the top 20 hybrid candidates with a cross-encoder (e.g., `ms-marco-MiniLM-L-6-v2`) for higher precision.
- **Incremental index updates**: update postings lists and IDF counters per document mutation instead of full corpus rebuilds.
- **Evaluation harness**: measure offline ranking quality with MRR and nDCG@k over a labeled golden query dataset.
- **File ingestion & chunking**: support PDF/Markdown uploads split into overlapping passages for long documents.
