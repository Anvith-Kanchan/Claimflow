"""Explainable, privacy-preserving retrieval of motor-policy evidence.

The default path is lexical and works without a model or external service. Optional
FastEmbed dense retrieval and cross-encoder reranking run locally in-process; policy
text is never sent to a hosted embedding provider by this module.
"""
from __future__ import annotations

import math
import os
import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any

from .settlement_audit import ALLOWED_DEDUCTIONS, DEDUCTION_LABELS

MAX_POLICY_CHARS = 30_000
MAX_DEDUCTIONS = 20
MAX_CANDIDATES = 3
MAX_CONTEXT_LINKS = 5
MAX_EXCERPT_CHARS = 1_000
MAX_RERANK_POOL = 20
RRF_K = 60

CATEGORY_TERMS = {
    "depreciation": ("depreciation", "wear and tear", "age deduction", "part depreciation", "replacement parts", "rubber parts", "plastic parts", "nylon parts", "glass parts", "fibreglass", "fiber glass", "tyres", "tires", "tubes", "batteries", "airbags"),
    "compulsory_deductible": ("compulsory deductible", "compulsory excess", "standard deductible", "standard excess", "deductible", "excess"),
    "voluntary_deductible": ("voluntary deductible", "voluntary excess", "voluntary contribution", "policy excess"),
    "consumables": ("consumables", "consumable items", "nuts and bolts", "lubricants", "coolant", "engine oil", "grease", "fasteners"),
    "betterment": ("betterment", "betterment contribution", "upgrade", "improvement", "new for old"),
    "salvage": ("salvage", "salvage value", "scrap value", "residual value", "retained salvage"),
    "gst_tax_adjustment": ("gst", "goods and services tax", "input tax credit", "tax invoice", "tax deduction", "tax adjustment"),
    "idv_pro_rata": ("insured declared value", "idv", "sum insured", "pro rata", "pro-rata", "underinsurance", "average clause"),
    "labour_painting_rate_cap": ("labour charges", "labor charges", "labour", "labor", "painting", "paint material", "rate per hour", "hourly rate", "repair charges", "labour rate", "labour limit"),
    "other": (),
}
SYNONYMS = {
    "depreciation": ("depreciation", "wear and tear", "age deduction", "part depreciation", "parts depreciation"),
    "compulsory_deductible": ("compulsory deductible", "compulsory excess", "standard excess", "insured contribution"),
    "voluntary_deductible": ("voluntary deductible", "voluntary excess", "policy excess"),
    "consumables": ("consumables", "consumable items", "small parts", "nuts and bolts", "lubricants", "fluids"),
    "betterment": ("betterment", "betterment contribution", "upgrade", "improvement", "new for old"),
    "salvage": ("salvage", "salvage value", "residual value", "scrap value", "retained salvage"),
    "gst_tax_adjustment": ("gst", "goods and services tax", "input tax credit", "tax credit", "tax adjustment"),
    "idv_pro_rata": ("idv", "insured declared value", "sum insured", "underinsurance", "average clause"),
    "labour_painting_rate_cap": ("labour", "labor", "repair rate", "hourly rate", "painting charges", "labour charges"),
    "other": (),
}
STOP_WORDS = {
    "about", "after", "against", "also", "amount", "any", "because", "claim", "claims",
    "from", "have", "into", "item", "items", "more", "policy", "please", "relevant",
    "shown", "that", "the", "their", "this", "under", "with", "your", "when", "where",
    "which", "shall", "will", "must", "may", "insured", "insurer", "applicable",
}
TOKEN_RE = re.compile(r"[a-z][a-z0-9/-]{2,}", re.IGNORECASE)
SECTION_HEADING_RE = re.compile(r"^(?:section|clause|part|chapter|schedule|condition|exclusion|definition|endorsement|add[- ]?on)\b", re.IGNORECASE)
CROSS_REFERENCE_RE = re.compile(r"\b(subject to|except as provided|notwithstanding|unless otherwise|provided that|as per|in accordance with|read with|refer to|under endorsement|pursuant to)\b", re.IGNORECASE)
REFERENCE_RE = re.compile(
    r"\b(?P<kind>clause|section|condition|endorsement|schedule)\s*(?:no\.?|number)?\s*(?P<ref>(?:[A-Z]{1,4}[-/][A-Z0-9]+|[IVXLCDM]+|[A-Z]?[0-9]+(?:[.][0-9A-Z]+)*(?:[-/][A-Z0-9]+)?))\b",
    re.IGNORECASE,
)

