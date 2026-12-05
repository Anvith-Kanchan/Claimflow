"""HTTP endpoints for authentication, policies, claims and claim history."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required, set_access_cookies, unset_jwt_cookies
from sqlalchemy import or_, update
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .extensions import db, limiter
from .models import Claim, ClaimHistory, IdempotencyRecord, Policy, SettlementAuditRecord, User
from .settlement_audit import SettlementAuditError, build_settlement_audit
from .policy_clause_review import PolicyClauseReviewError, build_policy_clause_review, MAX_POLICY_CHARS
from .document_extraction import DocumentExtractionError, extract_with_openai, read_image_mime, read_pdf_pages
from .evidence_intelligence import build_document_completeness, compare_repair_line_items, build_escalation_dossier

api = Blueprint("api", __name__)

ALLOWED_TRANSITIONS = {
    "submitted": {"under_review"},
    "under_review": {"approved", "rejected"},
    "approved": {"settled"},
    "rejected": set(),
    "settled": set(),
}
VALID_STATUSES = set(ALLOWED_TRANSITIONS)


def error_response(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


def current_user() -> User | None:
    identity = get_jwt_identity()
    return db.session.get(User, int(identity)) if identity else None


def require_role(role: str):
    def decorator(fn):
        from functools import wraps

        @wraps(fn)
        @jwt_required()
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return error_response("unauthorized", "The user account no longer exists.", 401)
            if user.role != role:
                return error_response("forbidden", f"This action requires the {role} role.", 403)
            return fn(*args, **kwargs)
        return wrapped
    return decorator


def current_app_date() -> date:
    """Return today's date in the configured policyholder timezone."""
    return datetime.now(ZoneInfo(current_app.config.get("APP_TIMEZONE", "Asia/Kolkata"))).date()


def parse_amount(value) -> Decimal | None:
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0 or amount > Decimal("9999999999.99"):
            return None
        rounded = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        return None
    return rounded if rounded > 0 else None


def claim_access_or_404(claim_id: int, user: User) -> Claim | None:
    query = Claim.query.options(joinedload(Claim.policy), joinedload(Claim.customer)).filter_by(id=claim_id)
    if user.role != "admin":
        query = query.filter_by(customer_id=user.id)
    return query.first()


@api.post("/auth/login")
@limiter.limit("8 per minute")
def login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("validation_error", "A JSON object is required.", 400)
    email = str(payload.get("email", "")).strip().lower()
    password = payload.get("password", "")
    if not email or not isinstance(password, str):
        return error_response("validation_error", "Email and password are required.", 400)

    user = User.query.filter_by(email=email).first()
    if user is None or not user.check_password(password):
        return error_response("invalid_credentials", "Email or password is incorrect.", 401)

    token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "email": user.email},
    )
    response_body = {"user": user.to_dict()}
    if current_app.config.get("RETURN_ACCESS_TOKEN", True):
        response_body["access_token"] = token
    response = jsonify(response_body)
    set_access_cookies(response, token)
    return response


@api.post("/auth/logout")
@jwt_required()
def logout():
    response = jsonify({"logged_out": True})
    unset_jwt_cookies(response)
    return response


@api.get("/auth/me")
@jwt_required()
def me():
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    return jsonify({"user": user.to_dict()})


@api.get("/policies")
@jwt_required()
def list_policies():
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    query = Policy.query
    if user.role != "admin":
        query = query.filter_by(owner_id=user.id)
    policies = query.order_by(Policy.created_at.desc()).all()
    return jsonify({"items": [policy.to_dict() for policy in policies]})


