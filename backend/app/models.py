"""Database models for ClaimFlow's claims domain."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (db.CheckConstraint("role IN ('customer', 'admin')", name="ck_user_role"),)

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="customer")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    policies = db.relationship("Policy", back_populates="owner", cascade="all, delete-orphan")
    claims = db.relationship("Claim", back_populates="customer", cascade="all, delete-orphan")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
        }


class Policy(db.Model):
    __tablename__ = "policies"
    __table_args__ = (db.CheckConstraint("status IN ('active', 'inactive')", name="ck_policy_status"),)

    id = db.Column(db.Integer, primary_key=True)
    policy_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    coverage_amount = db.Column(db.Numeric(12, 2), nullable=False)
    policy_type = db.Column(db.String(80), nullable=False, default="Comprehensive")
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    owner = db.relationship("User", back_populates="policies")
    claims = db.relationship("Claim", back_populates="policy")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "policy_number": self.policy_number,
            "coverage_amount": float(self.coverage_amount),
            "policy_type": self.policy_type,
            "status": self.status,
        }


class Claim(db.Model):
    __tablename__ = "claims"
    __table_args__ = (
        db.CheckConstraint("claim_amount > 0", name="ck_claim_positive_amount"),
        db.CheckConstraint("status IN ('submitted', 'under_review', 'approved', 'rejected', 'settled')", name="ck_claim_status"),
        db.Index("ix_claims_customer_created", "customer_id", "created_at"),
        db.Index("ix_claims_status_created", "status", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    claim_number = db.Column(db.String(32), unique=True, nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    policy_id = db.Column(db.Integer, db.ForeignKey("policies.id"), nullable=False)
    claim_amount = db.Column(db.Numeric(12, 2), nullable=False)
    incident_date = db.Column(db.Date, nullable=False)
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(24), nullable=False, default="submitted", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    customer = db.relationship("User", back_populates="claims")
    policy = db.relationship("Policy", back_populates="claims")
    history = db.relationship(
        "ClaimHistory", back_populates="claim", cascade="all, delete-orphan", order_by="ClaimHistory.created_at"
    )
    settlement_audits = db.relationship(
        "SettlementAuditRecord", back_populates="claim", cascade="all, delete-orphan",
        order_by="SettlementAuditRecord.created_at.desc()",
    )

    def to_dict(self, include_customer: bool = False) -> dict:
        result = {
            "id": self.id,
            "claim_number": self.claim_number,
            "policy_number": self.policy.policy_number,
            "policy_type": self.policy.policy_type,
            "claim_amount": float(self.claim_amount),
            "incident_date": self.incident_date.isoformat(),
            "description": self.description,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
        if include_customer:
            result["customer"] = {"id": self.customer.id, "name": self.customer.name, "email": self.customer.email}
        return result


class ClaimHistory(db.Model):
    __tablename__ = "claim_history"

    id = db.Column(db.Integer, primary_key=True)
    claim_id = db.Column(db.Integer, db.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    from_status = db.Column(db.String(24), nullable=True)
    to_status = db.Column(db.String(24), nullable=False)
    note = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    claim = db.relationship("Claim", back_populates="history")
    actor = db.relationship("User")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "note": self.note,
            "actor": self.actor.name if self.actor else "System",
            "created_at": self.created_at.isoformat(),
        }


class IdempotencyRecord(db.Model):
    __tablename__ = "idempotency_records"
    __table_args__ = (db.UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    key = db.Column(db.String(128), nullable=False)
    request_hash = db.Column(db.String(64), nullable=False)
    claim_id = db.Column(db.Integer, db.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)



class SettlementAuditRecord(db.Model):
    """Explicitly saved arithmetic snapshot; uploaded source documents are never stored."""

    __tablename__ = "settlement_audit_records"
    __table_args__ = (
        db.Index("ix_settlement_audits_claim_created", "claim_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    claim_id = db.Column(db.Integer, db.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    input_snapshot = db.Column(db.JSON, nullable=False)
    result_snapshot = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    claim = db.relationship("Claim", back_populates="settlement_audits")
    actor = db.relationship("User")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "claim_id": self.claim_id,
            "actor": self.actor.name if self.actor else "Unknown",
            "input": self.input_snapshot,
            "result": self.result_snapshot,
            "created_at": self.created_at.isoformat(),
        }