class PolicyClauseReviewError(ValueError):
    """Raised when a policy-evidence lookup request is invalid."""


def _contains_phrase(text: str, phrase: str) -> bool:
    phrase = re.sub(r"\s+", " ", phrase.strip().lower())
    if not phrase:
        return False
    pattern = r"(?<![a-z0-9])" + r"\s+".join(re.escape(part) for part in phrase.split()) + r"(?![a-z0-9])"
    return bool(re.search(pattern, text.lower()))


def _is_heading(line: str) -> bool:
    if len(line) > 150:
        return False
    all_caps = len(line) >= 4 and line.upper() == line and any(ch.isalpha() for ch in line)
    labelled = bool(SECTION_HEADING_RE.match(line)) and len(line.split()) <= 12
    return all_caps or labelled or (line.endswith(":") and len(line) <= 100)


def _canonical_ref(kind: str, ref: str) -> str:
    normalized_ref = re.sub(r"\s+", "", ref).upper().rstrip(".")
    return f"{kind.lower()}:{normalized_ref}"


def _heading_reference_id(heading: str) -> str | None:
    match = REFERENCE_RE.search(heading)
    if match:
        return _canonical_ref(match.group("kind"), match.group("ref"))
    return None


def _reference_records(text: str) -> list[dict[str, str]]:
    found = []
    for match in REFERENCE_RE.finditer(text):
        found.append({
            "reference_id": _canonical_ref(match.group("kind"), match.group("ref")),
            "reference_text": f"{match.group('kind').title()} {match.group('ref')}",
            "reference_type": match.group("kind").lower(),
        })
    return found


def _split_long_text(text: str, limit: int = MAX_EXCERPT_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, start = [], 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end < len(text):
            boundary = max(text.rfind(". ", start, end), text.rfind("; ", start, end), text.rfind("\n", start, end))
            if boundary > start + limit // 2:
                end = boundary + 1
        parts.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - 100, start + 1)
    return [part for part in parts if part]


def _classify_context(text: str, heading: str) -> list[str]:
    value = (heading + " " + text).lower()
    tags = []
    if re.search(r"\b(exclusions?|excluded|not covered|shall not cover|will not pay|not payable|limitation|except)\b", value):
        tags.append("exclusion_or_limitation")
    if re.search(r"\b(endorsements?|add[- ]?ons?|rider|waiver)\b", value):
        tags.append("endorsement_or_add_on")
    if re.search(r"\b(schedules?|policy schedule|customer information sheet|certificate of insurance)\b", value):
        tags.append("schedule_or_information_sheet")
    if re.search(r"\b(definition|means|shall mean|defined as)\b", value):
        tags.append("definition")
    if re.search(r"\b(conditions?|warranties|obligations?|shall ensure|must notify)\b", value):
        tags.append("condition_or_warranty")
    if CROSS_REFERENCE_RE.search(value) or REFERENCE_RE.search(value):
        tags.append("cross_reference")
    return tags


