"""Create deterministic demo accounts and sample claims for local development."""

from datetime import date, timedelta
from decimal import Decimal

from . import create_app
from .extensions import db
from .models import Claim, ClaimHistory, Policy, User


def seed_demo_data() -> None:
    app = create_app()
    with app.app_context():
        # Schema creation is handled by Flask-Migrate before this seed command.

        admin = User.query.filter_by(email="admin@claimflow.demo").first()
        if admin is None:
            admin = User(name="Morgan Lee", email="admin@claimflow.demo", role="admin")
            admin.set_password("Admin123!")
            db.session.add(admin)

        customer = User.query.filter_by(email="alex@claimflow.demo").first()
        if customer is None:
            customer = User(name="Alex Morgan", email="alex@claimflow.demo", role="customer")
            customer.set_password("Customer123!")
            db.session.add(customer)

        db.session.flush()
        policy = Policy.query.filter_by(policy_number="POL-2026-001").first()
        if policy is None:
            policy = Policy(
                policy_number="POL-2026-001",
                owner_id=customer.id,
                coverage_amount=Decimal("500000.00"),
                policy_type="Comprehensive motor",
                status="active",
            )
            db.session.add(policy)
            db.session.flush()

        if Claim.query.count() == 0:
            claim_one = Claim(
                claim_number="CLM-DEMO-1001", customer_id=customer.id, policy_id=policy.id,
                claim_amount=Decimal("42500.00"), incident_date=date.today() - timedelta(days=4),
                description="Minor rear bumper damage after a low-speed parking collision.", status="submitted",
            )
            claim_two = Claim(
                claim_number="CLM-DEMO-1002", customer_id=customer.id, policy_id=policy.id,
                claim_amount=Decimal("18700.00"), incident_date=date.today() - timedelta(days=12),
                description="Windshield replacement required after road debris impact.", status="under_review",
            )
            db.session.add_all([claim_one, claim_two])
            db.session.flush()
            db.session.add_all([
                ClaimHistory(claim_id=claim_one.id, actor_id=customer.id, from_status=None, to_status="submitted", note="Claim submitted by customer."),
                ClaimHistory(claim_id=claim_two.id, actor_id=customer.id, from_status=None, to_status="submitted", note="Claim submitted by customer."),
                ClaimHistory(claim_id=claim_two.id, actor_id=admin.id, from_status="submitted", to_status="under_review", note="Initial document review started."),
            ])

        gate_demo_claim = Claim.query.filter_by(claim_number="CLM-DEMO-1003").first()
        if gate_demo_claim is None:
            gate_demo_claim = Claim(
                claim_number="CLM-DEMO-1003", customer_id=customer.id, policy_id=policy.id,
                claim_amount=Decimal("82000.00"), incident_date=date.today() - timedelta(days=18),
                description="Fictional sample: front bumper and headlamp repairs after a low-speed parking incident.",
                status="approved",
            )
            db.session.add(gate_demo_claim)
            db.session.flush()
            db.session.add_all([
                ClaimHistory(
                    claim_id=gate_demo_claim.id, actor_id=customer.id,
                    from_status=None, to_status="submitted",
                    note="Fictional admin-gate demo claim submitted by customer.",
                ),
                ClaimHistory(
                    claim_id=gate_demo_claim.id, actor_id=admin.id,
                    from_status="submitted", to_status="under_review",
                    note="Fictional sample entered initial document review.",
                ),
                ClaimHistory(
                    claim_id=gate_demo_claim.id, actor_id=admin.id,
                    from_status="under_review", to_status="approved",
                    note="Fictional sample approved for the pre-settlement review demonstration.",
                ),
            ])

        db.session.commit()
        print("ClaimFlow demo data is ready.")
        print("Customer: alex@claimflow.demo / Customer123!")
        print("Admin:    admin@claimflow.demo / Admin123!")
        print("Policy:   POL-2026-001")


if __name__ == "__main__":
    seed_demo_data()
