"""CRUD, validation, duplicate detection, and index synchronization tests."""

from fastapi.testclient import TestClient


def _sample_payload(**overrides) -> dict:
    base = {
        "name": "Service Level Objectives Guide",
        "category": "engineering",
        "description": "How engineering teams define, measure, and alert on SLO error budgets.",
        "content": (
            "Service level objectives define clear reliability targets for customer-facing APIs. "
            "Teams measure availability and p95 latency over rolling thirty-day windows and use "
            "error budgets to balance feature velocity against operational stability."
        ),
    }
    base.update(overrides)
    return base


def test_create_get_update_patch_delete_lifecycle(empty_client: TestClient) -> None:
    # Create
    create_resp = empty_client.post("/api/documents", json=_sample_payload())
    assert create_resp.status_code == 201
    created = create_resp.json()
    doc_id = created["id"]
    assert created["name"] == "Service Level Objectives Guide"
    assert created["category"] == "Engineering"  # normalized from lowercase

    # Get by ID
    get_resp = empty_client.get(f"/api/documents/{doc_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == doc_id

    # List documents
    list_resp = empty_client.get("/api/documents", params={"category": "Engineering"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Categories count
    cat_resp = empty_client.get("/api/categories")
    assert cat_resp.status_code == 200
    assert cat_resp.json()["total_documents"] == 1
    assert cat_resp.json()["categories"][0] == {"category": "Engineering", "count": 1}

    # Full update (PUT)
    put_payload = _sample_payload(
        name="Updated SLO Handbook",
        category="hr & policy",
        description="Updated handbook describing service reliability expectations across teams.",
    )
    put_resp = empty_client.put(f"/api/documents/{doc_id}", json=put_payload)
    assert put_resp.status_code == 200
    assert put_resp.json()["name"] == "Updated SLO Handbook"
    assert put_resp.json()["category"] == "HR & Policy"

    # Partial update (PATCH)
    patch_resp = empty_client.patch(
        f"/api/documents/{doc_id}",
        json={"description": "Partially updated summary for SLO error budget management."},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["description"] == "Partially updated summary for SLO error budget management."
    assert patch_resp.json()["name"] == "Updated SLO Handbook"

    # Search immediately reflects updated document
    search_resp = empty_client.get("/api/documents/search", params={"q": "error budgets"})
    assert search_resp.status_code == 200
    assert search_resp.json()["total_results"] == 1
    assert search_resp.json()["results"][0]["id"] == doc_id

    # Delete
    del_resp = empty_client.delete(f"/api/documents/{doc_id}")
    assert del_resp.status_code == 204

    # Confirm 404 after deletion and index removal
    after_del = empty_client.get(f"/api/documents/{doc_id}")
    assert after_del.status_code == 404
    assert after_del.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"

    search_after_del = empty_client.get("/api/documents/search", params={"q": "error budgets"})
    assert search_after_del.status_code == 200
    assert search_after_del.json()["total_results"] == 0


def test_duplicate_name_and_content_return_409(empty_client: TestClient) -> None:
    first = empty_client.post("/api/documents", json=_sample_payload())
    assert first.status_code == 201

    # Case-insensitive duplicate name
    dup_name = empty_client.post(
        "/api/documents",
        json=_sample_payload(
            name="service level objectives guide",
            content="Completely different content that is well over fifty characters long for validation.",
        ),
    )
    assert dup_name.status_code == 409
    assert dup_name.json()["error"]["code"] == "DUPLICATE_DOCUMENT"

    # Exact duplicate content under a new name (even with extra whitespace)
    dup_content = empty_client.post(
        "/api/documents",
        json=_sample_payload(
            name="Another Reliability Document",
            content="  " + _sample_payload()["content"].upper() + "  ",
        ),
    )
    assert dup_content.status_code == 409
    assert dup_content.json()["error"]["code"] == "DUPLICATE_DOCUMENT"


def test_not_found_and_validation_errors(empty_client: TestClient) -> None:
    missing = empty_client.get("/api/documents/99999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"

    non_int = empty_client.get("/api/documents/abc")
    assert non_int.status_code == 422
    assert non_int.json()["error"]["code"] == "VALIDATION_ERROR"

    invalid_payload = empty_client.post(
        "/api/documents",
        json={"name": "ab", "category": "x", "description": "short", "content": "too short"},
    )
    assert invalid_payload.status_code == 422
    body = invalid_payload.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert len(body["error"]["details"]["fields"]) == 4


def test_pagination_and_health_endpoint(empty_client: TestClient) -> None:
    for i in range(4):
        resp = empty_client.post(
            "/api/documents",
            json=_sample_payload(
                name=f"Document Number {i + 1}",
                content=f"Unique body text number {i + 1} with enough length to satisfy the fifty character minimum.",
            ),
        )
        assert resp.status_code == 201

    page1 = empty_client.get("/api/documents", params={"page": 1, "page_size": 2})
    assert page1.status_code == 200
    p1 = page1.json()
    assert p1["total"] == 4
    assert p1["total_pages"] == 2
    assert len(p1["items"]) == 2

    # Page size > 50 rejected cleanly with 422
    too_big = empty_client.get("/api/documents", params={"page_size": 51})
    assert too_big.status_code == 422
    assert too_big.json()["error"]["code"] == "VALIDATION_ERROR"

    health = empty_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"
    assert health.json()["document_count"] == 4
    assert health.json()["semantic_model_loaded"] is False