def _source_excerpts(source_pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    excerpts: list[dict[str, Any]] = []
    for page_index, source_page in enumerate(source_pages):
        page = source_page.get("page")
        page_number = page if isinstance(page, int) and not isinstance(page, bool) else None
        text = str(source_page.get("text") or "").replace("\r\n", "\n").replace("\r", "\n")
        heading, body = "", []
        section_id = None

        def flush() -> None:
            nonlocal body
            body_text = " ".join(part.strip() for part in body if part.strip()).strip()
            body = []
            # Consecutive headings and blank lines do not form evidence passages.
            # Empty records can otherwise be misclassified from heading text alone.
            if not body_text:
                return
            for part_index, part in enumerate(_split_long_text(body_text)):
                excerpt = part[:MAX_EXCERPT_CHARS]
                excerpts.append({
                    "passage_id": f"p{page_number or page_index + 1}-n{len(excerpts) + 1}",
                    "page": page_number,
                    "heading": heading[:180],
                    "excerpt": excerpt,
                    "section_id": section_id,
                    "heading_reference_id": _heading_reference_id(heading),
                    "relationship_tags": _classify_context(excerpt, heading),
                    "reference_records": _reference_records(heading + " " + excerpt),
                    "clause_references": list(dict.fromkeys(x["reference_text"] for x in _reference_records(heading + " " + excerpt)))[:8],
                })

        for raw in text.split("\n"):
            line = re.sub(r"\s+", " ", raw).strip()
            if not line:
                flush()
            elif _is_heading(line):
                flush()
                heading = line
                section_match = re.search(r"\bsection\s+([A-Z0-9.]+)", line, re.IGNORECASE)
                section_id = f"section:{section_match.group(1).upper()}" if section_match else section_id
            else:
                body.append(line)
        flush()
    return excerpts


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text) if len(token) >= 3 and token.lower() not in STOP_WORDS]


def _expand_query(text: str, category: str) -> tuple[list[str], list[str]]:
    base = _tokens(text)
    expanded = list(base)
    expanded.extend(_tokens(" ".join(SYNONYMS.get(category, ()))))
    expanded.extend(_tokens(" ".join(CATEGORY_TERMS.get(category, ()))))
    return list(dict.fromkeys(base)), list(dict.fromkeys(expanded))


def _bm25_rank(excerpts: list[dict[str, Any]], query_tokens: list[str]) -> list[int]:
    """Corpus-local BM25 ranking; score magnitudes are not exposed to users."""
    if not excerpts or not query_tokens:
        return []
    documents = [_tokens(item["heading"] + " " + item["excerpt"]) for item in excerpts]
    lengths = [len(document) for document in documents]
    average_length = sum(lengths) / max(len(lengths), 1)
    document_frequency = Counter(term for term in set(query_tokens) for document in documents if term in document)
    scored = []
    for index, document in enumerate(documents):
        frequencies = Counter(document)
        score = 0.0
        for term in set(query_tokens):
            term_frequency = frequencies[term]
            if not term_frequency:
                continue
            inverse_frequency = math.log(1 + (len(documents) - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5))
            denominator = term_frequency + 1.2 * (1 - 0.75 + 0.75 * lengths[index] / max(average_length, 1))
            score += inverse_frequency * (term_frequency * 2.2) / denominator
        scored.append((score, index))
    return [index for score, index in sorted(scored, reverse=True) if score > 0]


def _rrf_fuse(rankings: list[list[int]]) -> dict[int, float]:
    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, document_id in enumerate(ranking, start=1):
            fused[document_id] = fused.get(document_id, 0.0) + 1 / (RRF_K + rank)
    return fused


@lru_cache(maxsize=2)
def _load_embedding_model(model_name: str):
    from fastembed import TextEmbedding
    return TextEmbedding(model_name=model_name)


@lru_cache(maxsize=1)
def _load_reranker(model_name: str):
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    return TextCrossEncoder(model_name=model_name)


def _cosine(left: Any, right: Any) -> float:
    numerator = sum(float(a) * float(b) for a, b in zip(left, right))
    left_norm = math.sqrt(sum(float(a) ** 2 for a in left))
    right_norm = math.sqrt(sum(float(b) ** 2 for b in right))
    return numerator / (left_norm * right_norm) if left_norm and right_norm else 0.0


