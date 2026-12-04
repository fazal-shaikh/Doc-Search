"""Deterministic, rule-based natural-language query understanding."""

from dataclasses import dataclass
import re

from app.services.text_processing import QueryConcept, process_query

# Leading conversational prefixes stripped before keyword extraction
QUESTION_PREFIXES: tuple[str, ...] = (
    r"^where can i find information about\b",
    r"^where can i find details about\b",
    r"^where can i find\b",
    r"^where do i find\b",
    r"^can you tell me about\b",
    r"^could you explain\b",
    r"^please explain\b",
    r"^i would like to know about\b",
    r"^i want to know about\b",
    r"^tell me about\b",
    r"^how do we\b",
    r"^how do i\b",
    r"^how can i\b",
    r"^how to\b",
    r"^what is the\b",
    r"^what are the\b",
    r"^what is\b",
    r"^what are\b",
    r"^who handles\b",
    r"^looking for\b",
)

# Category hint rules: (canonical category, trigger phrases/tokens)
CATEGORY_HINT_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Database",
        (
            "database", "databases", "db", "sql", "schema", "indexing", "index",
            "query optimization", "backup", "disaster recovery", "point in time",
        ),
    ),
    (
        "Security",
        (
            "security", "password", "passwords", "mfa", "auth", "authentication",
            "encryption", "encrypt", "pii", "data protection", "data safe",
            "customer data", "compromised", "lockout",
        ),
    ),
    (
        "Engineering",
        (
            "engineering", "rest api", "api", "endpoint", "endpoints", "versioning",
            "ci/cd", "cicd", "pipeline", "deployment", "deploy", "canary", "rollback",
        ),
    ),
    (
        "HR & Policy",
        (
            "hr", "human resources", "policy", "policies", "remote work", "hybrid",
            "onboarding", "employee", "benefits", "flexible schedule", "ergonomics",
        ),
    ),
    (
        "Finance",
        (
            "finance", "travel", "expense", "expenses", "reimbursement", "per diem",
            "budget", "budgeting", "procurement", "purchase order", "vendor",
        ),
    ),
    (
        "Product",
        (
            "product", "discovery", "prioritization", "rice", "roadmap", "okr",
            "okrs", "feedback", "triage", "release notes",
        ),
    ),
    (
        "Data Science",
        (
            "data science", "machine learning", "ml", "model evaluation", "drift",
            "a/b testing", "ab testing", "experimentation", "statistical power",
        ),
    ),
)


@dataclass(frozen=True)
class QueryAnalysis:
    """Structured output from rule-based NL query understanding."""

    original_query: str
    stripped_query: str
    keywords_query: str
    concepts: list[QueryConcept]
    interpreted_terms: list[str]
    detected_intent: str
    detected_category: str | None


def _detect_intent(lowered_query: str) -> str:
    """Classify the user's question intent deterministically."""
    if re.search(r"\b(how to|how do|steps|procedure|process|runbook|checklist)\b", lowered_query):
        return "procedure"
    if re.search(r"\b(policy|policies|allowed|eligible|rules|guidelines|reimburse)\b", lowered_query):
        return "policy"
    if re.search(r"\b(where|find|locate|which doc|documentation)\b", lowered_query):
        return "lookup"
    if re.search(r"\b(what is|what are|explain|meaning|define)\b", lowered_query):
        return "definition"
    return "informational"


def _detect_category_hint(lowered_query: str) -> str | None:
    """Detect the best-matching category hint if topic keywords/phrases appear."""
    best_category: str | None = None
    best_hits = 0

    for category, triggers in CATEGORY_HINT_RULES:
        hits = 0
        for trigger in triggers:
            pattern = rf"\b{re.escape(trigger)}\b"
            if re.search(pattern, lowered_query):
                # Multi-word phrase matches count stronger than single tokens
                hits += 2 if " " in trigger else 1
        if hits > best_hits:
            best_hits = hits
            best_category = category

    return best_category if best_hits > 0 else None


def analyze_query(raw_query: str) -> QueryAnalysis:
    """Transform a natural-language question into structured search signals."""
    cleaned = re.sub(r"\s+", " ", raw_query.strip())
    lowered = cleaned.lower()

    stripped = lowered
    for prefix_pattern in QUESTION_PREFIXES:
        updated = re.sub(prefix_pattern, "", stripped).strip(" ?.,!:;")
        if updated != stripped and updated:
            stripped = updated
            break

    # Extract concepts from the stripped core phrase; fall back to full query if empty
    concepts, interpreted_terms = process_query(stripped)
    if not concepts:
        concepts, interpreted_terms = process_query(cleaned)

    keywords_query = " ".join(c.raw_term for c in concepts) if concepts else stripped
    intent = _detect_intent(lowered)
    category_hint = _detect_category_hint(lowered)

    return QueryAnalysis(
        original_query=cleaned,
        stripped_query=stripped,
        keywords_query=keywords_query,
        concepts=concepts,
        interpreted_terms=interpreted_terms,
        detected_intent=intent,
        detected_category=category_hint,
    )
