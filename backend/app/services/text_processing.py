"""Text processing utilities: tokenization, stopword removal, light stemming, synonyms, and snippets."""

from dataclasses import dataclass
import html
import re

# Standard English stopwords plus conversational filler kept separate from domain terms
STOPWORDS: frozenset[str] = frozenset({
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can", "could", "did", "do", "does",
    "doing", "don", "down", "during", "each", "few", "find", "for", "from", "further",
    "had", "has", "have", "having", "he", "her", "here", "hers", "herself", "him",
    "himself", "his", "how", "i", "if", "in", "into", "is", "it", "its", "itself",
    "just", "keep", "me", "more", "most", "my", "myself", "no", "nor", "not", "now", "of",
    "off", "on", "once", "only", "or", "other", "our", "ours", "ourselves", "out",
    "over", "own", "same", "she", "should", "so", "some", "such", "than", "that",
    "the", "their", "theirs", "them", "themselves", "then", "there", "these",
    "they", "this", "those", "through", "to", "too", "under", "until", "up",
    "very", "was", "we", "were", "what", "when", "where", "which", "while", "who",
    "whom", "why", "will", "with", "would", "you", "your", "yours", "yourself",
    "yourselves",
})

# Small, curated domain synonym map (raw lowercase token -> expanded token phrases)
SYNONYM_MAP: dict[str, list[str]] = {
    "db": ["database"],
    "dbs": ["database"],
    "sql": ["database", "query"],
    "auth": ["authentication", "password", "security"],
    "authn": ["authentication", "password"],
    "mfa": ["authentication", "security"],
    "2fa": ["authentication", "security"],
    "ml": ["machine", "learning"],
    "ai": ["machine", "learning"],
    "hr": ["human", "resources", "employee", "policy"],
    "api": ["endpoint", "rest"],
    "pii": ["customer", "data", "privacy", "encryption"],
    "ab": ["experimentation", "testing"],
    "ci": ["deployment", "pipeline"],
    "cd": ["deployment", "pipeline"],
    "dr": ["disaster", "recovery", "backup"],
    "reimburse": ["reimbursement", "expense"],
    "pwd": ["password"],
    "safe": ["security", "protection", "safeguard"],
    "safety": ["security", "protection"],
}

# Protected words whose suffix looks stemmable but should map cleanly
SPECIAL_STEMS: dict[str, str] = {
    "databases": "database",
    "database": "database",
    "indexing": "index",
    "indexes": "index",
    "indices": "index",
    "indexed": "index",
    "designing": "design",
    "designs": "design",
    "designed": "design",
    "procedures": "procedure",
    "procedure": "procedure",
    "policies": "policy",
    "policy": "policy",
    "backups": "backup",
    "backup": "backup",
    "queries": "query",
    "querying": "query",
    "queried": "query",
    "recovery": "recover",
    "recovering": "recover",
    "recovered": "recover",
    "encryption": "encrypt",
    "encrypted": "encrypt",
    "encrypting": "encrypt",
    "authentication": "authenticat",
    "authenticate": "authenticat",
    "expenses": "expense",
    "reimbursement": "reimburs",
    "reimbursements": "reimburs",
    "reimbursable": "reimburs",
    "onboarding": "onboard",
    "deployments": "deploy",
    "deploying": "deploy",
    "deployed": "deploy",
    "testing": "test",
    "tests": "test",
    "tested": "test",
    "logging": "log",
    "logged": "log",
    "logs": "log",
    "monitoring": "monitor",
    "monitored": "monitor",
    "monitors": "monitor",
    "safeguarding": "safeguard",
    "safeguards": "safeguard",
    "protecting": "protect",
    "protection": "protect",
    "protected": "protect",
    "evaluating": "evaluat",
    "evaluation": "evaluat",
    "evaluated": "evaluat",
    "prioritizing": "prioritiz",
    "prioritization": "prioritiz",
    "versioning": "version",
    "budgeting": "budget",
    "budgets": "budget",
    "scheduling": "schedul",
    "schedule": "schedul",
    "schedules": "schedul",
}

TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?])\s+|\n+")


def light_stem(token: str) -> str:
    """Apply lightweight, deterministic English suffix stemming suitable for technical docs."""
    if token in SPECIAL_STEMS:
        return SPECIAL_STEMS[token]
    if len(token) <= 3:
        return token

    # Plural & verb inflections
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("sses") and len(token) > 5:
        return token[:-2]
    if token.endswith("ches") or token.endswith("shes") or token.endswith("xes"):
        if len(token) > 5:
            return token[:-2]
    if token.endswith("ing") and len(token) > 5:
        stem = token[:-3]
        # Collapse trailing doubled consonant (e.g., running -> run, logging -> log)
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in ("s", "l", "z"):
            stem = stem[:-1]
        return stem
    if token.endswith("ed") and len(token) > 4:
        stem = token[:-2]
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in ("s", "l", "z"):
            stem = stem[:-1]
        return stem
    if token.endswith("tion") and len(token) > 6:
        return token[:-4]
    if token.endswith("ment") and len(token) > 6:
        return token[:-4]
    if token.endswith("es") and len(token) > 4 and not token.endswith(("ses", "ces", "ges")):
        return token[:-1] if token.endswith("es") and token[-3] in "aeiou" else token[:-2]
    if token.endswith("s") and not token.endswith("ss") and len(token) > 3:
        return token[:-1]

    return token


