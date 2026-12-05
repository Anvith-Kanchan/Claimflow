"""Local, evidence-only retrieval of potentially relevant policy passages.

This module deliberately does not interpret coverage or decide whether a deduction
is valid. It surfaces source passages containing relevant terms for human review.
"""

from __future__ import annotations

import re
from typing import Any

from .settlement_audit import ALLOWED_DEDUCTIONS, DEDUCTION_LABELS

MAX_POLICY_CHARS = 30_000
MAX_DEDUCTIONS = 20
MAX_CANDIDATES = 3
MAX_EXCERPT_CHARS = 1_000

CATEGORY_TERMS = {
    "depreciation": (
        "depreciation", "depreciate", "wear and tear", "replacement parts",
        "rubber parts", "plastic parts", "nylon parts", "glass parts",
        "fibreglass", "fiber glass", "tyres", "tubes", "batteries", "airbags",
    ),
    "compulsory_deductible": (
        "compulsory deductible", "compulsory excess", "standard deductible",
        "standard excess", "deductible", "excess",
    ),
    "voluntary_deductible": (
        "voluntary deductible", "voluntary excess", "voluntary contribution",
    ),
    "consumables": (
        "consumables", "consumable items", "nuts and bolts", "lubricants",
        "coolant", "engine oil", "grease", "fasteners",
    ),
    "betterment": ("betterment", "upgrade", "improvement", "betterment charges"),
    "salvage": ("salvage", "wreck", "scrap value", "remains", "residual value"),
    "gst_tax_adjustment": (
        "gst", "goods and services tax", "input tax credit", "tax invoice",
        "tax deduction", "taxes",
    ),
    "idv_pro_rata": (
        "insured declared value", "idv", "sum insured", "pro rata", "pro-rata",
        "underinsurance", "average clause",
    ),
    "labour_painting_rate_cap": (
        "labour charges", "labor charges", "labour", "labor", "painting",
        "paint material", "rate per hour", "hourly rate", "repair charges",
        "labour rate", "labour limit",
    ),
    "other": (),
}

STOP_WORDS = {
    "about", "after", "against", "also", "amount", "any", "claim", "claims",
    "from", "have", "into", "item", "items", "more", "policy", "please",
    "relevant", "shown", "that", "the", "their", "this", "under", "with",
    "your", "when", "where", "which",
}
TOKEN_RE = re.compile(r"[a-z][a-z0-9/-]{2,}", re.IGNORECASE)
SECTION_HEADING_RE = re.compile(
    r"^(?:section|clause|part|chapter|schedule|condition|exclusion)\b",
    re.IGNORECASE,
)
CATEGORY_HEADING_RE = re.compile(
    r"^(?:deductible|depreciation|endorsement|add[- ]?on)\b",
    re.IGNORECASE,
)


class PolicyClauseReviewError(ValueError):
    """Raised when a policy-evidence lookup request is invalid."""


def _is_heading(line: str) -> bool:
    if len(line) > 150:
        return False
    all_caps = len(line) >= 4 and line.upper() == line and any(ch.isalpha() for ch in line)
    labelled_heading = bool(SECTION_HEADING_RE.match(line)) and len(line.split()) <= 12
    category_heading = bool(CATEGORY_HEADING_RE.match(line)) and len(line.split()) <= 3
    short_colon_heading = line.endswith(":") and len(line) <= 100
    return all_caps or labelled_heading or category_heading or short_colon_heading


def _split_long_text(text: str, limit: int = MAX_EXCERPT_CHARS) -> list[str]:
    """Split very long paragraphs into overlapping excerpts without dropping text."""
    if len(text) <= limit:
        return [text]
    parts = []
    start = 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end < len(text):
            boundary = max(text.rfind(". ", start, end), text.rfind("; ", start, end))
            if boundary > start + limit // 2:
                end = boundary + 1
        parts.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - 120, start + 1)
    return [part for part in parts if part]


