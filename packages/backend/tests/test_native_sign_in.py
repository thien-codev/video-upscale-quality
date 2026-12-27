"""Native Google and Apple sign-in with ID tokens (issue #15). Tokens are signed locally and the
providers' key sets are mocked."""

import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwk, jwt

from src import oidc
from src.config import get_settings
from src.models import CreditWallet, User

GOOGLE_WEB = "web-123.apps.googleusercontent.com"
GOOGLE_IOS = "ios-456.apps.googleusercontent.com"
GOOGLE_ANDROID = "android-789.apps.googleusercontent.com"
APPLE_APP = "com.example.upscale"
KID = "test-key-1"


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return private, public


PRIVATE, PUBLIC = _keypair()
OTHER_PRIVATE, OTHER_PUBLIC = _keypair()


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", GOOGLE_WEB)
    monkeypatch.setattr(s, "google_ios_client_id", GOOGLE_IOS)
    monkeypatch.setattr(s, "google_android_client_id", GOOGLE_ANDROID)
    monkeypatch.setattr(s, "apple_client_ids", [APPLE_APP])
    public_jwk = {**jwk.RSAKey(PUBLIC, "RS256").to_dict(), "kid": KID, "use": "sig"}
    monkeypatch.setattr(oidc, "fetch_jwks", lambda url, force=False: [public_jwk])


def _token(issuer, audience, private=PRIVATE, kid=KID, alg="RS256", exp_in=600, **claims):
    now = int(time.time())
    body = {"iss": issuer, "aud": audience, "sub": "sub-1", "iat": now, "exp": now + exp_in, **claims}
    return jwt.encode(body, private, algorithm=alg, headers={"kid": kid})


def google(audience=GOOGLE_IOS, **kw):
    kw.setdefault("email", "gina@gmail.com")
    kw.setdefault("email_verified", True)
    return _token("https://accounts.google.com", audience, **kw)


def apple(audience=APPLE_APP, **kw):
    return _token("https://appleid.apple.com", audience, **kw)


def post_google(client, token, **extra):
    return client.post("/api/v1/auth/google/token", json={"id_token": token, **extra})


def post_apple(client, token, **extra):
    return client.post("/api/v1/auth/apple", json={"identity_token": token, **extra})


# ---- Google ----

@pytest.mark.parametrize("audience", [GOOGLE_IOS, GOOGLE_ANDROID, GOOGLE_WEB])
def test_google_token_for_our_client_ids_signs_in(app_client, db_session, audience):
    r = post_google(app_client, google(audience, picture="https://img/x.png"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["access_token"] and body["refresh_token"]
    user = db_session.query(User).one()
    assert user.google_sub == "sub-1" and user.email == "gina@gmail.com" and user.auth_provider == "google"
    assert user.profile_picture_url == "https://img/x.png"
    assert db_session.query(CreditWallet).one().total_credits == 30.0
    me = app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}).json()
    assert me["email"] == "gina@gmail.com" and me["total_credits"] == 30.0


def test_google_second_sign_in_reuses_the_account(app_client, db_session):
    post_google(app_client, google())
    post_google(app_client, google())
    assert db_session.query(User).count() == 1


def test_forged_google_token_is_rejected(app_client, db_session):
    # signed with someone else's key but claiming our key id
    r = post_google(app_client, google(private=OTHER_PRIVATE))
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_id_token"
    assert db_session.query(User).count() == 0


def test_google_token_for_a_different_audience_is_rejected(app_client, db_session):
    r = post_google(app_client, google(audience="somebody-elses-app.apps.googleusercontent.com"))
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_id_token"
    assert db_session.query(User).count() == 0


def test_google_wrong_issuer_expired_and_unknown_key_are_rejected(app_client):
    assert post_google(app_client, _token("https://evil.example", GOOGLE_IOS, email="a@b.co")).status_code == 401
    expired = post_google(app_client, google(exp_in=-30))
    assert expired.status_code == 401 and "expired" in expired.json()["error"]["message"]
    assert post_google(app_client, google(kid="unknown-kid")).status_code == 401
    assert post_google(app_client, "not.a.jwt" + "x" * 20).status_code == 401


