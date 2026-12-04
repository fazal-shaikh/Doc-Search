"""Edge-case validation and response contract tests for search endpoints."""

from fastapi.testclient import TestClient


def test_keyword_search_query_validation_errors(seeded_client: TestClient) -> None:
    # Empty / whitespace-only -> 400 EMPTY_QUERY
    for bad_q in ["", "   ", "\t\n"]:
        resp = seeded_client.get("/api/documents/search", params={"q": bad_q})
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "EMPTY_QUERY"

    # Missing q -> 400 EMPTY_QUERY
    missing = seeded_client.get("/api/documents/search")
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "EMPTY_QUERY"

    # Shorter than 2 meaningful characters or punctuation only -> 400 QUERY_TOO_SHORT
    for short_q in ["a", "x", "?!."]:
        resp = seeded_client.get("/api/documents/search", params={"q": short_q})
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "QUERY_TOO_SHORT"
        assert "hint" in resp.json()["error"]["details"]

    # Stopwords-only -> 400 QUERY_TOO_SHORT
    stopwords_resp = seeded_client.get("/api/documents/search", params={"q": "the and is of"})
    assert stopwords_resp.status_code == 400
    assert stopwords_resp.json()["error"]["code"] == "QUERY_TOO_SHORT"

    # Longer than 500 characters -> 400 QUERY_TOO_LONG
    long_resp = seeded_client.get("/api/documents/search", params={"q": "database " * 60})
    assert long_resp.status_code == 400
    assert long_resp.json()["error"]["code"] == "QUERY_TOO_LONG"


def test_nl_query_validation_errors(seeded_client: TestClient) -> None:
    empty = seeded_client.post("/api/query", json={"query": "   ", "limit": 5})
    assert empty.status_code == 400
    assert empty.json()["error"]["code"] == "EMPTY_QUERY"

    stopwords_only = seeded_client.post("/api/query", json={"query": "how do I find the", "limit": 5})
    assert stopwords_only.status_code == 400
    assert stopwords_only.json()["error"]["code"] == "QUERY_TOO_SHORT"

    too_long = seeded_client.post("/api/query", json={"query": "z" * 501, "limit": 5})
    assert too_long.status_code == 400
    assert too_long.json()["error"]["code"] == "QUERY_TOO_LONG"


def test_no_results_returns_200_with_helpful_message(seeded_client: TestClient) -> None:
    kw_resp = seeded_client.get("/api/documents/search", params={"q": "chocolate cake recipe"})
    assert kw_resp.status_code == 200
    kw_data = kw_resp.json()
    assert kw_data["results"] == []
    assert kw_data["total_results"] == 0
    assert kw_data["message"]
    assert kw_data["suggestion"]

    nl_resp = seeded_client.post("/api/query", json={"query": "football world cup winners", "limit": 5})
    assert nl_resp.status_code == 200
    nl_data = nl_resp.json()
    assert nl_data["results"] == []
    assert nl_data["total_results"] == 0
    assert nl_data["message"]
    assert nl_data["suggestion"]


def test_keyword_search_snippet_highlighting_and_category_filter(seeded_client: TestClient) -> None:
    resp = seeded_client.get(
        "/api/documents/search",
        params={"q": "database", "category": "Database", "limit": 10},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_results"] == 3
    for item in data["results"]:
        assert item["category"] == "Database"
        assert len(item["short_description"]) <= 163
        assert "<mark>" in item["snippet"]
        assert 0.0 <= item["relevance_score"] <= 100.0
