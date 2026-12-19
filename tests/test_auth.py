from tests.conftest import DEMO_PASSWORD, api_token, login


def test_login_success_sets_cookie(client):
    login(client, "sales@example.com")
    response = client.get("/staff")
    assert response.status_code == 200
    assert "Staff portal" in response.text


def test_login_rejects_bad_password(client):
    client.get("/login")
    csrf = client.cookies.get("csrf_token")
    response = client.post(
        "/login",
        data={"email": "sales@example.com", "password": "wrong-password", "csrf_token": csrf},
    )
    assert response.status_code == 401


def test_api_login_and_me(client):
    token = api_token(client, "manager@example.com")
    response = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["role"] == "manager"


def test_unauthenticated_api_is_rejected(client):
    response = client.get("/api/v1/enquiries")
    assert response.status_code == 401


def test_passwords_are_hashed(db):
    from app.models import User

    user = db.query(User).filter(User.email == "admin@example.com").one()
    assert user.password_hash != DEMO_PASSWORD
    assert user.password_hash.startswith("$2")
