"""Username/password register + login."""

from src.models import User, CreditWallet, CreditTransaction

API = "/api/v1/auth"
GOOD = {"username": "alice", "email": "alice@example.com", "password": "Secret123"}


def register(client, **overrides):
    return client.post(f"{API}/register", json={**GOOD, **overrides})


def test_register_returns_token_and_grants_30_credits(app_client, db_session):
    r = register(app_client)
    assert r.status_code == 201, r.text
    assert r.json()["access_token"]

    user = db_session.query(User).filter_by(username="alice").one()
    assert user.email == "alice@example.com"
    assert user.auth_provider == "password"
    assert user.google_sub is None

    wallet = db_session.query(CreditWallet).filter_by(user_id=user.id).one()
    assert wallet.total_credits == 30.0
    grant = db_session.query(CreditTransaction).filter_by(user_id=user.id).one()
    assert (grant.transaction_type, grant.balance_before, grant.balance_after) == ("grant", 0.0, 30.0)


def test_password_is_stored_as_bcrypt_hash(app_client, db_session):
    register(app_client)
    user = db_session.query(User).filter_by(username="alice").one()
    assert user.password_hash != GOOD["password"]
    assert GOOD["password"] not in user.password_hash
    assert user.password_hash.startswith("$2b$12$")


def test_duplicate_username_and_email_rejected(app_client):
    assert register(app_client).status_code == 201
    r = register(app_client, email="other@example.com", username="ALICE")
    assert r.status_code == 409 and "Username" in r.json()["error"]["message"]
    r = register(app_client, username="bob", email="Alice@Example.com")
    assert r.status_code == 409 and "email" in r.json()["error"]["message"]


def test_weak_or_overlong_password_rejected(app_client):
    assert register(app_client, password="alllowercase1").status_code == 422
    assert register(app_client, password="NoDigitsHere").status_code == 422
    assert register(app_client, password="Aa1" + "x" * 80).status_code == 422


def test_login_with_username(app_client):
    register(app_client)
    r = app_client.post(f"{API}/login", json={"username": "alice", "password": "Secret123"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]

    me = app_client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "alice"
    assert me.json()["auth_provider"] == "password"


def test_login_with_email_in_either_field(app_client):
    register(app_client)
    assert app_client.post(f"{API}/login", json={"username": "alice@example.com", "password": "Secret123"}).status_code == 200
    assert app_client.post(f"{API}/login", json={"email": "alice@example.com", "password": "Secret123"}).status_code == 200


def test_login_wrong_password_or_unknown_user(app_client):
    register(app_client)
    r = app_client.post(f"{API}/login", json={"username": "alice", "password": "Wrong1234"})
    assert r.status_code == 401
    r = app_client.post(f"{API}/login", json={"username": "nobody", "password": "Secret123"})
    assert r.status_code == 401


def test_login_requires_identifier(app_client):
    assert app_client.post(f"{API}/login", json={"password": "Secret123"}).status_code == 422


def test_me_requires_token(app_client):
    assert app_client.get(f"{API}/me").status_code in (401, 403)
