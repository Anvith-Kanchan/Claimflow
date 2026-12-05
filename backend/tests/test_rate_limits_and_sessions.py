from app import create_app
from app.extensions import db


def test_cookie_session_uses_double_submit_csrf_and_logout_clears_cookies(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "customer@example.test", "password": "Customer123!"},
    )
    assert login.status_code == 200
    assert "access_token_cookie" in login.headers.get("Set-Cookie", "")
    assert login.json["user"]["email"] == "customer@example.test"

    # The browser can authenticate using the HttpOnly cookie without reading its JWT.
    assert client.get("/api/auth/me").status_code == 200

    # Unsafe cookie-authenticated requests need the separate CSRF token header.
    csrf = client.get_cookie("csrf_access_token")
    assert csrf is not None
    rejected = client.post("/api/auth/logout")
    assert rejected.status_code != 200

    accepted = client.post("/api/auth/logout", headers={"X-CSRF-TOKEN": csrf.value})
    assert accepted.status_code == 200
    assert accepted.json["logged_out"] is True
    assert client.get("/api/auth/me").status_code == 401


def test_health_and_readiness_return_request_id(client):
    response = client.get("/api/ready", headers={"X-Request-ID": "ci-check-123"})
    assert response.status_code == 200
    assert response.json["status"] == "ready"
    assert response.headers["X-Request-ID"] == "ci-check-123"


def test_login_endpoint_is_rate_limited():
    application = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "RATELIMIT_ENABLED": True,
        "RATELIMIT_STORAGE_URI": "memory://",
        "JWT_SECRET_KEY": "rate-limit-test-secret",
    })
    with application.app_context():
        db.create_all()
    client = application.test_client()

    for _ in range(8):
        response = client.post("/api/auth/login", json={"email": "wrong@example.test", "password": "wrong"})
        assert response.status_code == 401

    limited = client.post("/api/auth/login", json={"email": "wrong@example.test", "password": "wrong"})
    assert limited.status_code == 429
    assert limited.json["error"]["code"] == "rate_limit_exceeded"

    with application.app_context():
        db.session.remove()
        db.drop_all()