@api.get("/claims")
@jwt_required()
def list_claims():
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    query = Claim.query.options(joinedload(Claim.policy), joinedload(Claim.customer))
    if user.role != "admin":
        query = query.filter_by(customer_id=user.id)

    status = request.args.get("status", "all").strip().lower()
    search = request.args.get("q", "").strip()
    if status != "all":
        if status not in VALID_STATUSES:
            return error_response("validation_error", "Unknown claim status filter.", 400)
        query = query.filter_by(status=status)
    if search:
        like = f"%{search[:100]}%"
        query = query.join(Policy).join(User, Claim.customer_id == User.id).filter(
            or_(Claim.claim_number.ilike(like), Policy.policy_number.ilike(like), User.name.ilike(like))
        )

    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(50, max(1, int(request.args.get("per_page", 10))))
    except ValueError:
        return error_response("validation_error", "Page and per_page must be integers.", 400)

    total = query.count()
    claims = query.order_by(Claim.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
    return jsonify({
        "items": [claim.to_dict(include_customer=user.role == "admin") for claim in claims],
        "pagination": {"page": page, "per_page": per_page, "total": total, "pages": (total + per_page - 1) // per_page},
    })


@api.post("/claims")
@require_role("customer")
def create_claim():
    user = current_user()
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("validation_error", "A JSON object is required.", 400)
    policy_number = str(payload.get("policy_number", "")).strip().upper()
    description = str(payload.get("description", "")).strip()
    incident_date_raw = str(payload.get("incident_date", "")).strip()
    amount = parse_amount(payload.get("claim_amount"))

    if not policy_number or not incident_date_raw or not description or amount is None:
        return error_response("validation_error", "Policy number, incident date, a positive claim amount and description are required.", 400)
    if len(description) < 20 or len(description) > 2000:
        return error_response("validation_error", "Description must be between 20 and 2,000 characters.", 400)
    try:
        incident_date = date.fromisoformat(incident_date_raw)
    except ValueError:
        return error_response("validation_error", "Incident date must use YYYY-MM-DD format.", 400)
    if incident_date > current_app_date():
        return error_response("validation_error", "Incident date cannot be in the future.", 400)

    policy = Policy.query.filter_by(policy_number=policy_number, owner_id=user.id, status="active").first()
    if policy is None:
        return error_response("invalid_policy", "An active policy belonging to your account was not found.", 404)
    if amount > Decimal(policy.coverage_amount):
        return error_response("coverage_exceeded", "Claim amount cannot exceed the policy coverage amount.", 400)

    idempotency_key = request.headers.get("Idempotency-Key", "").strip()
    if idempotency_key:
        if len(idempotency_key) > 128:
            return error_response("validation_error", "Idempotency-Key must be 128 characters or fewer.", 400)
        canonical = json.dumps({
            "policy_number": policy_number,
            "incident_date": incident_date.isoformat(),
            "description": description,
            "claim_amount": str(amount),
        }, sort_keys=True, separators=(",", ":"))
        request_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        existing = IdempotencyRecord.query.filter_by(user_id=user.id, key=idempotency_key).first()
        if existing:
            if existing.request_hash != request_hash:
                return error_response("idempotency_conflict", "This idempotency key was already used with a different request.", 409)
            existing_claim = db.session.get(Claim, existing.claim_id)
            return jsonify({"item": existing_claim.to_dict(), "replayed": True}), 200
    else:
        request_hash = None

    claim = Claim(
        claim_number=f"CLM-{secrets.token_hex(4).upper()}",
        customer_id=user.id,
        policy_id=policy.id,
        claim_amount=amount,
        incident_date=incident_date,
        description=description,
        status="submitted",
    )
    db.session.add(claim)
    db.session.flush()
    db.session.add(ClaimHistory(
        claim_id=claim.id,
        actor_id=user.id,
        from_status=None,
        to_status="submitted",
        note="Claim submitted by customer.",
    ))
    if idempotency_key:
        db.session.add(IdempotencyRecord(user_id=user.id, key=idempotency_key, request_hash=request_hash, claim_id=claim.id))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        # A concurrent retry may have won the unique-key race.
        if idempotency_key:
            existing = IdempotencyRecord.query.filter_by(user_id=user.id, key=idempotency_key).first()
            if existing:
                if existing.request_hash == request_hash:
                    replay = db.session.get(Claim, existing.claim_id)
                    return jsonify({"item": replay.to_dict(), "replayed": True}), 200
                return error_response(
                    "idempotency_conflict",
                    "This idempotency key was already used with a different request.",
                    409,
                )
        return error_response("conflict", "The claim could not be created because of a conflicting request.", 409)
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Claim creation failed")
        return error_response("database_error", "The claim could not be saved. Please try again.", 503)

    return jsonify({"item": claim.to_dict(), "replayed": False}), 201


@api.get("/claims/<int:claim_id>")
@jwt_required()
def get_claim(claim_id: int):
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)
    return jsonify({"item": claim.to_dict(include_customer=user.role == "admin")})


@api.get("/claims/<int:claim_id>/history")
@jwt_required()
def get_claim_history(claim_id: int):
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)
    events = (
        ClaimHistory.query.options(joinedload(ClaimHistory.actor))
        .filter_by(claim_id=claim.id)
        .order_by(ClaimHistory.created_at)
        .all()
    )
    return jsonify({"items": [event.to_dict() for event in events]})


