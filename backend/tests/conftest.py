import os

import pytest

from app import create_app
from app.extensions import db
from app.models import Policy, User


@pytest.fixture()
def app():
    application = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": os.getenv("TEST_DATABASE_URL", "sqlite://"),
        "RATELIMIT_ENABLED": False,
        "RATELIMIT_STORAGE_URI": "memory://",
        "RETURN_ACCESS_TOKEN": True,
        "JWT_COOKIE_SECURE": False,
        "JWT_SECRET_KEY": "test-secret-do-not-use-in-production",
    })
    with application.app_context():
        db.create_all()
        customer = User(name="Test Customer", email="customer@example.test", role="customer")
        customer.set_password("Customer123!")
        admin = User(name="Test Admin", email="admin@example.test", role="admin")
        admin.set_password("Admin123!")
        other = User(name="Other Customer", email="other@example.test", role="customer")
        other.set_password("Other123!")
        db.session.add_all([customer, admin, other])
        db.session.flush()
        db.session.add(Policy(
            policy_number="POL-TEST-001", owner_id=customer.id,
            coverage_amount=500000, policy_type="Comprehensive", status="active",
        ))
        db.session.add(Policy(
            policy_number="POL-OTHER-001", owner_id=other.id,
            coverage_amount=100000, policy_type="Comprehensive", status="active",
        ))
        db.session.commit()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json['access_token']}"}


@pytest.fixture()
def customer_headers(client):
    return login(client, "customer@example.test", "Customer123!")


@pytest.fixture()
def admin_headers(client):
    return login(client, "admin@example.test", "Admin123!")


@pytest.fixture()
def other_headers(client):
    return login(client, "other@example.test", "Other123!")