def tokenize(text: str, remove_stopwords: bool = True, stem: bool = True) -> list[str]:
    """Lowercase, strip punctuation, tokenize, optionally remove stopwords and stem."""
    raw_tokens = TOKEN_PATTERN.findall(text.lower())
    result: list[str] = []
    for tok in raw_tokens:
        if remove_stopwords and tok in STOPWORDS:
            continue
        if len(tok) < 2 and not tok.isdigit():
            continue
        result.append(light_stem(tok) if stem else tok)
    return result


@dataclass(frozen=True)
class QueryConcept:
    """Represents one meaningful query token along with its stemmed synonym expansions."""

    raw_term: str
    primary_stem: str
    expanded_stems: tuple[str, ...]
    display_terms: tuple[str, ...]


def process_query(raw_query: str) -> tuple[list[QueryConcept], list[str]]:
    """Process a search query into query concepts with synonym expansion.

    Returns:
        concepts: list of QueryConcept (one per meaningful query token)
        normalized_terms: deduplicated readable terms used for search & reporting
    """
    raw_tokens = TOKEN_PATTERN.findall(raw_query.lower())
    concepts: list[QueryConcept] = []
    seen_primary: set[str] = set()
    normalized_terms: list[str] = []
    seen_display: set[str] = set()

    for tok in raw_tokens:
        if tok in STOPWORDS or (len(tok) < 2 and not tok.isdigit()):
            continue

        primary = light_stem(tok)
        if primary in seen_primary:
            continue
        seen_primary.add(primary)

        expansions_raw = SYNONYM_MAP.get(tok, [])
        expanded_stems = [primary]
        display_terms = [tok]
        for syn in expansions_raw:
            syn_stem = light_stem(syn)
            if syn_stem not in expanded_stems:
                expanded_stems.append(syn_stem)
            if syn not in display_terms:
                display_terms.append(syn)

        concepts.append(
            QueryConcept(
                raw_term=tok,
                primary_stem=primary,
                expanded_stems=tuple(expanded_stems),
                display_terms=tuple(display_terms),
            )
        )
        for d in display_terms:
            if d not in seen_display:
                seen_display.add(d)
                normalized_terms.append(d)

    return concepts, normalized_terms


def truncate_description(description: str, max_length: int = 160) -> str:
    """Truncate description cleanly at a word boundary around ~160 chars."""
    clean = re.sub(r"\s+", " ", description.strip())
    if len(clean) <= max_length:
        return clean
    truncated = clean[: max_length - 1].rsplit(" ", 1)[0]
    return f"{truncated}..."


def extract_best_snippet(
    content: str,
    description: str,
    matched_stems: set[str],
    max_length: int = 240,
) -> str:
    """Select the highest-matching sentence and wrap matched words in <mark> tags."""
    sentences = [s.strip() for s in SENTENCE_SPLIT_PATTERN.split(content) if s.strip()]
    if not sentences:
        sentences = [description.strip()]

    best_sentence = sentences[0]
    best_score = -1.0

    for sentence in sentences:
        tokens = tokenize(sentence, remove_stopwords=True, stem=True)
        if not tokens:
            continue
        unique_hits = len(set(tokens) & matched_stems)
        total_hits = sum(1 for t in tokens if t in matched_stems)
        # Prefer sentences with more distinct matched concepts, breaking ties by total hits
        length_bonus = 0.2 if 50 <= len(sentence) <= 220 else 0.0
        score = unique_hits * 3.0 + total_hits * 0.5 + length_bonus
        if score > best_score:
            best_score = score
            best_sentence = sentence

    # If content had no hits (e.g. match only in title/description), fall back to description
    if best_score <= 0 and description.strip():
        best_sentence = description.strip()

    # Trim long sentences around the first matched token if necessary
    if len(best_sentence) > max_length:
        best_sentence = _window_around_match(best_sentence, matched_stems, max_length)

    return highlight_matches(best_sentence, matched_stems)


def _window_around_match(text: str, matched_stems: set[str], max_length: int) -> str:
    """Center a text window around the first matched token."""
    first_pos = 0
    for match in re.finditer(r"[A-Za-z0-9]+", text):
        if light_stem(match.group(0).lower()) in matched_stems:
            first_pos = match.start()
            break
    start = max(0, first_pos - max_length // 3)
    if start > 0:
        space_idx = text.find(" ", start)
        if space_idx != -1 and space_idx < first_pos:
            start = space_idx + 1
    end = min(len(text), start + max_length)
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet.rsplit(" ", 1)[0] + "..."
    return snippet


def highlight_matches(text: str, matched_stems: set[str]) -> str:
    """Escape HTML safely and wrap matched tokens in <mark>...</mark> tags."""
    if not matched_stems:
        return html.escape(text)

    parts: list[str] = []
    last_idx = 0
    for match in re.finditer(r"[A-Za-z0-9]+", text):
        start, end = match.span()
        parts.append(html.escape(text[last_idx:start]))
        word = match.group(0)
        if light_stem(word.lower()) in matched_stems:
            parts.append(f"<mark>{html.escape(word)}</mark>")
        else:
            parts.append(html.escape(word))
        last_idx = end
    parts.append(html.escape(text[last_idx:]))
    return "".join(parts)
