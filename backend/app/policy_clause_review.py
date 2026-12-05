"""Explainable hybrid retrieval for policy wording; never decides coverage.

Uses category/phrase matching, curated Indian motor-policy terminology, a
corpus-local BM25-style ranker and reciprocal-rank fusion (RRF). It separately
surfaces likely exclusions, endorsements, schedules, definitions and conditions
so a single favourable-looking sentence is not presented out of context.
"""
from __future__ import annotations
import math
import re
from collections import Counter
from typing import Any
from .settlement_audit import ALLOWED_DEDUCTIONS, DEDUCTION_LABELS

MAX_POLICY_CHARS = 30_000
MAX_DEDUCTIONS = 20
MAX_CANDIDATES = 3
MAX_CONTEXT_LINKS = 3
MAX_EXCERPT_CHARS = 1_000
RRF_K = 60

CATEGORY_TERMS = {
    "depreciation": ("depreciation", "depreciate", "wear and tear", "replacement parts", "rubber parts", "plastic parts", "nylon parts", "glass parts", "fibreglass", "fiber glass", "tyres", "tires", "tubes", "batteries", "airbags"),
    "compulsory_deductible": ("compulsory deductible", "compulsory excess", "standard deductible", "standard excess", "deductible", "excess"),
    "voluntary_deductible": ("voluntary deductible", "voluntary excess", "voluntary contribution", "policy excess"),
    "consumables": ("consumables", "consumable items", "nuts and bolts", "lubricants", "coolant", "engine oil", "grease", "fasteners"),
    "betterment": ("betterment", "upgrade", "improvement", "betterment charges"),
    "salvage": ("salvage", "wreck", "scrap value", "remains", "residual value"),
    "gst_tax_adjustment": ("gst", "goods and services tax", "input tax credit", "tax invoice", "tax deduction", "taxes"),
    "idv_pro_rata": ("insured declared value", "idv", "sum insured", "pro rata", "pro-rata", "underinsurance", "average clause"),
    "labour_painting_rate_cap": ("labour charges", "labor charges", "labour", "labor", "painting", "paint material", "rate per hour", "hourly rate", "repair charges", "labour rate", "labour limit"),
    "other": (),
}
CATEGORY_SYNONYM_KEY = {
    "depreciation": "depreciation", "compulsory_deductible": "deductible",
    "voluntary_deductible": "deductible", "consumables": "consumables",
    "betterment": "betterment", "salvage": "salvage", "gst_tax_adjustment": "gst",
    "idv_pro_rata": "idv", "labour_painting_rate_cap": "labour", "other": "",
}
SYNONYMS = {
    "depreciation": ("depreciation", "wear and tear", "age deduction", "part depreciation"),
    "deductible": ("deductible", "excess", "policy excess", "insured contribution", "compulsory excess"),
    "consumables": ("consumables", "consumable items", "small parts", "nuts and bolts", "lubricants", "fluids"),
    "betterment": ("betterment", "betterment contribution", "upgrade", "improvement", "new for old"),
    "salvage": ("salvage", "residual value", "scrap value", "wreck value", "retained salvage"),
    "gst": ("gst", "goods and services tax", "input tax credit", "tax credit", "tax adjustment"),
    "idv": ("idv", "insured declared value", "sum insured", "underinsurance", "average clause"),
    "labour": ("labour", "labor", "repair rate", "hourly rate", "painting charges", "labour charges"),
    "zero dep": ("zero depreciation", "nil depreciation", "bumper to bumper", "depreciation waiver"),
}
STOP_WORDS = {"about", "after", "against", "also", "amount", "any", "claim", "claims", "from", "have", "into", "item", "items", "more", "policy", "please", "relevant", "shown", "that", "the", "their", "this", "under", "with", "your", "when", "where", "which"}
TOKEN_RE = re.compile(r"[a-z][a-z0-9/-]{2,}", re.IGNORECASE)
SECTION_HEADING_RE = re.compile(r"^(?:section|clause|part|chapter|schedule|condition|exclusion|definition|endorsement|add[- ]?on)\b", re.IGNORECASE)
CATEGORY_HEADING_RE = re.compile(r"^(?:deductible|depreciation|endorsement|add[- ]?on)\b", re.IGNORECASE)
CROSS_REFERENCE_RE = re.compile(r"\b(subject to|except as provided|notwithstanding|unless otherwise|provided that|as per|in accordance with|read with|refer to|under endorsement)\b", re.IGNORECASE)
CLAUSE_REF_RE = re.compile(r"\b(?:clause|section|condition|endorsement)\s+(?:no\.?\s*)?[A-Z0-9.-]+", re.IGNORECASE)

class PolicyClauseReviewError(ValueError):
    """Raised when a policy-evidence lookup request is invalid."""

def _is_heading(line: str) -> bool:
    if len(line) > 150:
        return False
    all_caps = len(line) >= 4 and line.upper() == line and any(ch.isalpha() for ch in line)
    labelled = bool(SECTION_HEADING_RE.match(line)) and len(line.split()) <= 12
    category = bool(CATEGORY_HEADING_RE.match(line)) and len(line.split()) <= 3
    return all_caps or labelled or category or (line.endswith(":") and len(line) <= 100)

