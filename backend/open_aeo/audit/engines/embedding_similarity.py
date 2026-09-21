"""Backs answer_conciseness (Answerability) and content_originality (Content Quality
& Depth) — both need a genuine embedding model, not just string matching, which is
exactly what was missing to implement them for real. Uses Gemini's gemini-embedding-001
(text-embedding-004 has been retired) via the same google-genai client already proven
elsewhere in this codebase, gated on
the same GOOGLE_API_KEY every other Gemini-backed engine already requires — no new
credential to configure.

answer_conciseness: a sentence is "extractable" if its meaning barely shifts once its
surrounding context is added — measured as the cosine similarity between the
sentence's own embedding and the embedding of that sentence plus its neighbors. A
sentence that depends on context to be understood (e.g. opens with "This also
means...") drifts a lot once context is added; a self-contained claim barely moves.
That's a direct, literal use of embedding similarity for what the check actually
asks, not a proxy metric.

content_originality: chunks every successfully-fetched page (homepage + crawler.py's
opportunistic extra pages) into paragraphs, embeds all of them, and flags a paragraph
as a near-duplicate if it's highly similar to a paragraph from a *different* page on
the same site. This is explicitly scoped to same-site duplication — checking against
content "scraped elsewhere" on the wider web would need a search/crawl capability
this project doesn't have; see the module-level honesty convention in stub.py.
"""

import math
import re

from bs4 import BeautifulSoup

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData
from open_aeo.config import GOOGLE_API_KEY

MODEL = "gemini-embedding-001"
CHECK_IDS = ["answer_conciseness", "content_originality"]

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
WORD_RE = re.compile(r"[A-Za-z']+")

MAX_SENTENCES = 40
MIN_SENTENCE_CHARS = 15
SELF_CONTAINED_SIMILARITY_THRESHOLD = 0.92
WORDS_PER_EXPECTED_ANSWER = 150

MAX_PARAGRAPHS = 60
MIN_PARAGRAPH_CHARS = 60
DUPLICATE_SIMILARITY_THRESHOLD = 0.95


def _visible_text(html: str | None) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _embed_batch(texts: list[str]) -> list[list[float]] | None:
    if not texts:
        return []
    from open_aeo.gemini_client import get_gemini_client

    try:
        client = get_gemini_client(GOOGLE_API_KEY)
        response = client.models.embed_content(model=MODEL, contents=texts)
        if not response.embeddings:
            return None
        return [e.values for e in response.embeddings]
    except Exception:  # noqa: BLE001 - a single embedding-call failure shouldn't crash the audit
        return None


def _score_answer_conciseness(site: SiteData) -> CheckResult:
    text = _visible_text(site.homepage.text)
    if not text.strip():
        return CheckResult.skip("answer_conciseness", "no visible text found on homepage")

    sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(text) if len(s.strip()) >= MIN_SENTENCE_CHARS]
    sentences = sentences[:MAX_SENTENCES]
    if len(sentences) < 2:
        return CheckResult.skip("answer_conciseness", "not enough sentence-length content to assess")

    contextual = [
        " ".join(sentences[max(0, i - 1) : i + 2]) for i in range(len(sentences))
    ]

    isolated_vecs = _embed_batch(sentences)
    contextual_vecs = _embed_batch(contextual)
    if not isolated_vecs or not contextual_vecs:
        return CheckResult.skip("answer_conciseness", "embedding call failed")

    similarities = [_cosine_similarity(iv, cv) for iv, cv in zip(isolated_vecs, contextual_vecs)]
    extractable_count = sum(1 for s in similarities if s >= SELF_CONTAINED_SIMILARITY_THRESHOLD)

    total_words = len(WORD_RE.findall(text))
    expected_answers = max(1, total_words / WORDS_PER_EXPECTED_ANSWER)
    ratio = min(1.0, extractable_count / expected_answers)

    return CheckResult(
        check_id="answer_conciseness",
        raw_value=ratio,
        evidence={
            "sentences_examined": len(sentences),
            "extractable_count": extractable_count,
            "total_words": total_words,
            "expected_answers": round(expected_answers, 2),
        },
        confidence=0.7,
    )


def _paragraphs_by_page(site: SiteData) -> dict[str, list[str]]:
    pages = {"homepage": site.homepage.text, **{path: fr.text for path, fr in site.extra_pages.items()}}
    by_page: dict[str, list[str]] = {}
    for page_id, html in pages.items():
        if not html:
            continue
        text = _visible_text(html)
        paragraphs = [p.strip() for p in text.split("  ") if len(p.strip()) >= MIN_PARAGRAPH_CHARS]
        # get_text(separator=" ") collapses block boundaries to single spaces, not
        # blank lines, so paragraphs are approximated by splitting on sentence
        # boundaries into fixed-size windows instead of relying on whitespace runs.
        if not paragraphs:
            sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
            paragraphs = [
                " ".join(sentences[i : i + 3]) for i in range(0, len(sentences), 3)
            ]
            paragraphs = [p for p in paragraphs if len(p) >= MIN_PARAGRAPH_CHARS]
        if paragraphs:
            by_page[page_id] = paragraphs
    return by_page


def _score_content_originality(site: SiteData) -> CheckResult:
    by_page = _paragraphs_by_page(site)
    if len(by_page) < 2:
        return CheckResult.skip(
            "content_originality", "fewer than 2 pages with usable content fetched — nothing to compare"
        )

    flat: list[tuple[str, str]] = []  # (page_id, paragraph)
    for page_id, paragraphs in by_page.items():
        for p in paragraphs:
            flat.append((page_id, p))
            if len(flat) >= MAX_PARAGRAPHS:
                break
        if len(flat) >= MAX_PARAGRAPHS:
            break

    vectors = _embed_batch([p for _, p in flat])
    if not vectors:
        return CheckResult.skip("content_originality", "embedding call failed")

    duplicate_flags = [False] * len(flat)
    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            if flat[i][0] == flat[j][0]:
                continue  # only cross-page similarity counts as site-wide duplication
            if _cosine_similarity(vectors[i], vectors[j]) >= DUPLICATE_SIMILARITY_THRESHOLD:
                duplicate_flags[i] = True
                duplicate_flags[j] = True

    duplication_rate = sum(duplicate_flags) / len(flat)
    originality_ratio = 1.0 - duplication_rate

    return CheckResult(
        check_id="content_originality",
        raw_value=originality_ratio,
        evidence={
            "pages_compared": list(by_page.keys()),
            "paragraphs_examined": len(flat),
            "near_duplicate_paragraphs": sum(duplicate_flags),
        },
        confidence=0.65,
    )


def run_checks(site: SiteData) -> dict[str, CheckResult]:
    if not GOOGLE_API_KEY:
        return {cid: CheckResult.skip(cid, "no GOOGLE_API_KEY configured") for cid in CHECK_IDS}

    return {
        "answer_conciseness": _score_answer_conciseness(site),
        "content_originality": _score_content_originality(site),
    }