@api.post("/claims/<int:claim_id>/settlement-audit")
@jwt_required()
def audit_claim_settlement(claim_id: int):
    """Check payout arithmetic and highlight evidence gaps for an owned claim."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("validation_error", "A JSON object is required.", 400)
    try:
        result = build_settlement_audit(payload, claim_context={
            "claim_amount": claim.claim_amount,
            "coverage_amount": claim.policy.coverage_amount,
            "claim_status": claim.status,
            "policy_number": claim.policy.policy_number,
        })
    except SettlementAuditError as exc:
        return error_response("validation_error", str(exc), 400)
    return jsonify({"item": result, "claim_number": claim.claim_number})


@api.post("/claims/<int:claim_id>/settlement-audits")
@jwt_required()
def save_settlement_audit(claim_id: int):
    """Persist an explicitly requested, source-document-free audit snapshot."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("validation_error", "A JSON object is required.", 400)
    try:
        result = build_settlement_audit(payload, claim_context={
            "claim_amount": claim.claim_amount,
            "coverage_amount": claim.policy.coverage_amount,
            "claim_status": claim.status,
            "policy_number": claim.policy.policy_number,
        })
    except SettlementAuditError as exc:
        return error_response("validation_error", str(exc), 400)

    totals = result["totals"]
    motor = result.get("motor_rule_checks", {})
    ctl = motor.get("ctl", {})
    saved_input = {
        "garage_invoice": totals["garage_invoice"],
        "assessed_amount": totals["surveyor_assessed"],
        "actual_payout": totals["actual_payout"],
        "deductions": [
            {
                "type": item["type"],
                "amount": item["amount"],
                "reason": item["reason"],
                "policy_clause": item["policy_clause"],
            }
            for item in result["deductions"]
        ],
        "policy_add_ons": result["policy_add_ons"],
        "motor_rule_checks": {
            "policy_uses_common_part_depreciation_schedule": motor.get("part_schedule_confirmed", False),
            "part_replacements": [
                {
                    "category": item["category"],
                    "part_amount": item["part_amount"],
                    "depreciation_applied": item["depreciation_applied"],
                }
                for item in motor.get("part_depreciation", [])
            ],
            "ctl": {
                "policy_uses_75_percent_test": ctl.get("policy_uses_75_percent_test", False),
                **({"idv": ctl["idv"], "repair_retrieval_cost_before_tax": ctl["repair_retrieval_cost_before_tax"]} if ctl.get("policy_uses_75_percent_test") else {}),
            },
            "return_to_invoice_addon": motor.get("return_to_invoice_addon", False),
        },
    }
    record = SettlementAuditRecord(
        claim_id=claim.id,
        actor_id=user.id,
        input_snapshot=saved_input,
        result_snapshot=result,
    )
    db.session.add(record)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Settlement audit snapshot could not be saved")
        return error_response("database_error", "The settlement review could not be saved. Please try again.", 503)
    return jsonify({"item": record.to_dict()}), 201


@api.get("/claims/<int:claim_id>/settlement-audits")
@jwt_required()
def list_settlement_audits(claim_id: int):
    """List recent saved audit snapshots for an accessible claim."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)

    try:
        limit = int(request.args.get("limit", "20"))
    except (TypeError, ValueError):
        return error_response("validation_error", "limit must be an integer between 1 and 50.", 400)
    if not 1 <= limit <= 50:
        return error_response("validation_error", "limit must be an integer between 1 and 50.", 400)

    records = (
        SettlementAuditRecord.query.options(joinedload(SettlementAuditRecord.actor))
        .filter_by(claim_id=claim.id)
        .order_by(SettlementAuditRecord.created_at.desc(), SettlementAuditRecord.id.desc())
        .limit(limit)
        .all()
    )
    return jsonify({"items": [record.to_dict() for record in records]})


@api.delete("/claims/<int:claim_id>/settlement-audits/<int:audit_id>")
@jwt_required()
def delete_settlement_audit(claim_id: int, audit_id: int):
    """Delete a saved snapshot created by this user (or by an administrator)."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)
    record = SettlementAuditRecord.query.filter_by(id=audit_id, claim_id=claim.id).first()
    if record is None:
        return error_response("not_found", "Saved settlement review not found.", 404)
    if user.role != "admin" and record.actor_id != user.id:
        return error_response("forbidden", "You can only delete settlement reviews you saved.", 403)
    db.session.delete(record)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Settlement audit snapshot deletion failed")
        return error_response("database_error", "The settlement review could not be deleted. Please try again.", 503)
    return jsonify({"deleted": True})


