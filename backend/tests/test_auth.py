def test_login_returns_token_and_role(client):
    response = client.post("/api/auth/login", json={
        "email": "customer@example.test", "password": "Customer123!"
    })
    assert response.status_code == 200
    assert response.json["user"]["role"] == "customer"
    assert response.json["access_token"]


def test_invalid_password_is_rejected(client):
    response = client.post("/api/auth/login", json={
        "email": "customer@example.test", "password": "wrong"
    })
    assert response.status_code == 401
    assert response.json["error"]["code"] == "invalid_credentials"


def test_me_returns_authenticated_user(client, customer_headers):
    response = client.get("/api/auth/me", headers=customer_headers)
    assert response.status_code == 200
    assert response.json["user"]["email"] == "customer@example.test"