def test_algorithm_confusion_attacks_are_rejected(app_client):
    import base64, hashlib, hmac, json
    b64 = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    # HS256 signed with the (public) RSA key as the shared secret, built by hand: the classic attack
    signing_input = f"{b64({'alg': 'HS256', 'kid': KID})}.{b64({'iss': 'https://accounts.google.com', 'aud': GOOGLE_IOS, 'sub': 'x', 'email': 'e@x.co', 'exp': int(time.time()) + 600})}"
    sig = base64.urlsafe_b64encode(hmac.new(PUBLIC, signing_input.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    assert post_google(app_client, f"{signing_input}.{sig}").status_code == 401
    # an unsigned token
    unsigned = f"{b64({'alg': 'none', 'kid': KID})}.{b64({'iss': 'https://accounts.google.com', 'aud': GOOGLE_IOS, 'sub': 'x', 'email': 'e@x.co', 'exp': int(time.time()) + 600})}."
    assert post_google(app_client, unsigned).status_code == 401


def test_google_unverified_email_cannot_take_over_an_account(app_client):
    from .conftest import make_user
    make_user(app_client, "gina", email="gina@gmail.com")
    r = post_google(app_client, google(email_verified=False))
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"


def test_google_verified_email_links_to_the_existing_account(app_client, db_session):
    from .conftest import make_user
    make_user(app_client, "gina", email="gina@gmail.com")
    db_session.query(User).update({User.email_verified: True})  # the owner confirmed this email
    db_session.commit()
    assert post_google(app_client, google()).status_code == 200
    user = db_session.query(User).one()
    assert user.google_sub == "sub-1" and user.password_hash  # linked, password kept


def test_google_takes_over_an_account_whose_email_was_never_confirmed(app_client, db_session):
    """A password account with an unconfirmed email may belong to a squatter: the verified
    Google owner gets the account and the squatter's password is dropped."""
    from .conftest import make_user
    make_user(app_client, "gina", email="gina@gmail.com")
    assert post_google(app_client, google()).status_code == 200
    db_session.expire_all()
    user = db_session.query(User).one()
    assert user.google_sub == "sub-1" and user.password_hash is None


def test_google_nonce_is_checked_when_sent(app_client):
    assert post_google(app_client, google(nonce="abc"), nonce="abc").status_code == 200
    assert post_google(app_client, google(nonce="abc"), nonce="different").status_code == 401
    assert post_google(app_client, google(), nonce="abc").status_code == 401  # token has no nonce


def test_google_not_configured_is_503(app_client, monkeypatch):
    s = get_settings()
    for name in ("google_client_id", "google_ios_client_id", "google_android_client_id"):
        monkeypatch.setattr(s, name, None)
    r = post_google(app_client, google())
    assert r.status_code == 503 and r.json()["error"]["code"] == "sign_in_not_configured"


# ---- Apple ----

RELAY = "k3x9a7p2qz@privaterelay.appleid.com"


def test_apple_private_relay_email_is_stored_and_linked(app_client, db_session):
    r = post_apple(app_client, apple(sub="apple-001", email=RELAY, email_verified="true", is_private_email="true"),
                   first_name="Ada", last_name="Lovelace")
    assert r.status_code == 200, r.text
    user = db_session.query(User).one()
    assert user.email == RELAY and user.apple_sub == "apple-001" and user.auth_provider == "apple"
    assert user.email_verified is True and user.username.startswith("AdaLovelace")
    assert db_session.query(CreditWallet).one().total_credits == 30.0

    # Apple sends the email only the first time: later tokens find the account by sub
    r2 = post_apple(app_client, apple(sub="apple-001"))
    assert r2.status_code == 200
    assert db_session.query(User).count() == 1
    me = app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {r2.json()['access_token']}"}).json()
    assert me["email"] == RELAY


def test_apple_links_to_an_account_with_the_same_verified_email(app_client, db_session):
    from .conftest import make_user
    make_user(app_client, "ada", email="ada@example.com")
    db_session.query(User).update({User.email_verified: True})  # the owner confirmed this email
    db_session.commit()
    r = post_apple(app_client, apple(sub="apple-002", email="ada@example.com", email_verified=True))
    assert r.status_code == 200
    user = db_session.query(User).one()
    assert user.apple_sub == "apple-002" and user.password_hash


def test_apple_unverified_email_does_not_link(app_client):
    from .conftest import make_user
    make_user(app_client, "ada", email="ada@example.com")
    r = post_apple(app_client, apple(sub="apple-003", email="ada@example.com", email_verified="false"))
    assert r.status_code == 403


def test_forged_and_wrong_audience_apple_tokens_are_rejected(app_client, db_session):
    assert post_apple(app_client, apple(private=OTHER_PRIVATE, sub="x", email=RELAY)).status_code == 401
    assert post_apple(app_client, apple(audience="com.other.app", sub="x", email=RELAY)).status_code == 401
    assert post_apple(app_client, apple(exp_in=-5, sub="x", email=RELAY)).status_code == 401
    assert post_apple(app_client, _token("https://accounts.google.com", APPLE_APP, sub="x", email=RELAY)).status_code == 401
    assert db_session.query(User).count() == 0


def test_apple_new_user_without_email_is_400(app_client):
    r = post_apple(app_client, apple(sub="apple-004"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "email_missing"


def test_apple_nonce(app_client):
    assert post_apple(app_client, apple(sub="a5", email=RELAY, nonce="n-1"), nonce="n-1").status_code == 200
    import hashlib
    hashed = hashlib.sha256(b"n-2").hexdigest()  # iOS SDK puts the SHA-256 of the raw nonce in the token
    assert post_apple(app_client, apple(sub="a5", nonce=hashed), nonce="n-2").status_code == 200
    assert post_apple(app_client, apple(sub="a5", nonce="other"), nonce="n-3").status_code == 401


def test_apple_not_configured_is_503(app_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "apple_client_ids", [])
    assert post_apple(app_client, apple(sub="x", email=RELAY)).status_code == 503


def test_key_rotation_refetches_the_key_set(monkeypatch):
    """An unknown key id triggers one forced refetch before giving up."""
    calls = []
    new_jwk = {**jwk.RSAKey(PUBLIC, "RS256").to_dict(), "kid": "rotated", "use": "sig"}

    def fake(url, force=False):
        calls.append(force)
        return [new_jwk] if force else []
    monkeypatch.setattr(oidc, "fetch_jwks", fake)
    claims = oidc.verify_id_token(google(kid="rotated"), jwks_url="u", issuers=oidc.GOOGLE_ISSUERS, audiences=[GOOGLE_IOS])
    assert claims["sub"] == "sub-1" and calls == [False, True]


def test_provider_outage_is_503_not_401(app_client, monkeypatch):
    import requests

    def boom(url, force=False):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(oidc, "fetch_jwks", boom)
    r = post_google(app_client, google())
    assert r.status_code == 503 and r.json()["error"]["code"] == "sign_in_unavailable"