@api.post("/claims/<int:claim_id>/settlement-extraction")
@limiter.limit("6 per minute")
@jwt_required()
def extract_claim_settlement(claim_id: int):
    """Extract candidate settlement fields; values must be reviewed before audit."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)

    api_key = current_app.config.get("OPENAI_API_KEY")
    if not api_key:
        return error_response(
            "extraction_not_configured",
            "Document extraction needs OPENAI_API_KEY configured on the backend. Manual entry and demo scenarios remain available.",
            503,
        )

    source_name = "Pasted settlement text"
    source_pages = []
    source_image = None
    uploaded = request.files.get("file")
    if uploaded is not None:
        source_name = uploaded.filename or "settlement.pdf"
        document_bytes = uploaded.stream.read((4 * 1024 * 1024) + 1)
        if len(document_bytes) > 4 * 1024 * 1024:
            return error_response("validation_error", "PDF and image uploads are limited to 4 MB.", 413)
        if source_name.lower().endswith(".pdf"):
            try:
                source_pages = read_pdf_pages(document_bytes, source_name)
            except DocumentExtractionError as exc:
                return error_response("document_read_error", str(exc), 422)
        else:
            try:
                image_mime = read_image_mime(document_bytes, source_name)
                source_image = (document_bytes, image_mime)
            except DocumentExtractionError as exc:
                return error_response("document_read_error", str(exc), 422)
    else:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return error_response("validation_error", "Upload a PDF / image or provide a JSON object containing source_text.", 400)
        source_text = payload.get("source_text")
        if not isinstance(source_text, str) or not source_text.strip():
            return error_response("validation_error", "source_text must be a non-empty string.", 400)
        if len(source_text) > 30000:
            return error_response("validation_error", "Pasted source text is limited to 30,000 characters.", 400)
        source_name = str(payload.get("source_name") or source_name)[:180]
        source_pages = [{"page": None, "text": source_text.strip()}]

    try:
        draft = extract_with_openai(
            source_pages,
            source_name,
            api_key=api_key,
            model=current_app.config.get("OPENAI_MODEL", "gpt-5.6"),
            source_image=source_image,
        )
    except DocumentExtractionError as exc:
        return error_response("extraction_error", str(exc), 422)
    except Exception:
        current_app.logger.exception("Settlement document extraction failed")
        return error_response(
            "extraction_provider_error",
            "The extraction provider could not process this document. Check the backend configuration and try again.",
            502,
        )
    return jsonify({"item": draft, "claim_number": claim.claim_number})


@api.post("/claims/<int:claim_id>/policy-clause-review")
@limiter.limit("12 per minute")
@jwt_required()
def review_policy_clauses(claim_id: int):
    """Find candidate policy passages locally; never decide coverage or save source text."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)

    uploaded = request.files.get("file")
    if uploaded is not None:
        source_name = uploaded.filename or "policy-wording.pdf"
        if not source_name.lower().endswith(".pdf"):
            return error_response("validation_error", "Upload a selectable-text PDF or paste policy wording.", 400)
        document_bytes = uploaded.read()
        if len(document_bytes) > 4 * 1024 * 1024:
            return error_response("validation_error", "Policy PDF uploads are limited to 4 MB.", 413)
        try:
            source_pages = read_pdf_pages(document_bytes, source_name)
        except DocumentExtractionError as exc:
            return error_response("document_read_error", str(exc), 422)
        try:
            deductions = json.loads(request.form.get("deductions", ""))
        except (TypeError, ValueError):
            return error_response("validation_error", "A valid deductions JSON array is required.", 400)
    else:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return error_response("validation_error", "Provide a JSON object containing source_text and deductions.", 400)
        source_text = payload.get("source_text")
        if not isinstance(source_text, str) or not source_text.strip():
            return error_response("validation_error", "source_text must be a non-empty string.", 400)
        if len(source_text) > MAX_POLICY_CHARS:
            return error_response("validation_error", "Policy text is limited to 30,000 characters.", 400)
        source_name = str(payload.get("source_name") or "Pasted policy wording")[:180]
        source_pages = [{"page": None, "text": source_text.strip()}]
        deductions = payload.get("deductions")

    try:
        result = build_policy_clause_review(source_pages, deductions, source_name)
    except PolicyClauseReviewError as exc:
        return error_response("validation_error", str(exc), 400)
    return jsonify({"item": result, "claim_number": claim.claim_number})


@api.post("/claims/<int:claim_id>/document-completeness")
@jwt_required()
def document_completeness(claim_id: int):
    """Return a non-persistent checklist for the core settlement evidence."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("validation_error", "A JSON object is required.", 400)
    try:
        result = build_document_completeness(payload.get("documents", []))
    except ValueError as exc:
        return error_response("validation_error", str(exc), 400)
    return jsonify({"item": result, "claim_number": claim.claim_number})


@api.post("/claims/<int:claim_id>/line-item-comparison")
@limiter.limit("20 per minute")
@jwt_required()
def line_item_comparison(claim_id: int):
    """Suggest one-to-one invoice / assessment line matches for human review."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("validation_error", "A JSON object is required.", 400)
    try:
        result = compare_repair_line_items(payload.get("invoice_lines"), payload.get("assessment_lines"))
    except ValueError as exc:
        return error_response("validation_error", str(exc), 400)
    return jsonify({"item": result, "claim_number": claim.claim_number})