def _dense_rank(excerpts: list[dict[str, Any]], query: str) -> tuple[list[int], dict[int, float], str]:
    if os.getenv("CLAIMFLOW_EMBEDDINGS_ENABLED", "false").lower() not in {"1", "true", "yes"}:
        return [], {}, "disabled"
    model_name = os.getenv("CLAIMFLOW_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    try:
        model = _load_embedding_model(model_name)
        # BGE v1.5 recommends an instruction on short retrieval queries only.
        # E5 models use symmetric task prefixes; users can override either prefix.
        configured_query_prefix = os.getenv("CLAIMFLOW_EMBEDDING_QUERY_PREFIX")
        configured_passage_prefix = os.getenv("CLAIMFLOW_EMBEDDING_PASSAGE_PREFIX")
        if configured_query_prefix is None:
            configured_query_prefix = (
                "Represent this sentence for searching relevant passages: "
                if model_name.lower().startswith("baai/bge-") else
                ("query: " if "e5" in model_name.lower() else "")
            )
        if configured_passage_prefix is None:
            configured_passage_prefix = "passage: " if "e5" in model_name.lower() else ""
        passages = [
            configured_passage_prefix + item["heading"] + " " + item["excerpt"]
            for item in excerpts
        ]
        document_vectors = list(model.passage_embed(passages))
        query_vector = list(model.query_embed(configured_query_prefix + query))[0]
        scores = {index: _cosine(query_vector, vector) for index, vector in enumerate(document_vectors)}
        ranking = sorted(scores, key=lambda index: (scores[index], -index), reverse=True)
        return ranking, scores, "enabled_local"
    except ImportError:
        return [], {}, "unavailable_install_fastembed"
    except Exception:
        # Optional model failures must not take down the privacy-first lexical path.
        return [], {}, "unavailable_model_or_runtime"


def _cross_encoder_rank(query: str, candidates: list[dict[str, Any]]) -> tuple[list[int], str]:
    if not candidates:
        return [], "not_applicable"
    if os.getenv("CLAIMFLOW_RERANKER_ENABLED", "false").lower() not in {"1", "true", "yes"}:
        return [], "disabled"
    model_name = os.getenv("CLAIMFLOW_RERANKER_MODEL", "Xenova/ms-marco-MiniLM-L-6-v2")
    try:
        reranker = _load_reranker(model_name)
        scores = list(reranker.rerank(query, [item["heading"] + " " + item["excerpt"] for item in candidates]))
        return sorted(range(len(scores)), key=lambda index: (float(scores[index]), -index), reverse=True), "enabled_local"
    except ImportError:
        return [], "unavailable_install_fastembed"
    except Exception:
        return [], "unavailable_model_or_runtime"


def _candidate_matches(
    excerpt: dict[str, Any],
    category_terms: tuple[str, ...],
    query_tokens: list[str],
    expanded_tokens: list[str],
    category: str,
    reason: str,
) -> dict[str, Any] | None:
    text = (excerpt["heading"] + " " + excerpt["excerpt"]).lower()
    phrase_hits = [term for term in category_terms if _contains_phrase(text, term)]
    document_tokens = set(_tokens(text))
    token_hits = sorted(set(query_tokens).intersection(document_tokens))
    expanded_hits = sorted(set(expanded_tokens).intersection(document_tokens))
    exact_reason = bool(reason.strip()) and _contains_phrase(text, reason)
    # Category candidates need an explicit category anchor. BM25/dense similarity
    # can reorder anchored candidates, but cannot turn generic policy language into
    # a salvage/depreciation/deductible match.
    if category != "other" and not phrase_hits:
        return None
    if category == "other" and not exact_reason and len(set(token_hits)) < 2:
        return None
    return {
        **{key: excerpt[key] for key in (
            "passage_id", "page", "heading", "excerpt", "section_id",
            "heading_reference_id", "relationship_tags", "clause_references",
        )},
        "matched_terms": list(dict.fromkeys(phrase_hits + token_hits + expanded_hits))[:20],
        "term_match_count": len(set(phrase_hits + token_hits + expanded_hits)),
        "reference_links": [],
        "_phrase_score": len(phrase_hits) * 5 + len(token_hits) * 1.5 + (4 if exact_reason else 0),
    }


def _reference_index(excerpts: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    for item in excerpts:
        reference_id = item.get("heading_reference_id")
        if reference_id:
            index.setdefault(reference_id, []).append(item)
    return index


def _resolve_references(
    candidate: dict[str, Any],
    reference_index: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    links = []
    for reference in candidate.get("clause_references", []):
        match = REFERENCE_RE.search(reference)
        if not match:
            continue
        reference_id = _canonical_ref(match.group("kind"), match.group("ref"))
        if reference_id == candidate.get("heading_reference_id"):
            continue
        targets = reference_index.get(reference_id, [])
        if len(targets) == 1:
            target = targets[0]
            status = "resolved"
        elif len(targets) > 1:
            target = None
            status = "ambiguous"
        else:
            target = None
            status = "unresolved"
        links.append({
            "reference_text": reference,
            "reference_id": reference_id,
            "resolution_status": status,
            "target": None if target is None else {
                "passage_id": target["passage_id"],
                "page": target["page"],
                "heading": target["heading"],
                "excerpt": target["excerpt"],
            },
        })
    return links


def _context_for_candidate(
    candidate: dict[str, Any],
    excerpts: list[dict[str, Any]],
    reference_index: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    linked: list[dict[str, Any]] = []
    seen = {candidate["passage_id"]}
    for link in _resolve_references(candidate, reference_index):
        target = link["target"]
        if target and target["passage_id"] not in seen:
            seen.add(target["passage_id"])
            linked.append({
                **target,
                "relationship_tags": ["cross_reference"],
                "relationship": "explicit_reference",
                "resolution_status": "resolved",
                "reference_text": link["reference_text"],
            })
    # Related wording is shown separately and explicitly labelled as contextual,
    # not as a proven legal dependency.
    priority = {
        "exclusion_or_limitation": 0,
        "condition_or_warranty": 1,
        "endorsement_or_add_on": 2,
        "definition": 3,
        "schedule_or_information_sheet": 4,
        "cross_reference": 5,
    }
    contextual = [
        item for item in excerpts
        if item["passage_id"] not in seen and item["relationship_tags"]
    ]
    contextual.sort(key=lambda item: (
        min(priority.get(tag, 9) for tag in item["relationship_tags"]),
        0 if item.get("section_id") and item["section_id"] == candidate.get("section_id") else 1,
        item["page"] if item["page"] is not None else 999,
    ))
    for item in contextual:
        if len(linked) >= MAX_CONTEXT_LINKS:
            break
        linked.append({
            **{key: item[key] for key in ("passage_id", "page", "heading", "excerpt", "relationship_tags", "clause_references")},
            "relationship": "context_only_unverified",
            "resolution_status": "not_linked",
            "reference_text": None,
        })
    return linked[:MAX_CONTEXT_LINKS]


def build_policy_clause_review(
    source_pages: list[dict[str, Any]],
    raw_deductions: Any,
    source_name: str = "Policy wording",
) -> dict[str, Any]:
    if not isinstance(source_pages, list) or not source_pages:
        raise PolicyClauseReviewError("Policy wording must contain selectable text.")
    if any(not isinstance(page, dict) for page in source_pages):
        raise PolicyClauseReviewError("Each policy page must be an object containing text.")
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
    reference_index = _reference_index(excerpts)
    results = []
    retrieval_methods = [
        "category_anchored_phrase_matching",
        "curated_category_synonyms",
        "corpus_local_bm25",
        "reciprocal_rank_fusion",
    ]
    semantic_statuses, reranker_statuses = [], []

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

        query_text = " ".join(value for value in (reason, policy_clause, DEDUCTION_LABELS[kind]) if value)
        query_tokens, expanded_tokens = _expand_query(query_text, kind)
        category_terms = tuple(dict.fromkeys(CATEGORY_TERMS[kind] + SYNONYMS.get(kind, ())))
        phrase_rank = [
            doc_id for doc_id, item in enumerate(excerpts)
            if any(_contains_phrase(item["heading"] + " " + item["excerpt"], term) for term in category_terms)
        ]
        lexical_rank = _bm25_rank(excerpts, expanded_tokens)
        dense_rank, dense_scores, dense_status = _dense_rank(excerpts, query_text)
        semantic_statuses.append(dense_status)
        rankings = [phrase_rank, lexical_rank]
        if dense_rank:
            rankings.append(dense_rank)
            if "local_dense_embeddings" not in retrieval_methods:
                retrieval_methods.append("local_dense_embeddings")
        fused = _rrf_fuse(rankings)

        candidates = []
        for doc_id, rrf_score in fused.items():
            match = _candidate_matches(
                excerpts[doc_id], category_terms, query_tokens, expanded_tokens, kind, reason
            )
            if match is None:
                continue
            match["_rrf"] = rrf_score
            match["_dense_score"] = dense_scores.get(doc_id)
            candidates.append(match)
        candidates.sort(key=lambda item: (
            item["_rrf"], item["_phrase_score"], item["term_match_count"]
        ), reverse=True)

        reranked_order, reranker_status = _cross_encoder_rank(query_text, candidates[:MAX_RERANK_POOL])
        reranker_statuses.append(reranker_status)
        if reranked_order:
            pool = candidates[:MAX_RERANK_POOL]
            tail = candidates[MAX_RERANK_POOL:]
            candidates = [pool[position] for position in reranked_order] + tail
            if "local_cross_encoder_reranking" not in retrieval_methods:
                retrieval_methods.append("local_cross_encoder_reranking")

        selected = []
        seen = set()
        for item in candidates:
            identity = (item["page"], item["excerpt"])
            if identity in seen:
                continue
            seen.add(identity)
            item["reference_links"] = _resolve_references(item, reference_index)
            item["dense_similarity"] = (
                round(float(item["_dense_score"]), 4) if item["_dense_score"] is not None else None
            )
            item.pop("_rrf", None)
            item.pop("_dense_score", None)
            item.pop("_phrase_score", None)
            selected.append(item)
            if len(selected) == MAX_CANDIDATES:
                break

        related_context = []
        for item in selected:
            related_context.extend(_context_for_candidate(item, excerpts, reference_index))
        context_seen = set()
        deduped_context = []
        for item in related_context:
            if item["passage_id"] not in context_seen:
                context_seen.add(item["passage_id"])
                deduped_context.append(item)

        # Directly referenced clauses stay first. Context-only leads can be
        # reranked against the deduction query, but retain an explicit
        # unverified relationship label in the response.
        explicit_context = [
            item for item in deduped_context
            if item.get("relationship") == "explicit_reference"
        ]
        context_only = [
            item for item in deduped_context
            if item.get("relationship") != "explicit_reference"
        ]
        context_rank, context_reranker_status = _cross_encoder_rank(query_text, context_only)
        reranker_statuses.append(context_reranker_status)
        if context_rank:
            context_only = [context_only[position] for position in context_rank]
            if "local_context_cross_encoder_reranking" not in retrieval_methods:
                retrieval_methods.append("local_context_cross_encoder_reranking")
        related_context = (explicit_context + context_only)[:MAX_CONTEXT_LINKS]

        results.append({
            "index": index,
            "type": kind,
            "label": DEDUCTION_LABELS[kind],
            "reason": reason,
            "declared_policy_clause": policy_clause,
            "status": "candidate_passages_found" if selected else "no_candidate_found",
            "candidates": selected,
            "related_context": related_context,
            "unresolved_references": [
                link for item in selected for link in item["reference_links"]
                if link["resolution_status"] != "resolved"
            ],
        })

    dense_enabled = any(status == "enabled_local" for status in semantic_statuses)
    reranker_enabled = any(status == "enabled_local" for status in reranker_statuses)
    processing = "hybrid_lexical_dense_rrf" if dense_enabled else "hybrid_lexical_rrf"
    return {
        "source_name": (str(source_name or "Policy wording").strip()[:180] or "Policy wording"),
        "source_is_not_saved": True,
        "processing": processing,
        "retrieval_methods": retrieval_methods,
        "model_status": {
            "dense_retrieval": "enabled_local" if dense_enabled else (semantic_statuses[0] if semantic_statuses else "disabled"),
            "reranker": "enabled_local" if reranker_enabled else (reranker_statuses[0] if reranker_statuses else "disabled"),
            "policy_text_sent_to_hosted_model": False,
        },
        "requires_human_review": True,
        "notice": (
            "Results are ranked candidate passages, not a coverage interpretation. Direct references are "
            "resolved only when a unique matching heading exists in the supplied text. Other exclusions, "
            "endorsements and conditions are contextual leads, not proven legal links. Review the complete "
            "wording, schedule, definitions, endorsements, exclusions and claim facts. No candidate found "
            "does not prove that a provision is absent."
        ),
        "deductions": results,
    }