def _source_excerpts(source_pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    excerpts: list[dict[str, Any]] = []
    for source_page in source_pages:
        page = source_page.get("page")
        page_number = page if isinstance(page, int) and not isinstance(page, bool) else None
        text = str(source_page.get("text") or "").replace("\r\n", "\n").replace("\r", "\n")
        heading = ""
        body: list[str] = []

        def flush() -> None:
            nonlocal body
            body_text = " ".join(part.strip() for part in body if part.strip()).strip()
            body = []
            if not body_text:
                return
            for part in _split_long_text(body_text):
                excerpts.append({
                    "page": page_number,
                    "heading": heading[:180],
                    "excerpt": part[:MAX_EXCERPT_CHARS],
                })

        for raw_line in text.split("\n"):
            line = re.sub(r"\s+", " ", raw_line).strip()
            if not line:
                flush()
                continue
            if _is_heading(line):
                flush()
                heading = line
            else:
                body.append(line)
        flush()

    return excerpts


def _tokens(text: str) -> set[str]:
    return {
        token.lower()
        for token in TOKEN_RE.findall(text)
        if len(token) >= 4 and token.lower() not in STOP_WORDS
    }


def _candidate_matches(
    excerpt: dict[str, Any],
    category_terms: tuple[str, ...],
    reason_terms: set[str],
    clause_terms: set[str],
) -> dict[str, Any] | None:
    text = (excerpt["heading"] + " " + excerpt["excerpt"]).lower()
    text_tokens = _tokens(text)
    category_hits = [term for term in category_terms if term in text]
    reason_hits = sorted(reason_terms.intersection(text_tokens))
    clause_hits = sorted(clause_terms.intersection(text_tokens))

    # A category-specific term is required. For "other", the user's own
    # explanation supplies the query. This prevents generic policy text ranking.
    if category_terms and not category_hits:
        return None
    if not category_terms and not (reason_hits or clause_hits):
        return None

    matched_terms = list(dict.fromkeys(category_hits + reason_hits + clause_hits))
    return {
        "page": excerpt["page"],
        "heading": excerpt["heading"],
        "excerpt": excerpt["excerpt"],
        "matched_terms": matched_terms[:12],
        "term_match_count": len(matched_terms),
        "_rank": (len(category_hits) * 3) + len(reason_hits) + len(clause_hits),
    }


def build_policy_clause_review(
    source_pages: list[dict[str, Any]],
    raw_deductions: Any,
    source_name: str = "Policy wording",
) -> dict[str, Any]:
    """Return source excerpts ranked by simple, explainable term matching."""
    if not isinstance(source_pages, list) or not source_pages:
        raise PolicyClauseReviewError("Policy wording must contain selectable text.")
    total_chars = sum(len(str(page.get("text") or "")) for page in source_pages)
    if total_chars == 0:
        raise PolicyClauseReviewError("No selectable policy text was found.")
    if total_chars > MAX_POLICY_CHARS:
        raise PolicyClauseReviewError("Policy text is limited to 30,000 extracted characters.")

    if not isinstance(raw_deductions, list) or not 1 <= len(raw_deductions) <= MAX_DEDUCTIONS:
        raise PolicyClauseReviewError("Provide between 1 and 20 deduction lines to look up.")

    excerpts = _source_excerpts(source_pages)
    if not excerpts:
        raise PolicyClauseReviewError("No readable policy passages were found in the supplied source.")

    results = []
    for index, raw in enumerate(raw_deductions, start=1):
        if not isinstance(raw, dict):
            raise PolicyClauseReviewError(f"Deduction {index} must be an object.")
        kind = str(raw.get("type") or "").strip()
        if kind not in ALLOWED_DEDUCTIONS:
            raise PolicyClauseReviewError(f"Deduction {index} has an unsupported category.")
        reason = str(raw.get("reason") or "").strip()
        policy_clause = str(raw.get("policy_clause") or "").strip()
        if len(reason) > 300 or len(policy_clause) > 180:
            raise PolicyClauseReviewError(f"Deduction {index} explanation or clause reference is too long.")

        reason_terms = _tokens(reason)
        clause_terms = _tokens(policy_clause)
        candidates = []
        for excerpt in excerpts:
            match = _candidate_matches(
                excerpt,
                CATEGORY_TERMS[kind],
                reason_terms,
                clause_terms,
            )
            if match is not None:
                candidates.append(match)

        candidates.sort(key=lambda item: (item["_rank"], len(item["excerpt"])), reverse=True)
        selected = []
        seen = set()
        for candidate in candidates:
            identity = (candidate["page"], candidate["excerpt"])
            if identity in seen:
                continue
            seen.add(identity)
            candidate.pop("_rank", None)
            selected.append(candidate)
            if len(selected) == MAX_CANDIDATES:
                break

        results.append({
            "index": index,
            "type": kind,
            "label": DEDUCTION_LABELS[kind],
            "reason": reason,
            "declared_policy_clause": policy_clause,
            "status": "candidate_passages_found" if selected else "no_candidate_found",
            "candidates": selected,
        })

    return {
        "source_name": (str(source_name or "Policy wording").strip()[:180] or "Policy wording"),
        "source_is_not_saved": True,
        "processing": "local_keyword_retrieval",
        "requires_human_review": True,
        "notice": (
            "These are candidate passages retrieved by visible term matches, not a coverage "
            "interpretation. Review the complete clause, definitions, schedule, endorsements, "
            "exclusions and claim facts. No candidate found does not prove that a provision is absent."
        ),
        "deductions": results,
    }