@api.post("/claims/<int:claim_id>/escalation-dossier")
@limiter.limit("10 per minute")
@jwt_required()
def create_escalation_dossier(claim_id: int):
    """Build an evidence-linked clarification draft from a fresh server-side audit."""
    user = current_user()
    if user is None:
        return error_response("unauthorized", "The user account no longer exists.", 401)
    claim = claim_access_or_404(claim_id, user)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("settlement"), dict):
        return error_response("validation_error", "A settlement object is required.", 400)
    try:
        audit = build_settlement_audit(payload["settlement"], claim_context={
            "claim_amount": claim.claim_amount,
            "coverage_amount": claim.policy.coverage_amount,
            "claim_status": claim.status,
            "policy_number": claim.policy.policy_number,
        })
        comparison = None
        if "invoice_lines" in payload or "assessment_lines" in payload:
            comparison = compare_repair_line_items(payload.get("invoice_lines"), payload.get("assessment_lines"))
        dossier = build_escalation_dossier(claim.claim_number, audit, payload.get("evidence_refs"), comparison)
    except (ValueError, SettlementAuditError) as exc:
        return error_response("validation_error", str(exc), 400)
    return jsonify({"item": dossier, "audit": audit, "claim_number": claim.claim_number})


@api.patch("/claims/<int:claim_id>/status")
@require_role("admin")
def update_claim_status(claim_id: int):
    admin = current_user()
    claim = db.session.get(Claim, claim_id)
    if claim is None:
        return error_response("not_found", "Claim not found.", 404)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("validation_error", "A JSON object is required.", 400)
    next_status = str(payload.get("status", "")).strip().lower()
    note = str(payload.get("note", "")).strip()
    if next_status not in VALID_STATUSES:
        return error_response("validation_error", "A valid claim status is required.", 400)
    if next_status not in ALLOWED_TRANSITIONS[claim.status]:
        return error_response("invalid_transition", f"A claim cannot move from {claim.status} to {next_status}.", 409)
    if next_status == "rejected" and len(note) < 10:
        return error_response("validation_error", "A rejection reason of at least 10 characters is required.", 400)

    if next_status == "settled":
        settlement_review = payload.get("settlement_review")
        if not isinstance(settlement_review, dict):
            return error_response(
                "settlement_review_required",
                "Run a pre-settlement review before marking this claim as settled.",
                409,
            )
        try:
            review_result = build_settlement_audit(settlement_review, claim_context={
                "claim_amount": claim.claim_amount,
                "coverage_amount": claim.policy.coverage_amount,
                "claim_status": claim.status,
                "policy_number": claim.policy.policy_number,
            })
        except SettlementAuditError as exc:
            return error_response("validation_error", str(exc), 400)

        review_flags = [
            flag for flag in review_result["flags"]
            if flag["severity"] in {"review", "warning"}
        ]
        if review_flags:
            acknowledged = payload.get("settlement_review_acknowledged") is True
            if not acknowledged or len(note) < 20:
                return jsonify({
                    "error": {
                        "code": "settlement_review_acknowledgement_required",
                        "message": "The pre-settlement review has items requiring attention. Acknowledge the findings and record a reason of at least 20 characters to override them.",
                    },
                    "review_flags": review_flags,
                }), 409
        elif not note:
            note = "Pre-settlement review completed: no review or warning flags were raised."

    if len(note) > 500:
        return error_response("validation_error", "Note must be 500 characters or fewer.", 400)

    previous = claim.status
    transition = db.session.execute(
        update(Claim)
        .where(Claim.id == claim.id, Claim.status == previous)
        .values(status=next_status)
    )
    if transition.rowcount != 1:
        db.session.rollback()
        return error_response(
            "status_conflict",
            "The claim status changed while this request was being processed. Reload the claim and try again.",
            409,
        )
    db.session.add(ClaimHistory(
        claim_id=claim.id,
        actor_id=admin.id,
        from_status=previous,
        to_status=next_status,
        note=note or None,
    ))
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Claim status update failed")
        return error_response("database_error", "The status could not be updated. Please try again.", 503)
    return jsonify({"item": claim.to_dict(include_customer=True)})
