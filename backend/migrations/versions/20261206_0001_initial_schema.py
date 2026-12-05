"""Initial ClaimFlow schema, safe for the existing MVP database.

Revision ID: 20261206_0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0001"
down_revision = None
branch_labels = None
depends_on = None


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table_name):
    return {item["name"] for item in sa.inspect(op.get_bind()).get_indexes(table_name)}


def upgrade():
    existing = _tables()

    if "users" not in existing:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("role IN ('customer', 'admin')", name="ck_user_role"),
        )
    if "policies" not in existing:
        op.create_table(
            "policies",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("policy_number", sa.String(length=40), nullable=False),
            sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("coverage_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("policy_type", sa.String(length=80), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_policy_status"),
        )
    if "claims" not in existing:
        op.create_table(
            "claims",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("claim_number", sa.String(length=32), nullable=False),
            sa.Column("customer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("policy_id", sa.Integer(), sa.ForeignKey("policies.id"), nullable=False),
            sa.Column("claim_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("incident_date", sa.Date(), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("claim_amount > 0", name="ck_claim_positive_amount"),
            sa.CheckConstraint("status IN ('submitted', 'under_review', 'approved', 'rejected', 'settled')", name="ck_claim_status"),
        )
    if "claim_history" not in existing:
        op.create_table(
            "claim_history",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("claim_id", sa.Integer(), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("from_status", sa.String(length=24), nullable=True),
            sa.Column("to_status", sa.String(length=24), nullable=False),
            sa.Column("note", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    if "idempotency_records" not in existing:
        op.create_table(
            "idempotency_records",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("key", sa.String(length=128), nullable=False),
            sa.Column("request_hash", sa.String(length=64), nullable=False),
            sa.Column("claim_id", sa.Integer(), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),
        )
    if "settlement_audit_records" not in existing:
        op.create_table(
            "settlement_audit_records",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("claim_id", sa.Integer(), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("input_snapshot", sa.JSON(), nullable=False),
            sa.Column("result_snapshot", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    # Ensure named lookup indexes also exist when upgrading an older db.create_all schema.
    current = _tables()
    index_specs = {
        "users": [("ix_users_email", ["email"], True)],
        "policies": [("ix_policies_policy_number", ["policy_number"], True)],
        "claims": [
            ("ix_claims_claim_number", ["claim_number"], True),
            ("ix_claims_status", ["status"], False),
            ("ix_claims_customer_created", ["customer_id", "created_at"], False),
            ("ix_claims_status_created", ["status", "created_at"], False),
        ],
        "claim_history": [("ix_claim_history_claim_id", ["claim_id"], False)],
        "settlement_audit_records": [("ix_settlement_audits_claim_created", ["claim_id", "created_at"], False)],
    }
    for table_name, definitions in index_specs.items():
        if table_name not in current:
            continue
        present = _indexes(table_name)
        for index_name, columns, unique in definitions:
            if index_name not in present:
                op.create_index(index_name, table_name, columns, unique=unique)


def downgrade():
    # This revision can also adopt an existing db.create_all() prototype DB.
    # It cannot safely identify which tables pre-dated this revision, so an
    # automatic downgrade could destroy user/demo data. Restore a verified
    # backup explicitly instead of dropping the claims schema.
    raise RuntimeError(
        "The compatibility initial migration is intentionally irreversible; "
        "restore a verified database backup to roll back."
    )
