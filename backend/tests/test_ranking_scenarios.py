"""Ranking scenario tests covering single-doc, multi-doc, synonym, NL, semantic, and fallback."""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.services.semantic import semantic_service


def _require_semantic_model() -> None:
    """Skip hybrid-ranking assertions when the MiniLM model could not be loaded (e.g. offline)."""
    if not semantic_service.is_loaded:
        pytest.skip("Semantic model 'all-MiniLM-L6-v2' not available (offline or not cached).")


def test_single_highly_relevant_document(seeded_client: TestClient) -> None:
    resp = seeded_client.get("/api/documents/search", params={"q": "password reset procedure"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_results"] == 1
    top = data["results"][0]
    assert top["name"] == "Account Security and Password Reset Procedure"
    assert top["relevance_score"] >= 80.0


def test_multiple_relevant_documents_ordered_sensibly(seeded_client: TestClient) -> None:
    resp_design = seeded_client.get("/api/documents/search", params={"q": "database design"})
    assert resp_design.status_code == 200
    names = [r["name"] for r in resp_design.json()["results"]]
    assert names[0] == "Relational Database Schema Design Guide"
    assert "Database Indexing and Query Optimization Guide" in names[:3]
    assert "Database Backup and Disaster Recovery Runbook" in names[:3]

    resp_db = seeded_client.get("/api/documents/search", params={"q": "database"})
    assert resp_db.status_code == 200
    top_three_categories = [r["category"] for r in resp_db.json()["results"][:3]]
    assert top_three_categories == ["Database", "Database", "Database"]


def test_synonym_expansion_finds_indexing_doc(seeded_client: TestClient) -> None:
    resp = seeded_client.get("/api/documents/search", params={"q": "db indexing"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_results"] >= 1
    assert data["results"][0]["name"] == "Database Indexing and Query Optimization Guide"
    assert "database" in data["normalized_query_terms"]


def test_no_meaningful_result_for_unrelated_queries(seeded_client: TestClient) -> None:
    for q in ["chocolate cake recipe", "football world cup"]:
        kw = seeded_client.get("/api/documents/search", params={"q": q})
        assert kw.status_code == 200
        assert kw.json()["results"] == []

        nl = seeded_client.post("/api/query", json={"query": q, "limit": 5})
        assert nl.status_code == 200
        assert nl.json()["results"] == []


def test_natural_language_database_design_query(seeded_client: TestClient) -> None:
    _require_semantic_model()
    resp = seeded_client.post(
        "/api/query",
        json={"query": "Where can I find information about database design?", "limit": 5},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["detected_category"] == "Database"
    assert data["search_mode"] == "hybrid"
    assert len(data["results"]) >= 2
    top = data["results"][0]
    assert top["name"] == "Relational Database Schema Design Guide"
    assert top["confidence"] == "High"
    assert top["why_relevant"]
    assert top["score_breakdown"]["category_boost"] > 0


def test_semantic_customer_data_safety_query(seeded_client: TestClient) -> None:
    _require_semantic_model()
    resp = seeded_client.post(
        "/api/query",
        json={"query": "how do we keep customer data safe", "limit": 5},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["detected_category"] == "Security"
    assert data["search_mode"] == "hybrid"
    assert len(data["results"]) >= 1
    top = data["results"][0]
    assert top["name"] == "Customer Data Protection and Encryption Standards"
    assert top["category"] == "Security"
    assert top["score_breakdown"]["semantic_score"] > 50.0


def test_semantic_disabled_falls_back_to_keyword_mode(empty_client: TestClient) -> None:
    # Create one document in the empty_client (which has ENABLE_SEMANTIC=false)
    create_resp = empty_client.post(
        "/api/documents",
        json={
            "name": "Database Migration Runbook",
            "category": "Database",
            "description": "Step-by-step instructions for safe zero-downtime database schema migrations.",
            "content": (
                "Every database migration must run forward-only in staging before production. "
                "Verify lock timeouts, backup snapshots, and rollback scripts prior to execution."
            ),
        },
    )
    assert create_resp.status_code == 201

    health = empty_client.get("/api/health").json()
    assert health["semantic_model_loaded"] is False

    nl_resp = empty_client.post(
        "/api/query",
        json={"query": "Where can I find information about database migration?", "limit": 5},
    )
    assert nl_resp.status_code == 200
    data = nl_resp.json()
    assert data["search_mode"] == "keyword_fallback"
    assert len(data["results"]) == 1
    assert data["results"][0]["name"] == "Database Migration Runbook"
    assert data["results"][0]["score_breakdown"]["semantic_score"] == 0.0
    assert "keyword fallback" in data["results"][0]["why_relevant"].lower()