def _split_long_text(text: str, limit: int = MAX_EXCERPT_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, start = [], 0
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

def _classify_context(text: str, heading: str) -> list[str]:
    value = (heading + " " + text).lower()
    tags = []
    if re.search(r"\b(exclusions?|excluded|not covered|shall not cover|will not pay|not payable)\b", value): tags.append("exclusion_or_limitation")
    if re.search(r"\b(endorsements?|add[- ]?ons?|rider|waiver)\b", value): tags.append("endorsement_or_add_on")
    if re.search(r"\b(schedules?|policy schedule|customer information sheet|certificate of insurance)\b", value): tags.append("schedule_or_information_sheet")
    if re.search(r"\b(definition|means|shall mean|defined as)\b", value): tags.append("definition")
    if re.search(r"\b(conditions?|warranties|obligations?|shall ensure|must notify)\b", value): tags.append("condition_or_warranty")
    if CROSS_REFERENCE_RE.search(value) or CLAUSE_REF_RE.search(value): tags.append("cross_reference")
    return tags

def _source_excerpts(source_pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    excerpts = []
    for source_page in source_pages:
        page = source_page.get("page")
        page_number = page if isinstance(page, int) and not isinstance(page, bool) else None
        text = str(source_page.get("text") or "").replace("\r\n", "\n").replace("\r", "\n")
        heading, body = "", []
        def flush():
            nonlocal body
            body_text = " ".join(x.strip() for x in body if x.strip()).strip()
            body = []
            for part in _split_long_text(body_text):
                excerpts.append({"page": page_number, "heading": heading[:180], "excerpt": part[:MAX_EXCERPT_CHARS],
                    "relationship_tags": _classify_context(part, heading),
                    "clause_references": sorted(set(CLAUSE_REF_RE.findall(part)))[:8]})
        for raw in text.split("\n"):
            line = re.sub(r"\s+", " ", raw).strip()
            if not line: flush()
            elif _is_heading(line):
                flush()
                heading = line
            else: body.append(line)
        flush()
    return excerpts

def _tokens(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text) if len(t) >= 3 and t.lower() not in STOP_WORDS]

def _expand_query(text: str, category: str) -> tuple[list[str], list[str]]:
    base = _tokens(text)
    expanded = list(base)
    lowered = text.lower()
    for key, values in SYNONYMS.items():
        if key in lowered or any(value in lowered for value in values):
            expanded.extend(_tokens(" ".join(values)))
    for term in CATEGORY_TERMS.get(category, ()):
        expanded.extend(_tokens(term))
    return list(dict.fromkeys(base)), list(dict.fromkeys(expanded))

def _bm25_rank(excerpts: list[dict[str, Any]], query_tokens: list[str]) -> list[int]:
    """Corpus-local BM25-style ranking; score magnitudes are not exposed."""
    if not excerpts or not query_tokens: return []
    docs = [_tokens(x["heading"] + " " + x["excerpt"]) for x in excerpts]
    lengths = [len(x) for x in docs]
    avg_len = sum(lengths) / max(len(lengths), 1)
    df = Counter(term for term in set(query_tokens) for doc in docs if term in doc)
    scores = []
    for index, doc in enumerate(docs):
        frequencies = Counter(doc)
        score = 0.0
        for term in set(query_tokens):
            tf = frequencies[term]
            if not tf: continue
            idf = math.log(1 + (len(docs) - df[term] + 0.5) / (df[term] + 0.5))
            denom = tf + 1.2 * (1 - 0.75 + 0.75 * lengths[index] / max(avg_len, 1))
            score += idf * (tf * 2.2) / denom
        scores.append((score, index))
    return [i for score, i in sorted(scores, reverse=True) if score > 0]

def _rrf_fuse(rankings: list[list[int]]) -> dict[int, float]:
    fused = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            fused[doc_id] = fused.get(doc_id, 0.0) + 1 / (RRF_K + rank)
    return fused

def _candidate_matches(excerpt: dict[str, Any], category_terms: tuple[str, ...], query_tokens: list[str], expanded_tokens: list[str]) -> dict[str, Any] | None:
    text = (excerpt["heading"] + " " + excerpt["excerpt"]).lower()
    phrase_hits = [term for term in category_terms if term in text]
    token_hits = sorted(set(query_tokens).intersection(_tokens(text)))
    expanded_hits = sorted(set(expanded_tokens).intersection(_tokens(text)))
    if category_terms and not phrase_hits: return None
    if not category_terms and not expanded_hits: return None
    return {"page": excerpt["page"], "heading": excerpt["heading"], "excerpt": excerpt["excerpt"],
        "matched_terms": list(dict.fromkeys(phrase_hits + token_hits + expanded_hits))[:16],
        "term_match_count": len(set(phrase_hits + token_hits + expanded_hits)),
        "relationship_tags": excerpt["relationship_tags"], "clause_references": excerpt["clause_references"],
        "_phrase_rank": len(phrase_hits) * 3 + len(token_hits)}

def build_policy_clause_review(source_pages: list[dict[str, Any]], raw_deductions: Any, source_name: str = "Policy wording") -> dict[str, Any]:
    if not isinstance(source_pages, list) or not source_pages:
        raise PolicyClauseReviewError("Policy wording must contain selectable text.")
    total_chars = sum(len(str(page.get("text") or "")) for page in source_pages)
    if total_chars == 0: raise PolicyClauseReviewError("No selectable policy text was found.")
    if total_chars > MAX_POLICY_CHARS: raise PolicyClauseReviewError("Policy text is limited to 30,000 extracted characters.")
    if not isinstance(raw_deductions, list) or not 1 <= len(raw_deductions) <= MAX_DEDUCTIONS:
        raise PolicyClauseReviewError("Provide between 1 and 20 deduction lines to look up.")
    excerpts = _source_excerpts(source_pages)
    if not excerpts: raise PolicyClauseReviewError("No readable policy passages were found in the supplied source.")

    results = []
    for index, raw in enumerate(raw_deductions, start=1):
        if not isinstance(raw, dict): raise PolicyClauseReviewError(f"Deduction {index} must be an object.")
        kind = str(raw.get("type") or "").strip()
        if kind not in ALLOWED_DEDUCTIONS: raise PolicyClauseReviewError(f"Deduction {index} has an unsupported category.")
        reason, policy_clause = str(raw.get("reason") or "").strip(), str(raw.get("policy_clause") or "").strip()
        if len(reason) > 300 or len(policy_clause) > 180: raise PolicyClauseReviewError(f"Deduction {index} explanation or clause reference is too long.")
        query_tokens, expanded_tokens = _expand_query(" ".join((reason, policy_clause)), kind)
        phrase_rank = sorted([i for i, ex in enumerate(excerpts) if any(term in (ex["heading"] + " " + ex["excerpt"]).lower() for term in CATEGORY_TERMS[kind])],
            key=lambda i: (sum(term in (excerpts[i]["heading"] + " " + excerpts[i]["excerpt"]).lower() for term in CATEGORY_TERMS[kind]), len(excerpts[i]["excerpt"])), reverse=True)
        fused = _rrf_fuse([phrase_rank, _bm25_rank(excerpts, expanded_tokens)])
        candidates = []
        for doc_id, score in fused.items():
            synonym_key = CATEGORY_SYNONYM_KEY[kind]
            candidate_terms = tuple(dict.fromkeys(CATEGORY_TERMS[kind] + SYNONYMS.get(synonym_key, ())))
            match = _candidate_matches(excerpts[doc_id], candidate_terms, query_tokens, expanded_tokens)
            if match is not None:
                match["_rrf"], match["_phrase_rank"] = score, match["_phrase_rank"]
                candidates.append(match)
        candidates.sort(key=lambda x: (x["_rrf"], x["_phrase_rank"], x["term_match_count"]), reverse=True)
        selected, seen = [], set()
        for item in candidates:
            identity = (item["page"], item["excerpt"])
            if identity in seen: continue
            seen.add(identity)
            item.pop("_rrf", None); item.pop("_phrase_rank", None)
            selected.append(item)
            if len(selected) == MAX_CANDIDATES: break

        primary_ids = {(x["page"], x["excerpt"]) for x in selected}
        context = []
        for ex in excerpts:
            if ex["relationship_tags"] and (ex["page"], ex["excerpt"]) not in primary_ids:
                context.append({k: ex[k] for k in ("page", "heading", "excerpt", "relationship_tags", "clause_references")})
        priority = {"exclusion_or_limitation": 0, "condition_or_warranty": 1, "endorsement_or_add_on": 2, "definition": 3, "cross_reference": 4, "schedule_or_information_sheet": 5}
        context.sort(key=lambda x: (min(priority.get(t, 9) for t in x["relationship_tags"]), x["page"] or 999))
        results.append({"index": index, "type": kind, "label": DEDUCTION_LABELS[kind], "reason": reason,
            "declared_policy_clause": policy_clause, "status": "candidate_passages_found" if selected else "no_candidate_found",
            "candidates": selected, "related_context": context[:MAX_CONTEXT_LINKS]})

    return {"source_name": (str(source_name or "Policy wording").strip()[:180] or "Policy wording"),
        "source_is_not_saved": True, "processing": "hybrid_lexical_rrf",
        "retrieval_methods": ["category_and_phrase_matching", "curated_synonym_expansion", "BM25_style_lexical_ranking", "reciprocal_rank_fusion"],
        "requires_human_review": True,
        "notice": "Results are candidate passages ranked using visible terminology and lexical relevance, not semantic understanding or a coverage interpretation. Review linked exclusions, definitions, schedule, endorsements, conditions and claim facts. A missing candidate does not prove a provision is absent.",
        "deductions": results}
