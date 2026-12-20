"""In-app purchase validation for credits (issue #27). The stores are replaced by fakes; the HTTP
clients are tested separately against mocked responses."""

import base64
import json
import time

import pytest
from jose import jwt

from src.config import get_settings
from src.errors import ApiError
from src.iap import StoreError
from src.routes import purchases

from .conftest import make_user, png_bytes

BUNDLE = "com.example.upscale"


class FakeApple:
    def __init__(self):
        self.txs = {}

    def add(self, tx_id, product="credits_100", **extra):
        self.txs[tx_id] = {"transactionId": tx_id, "bundleId": BUNDLE, "productId": product, "type": "Consumable",
                           "environment": "Sandbox", "price": 1990, "currency": "USD", **extra}

    def fetch_transaction(self, tx_id):
        if tx_id not in self.txs:
            raise StoreError(400, "invalid_receipt", "The App Store does not know this purchase")
        return self.txs[tx_id]


class FakeGoogle:
    def __init__(self):
        self.purchases, self.consumed = {}, []

    def add(self, token, product="credits_500", order="GPA.1111", state=0):
        self.purchases[(product, token)] = {"orderId": order, "purchaseState": state}

    def get_product_purchase(self, product, token):
        if (product, token) not in self.purchases:
            raise StoreError(400, "invalid_receipt", "Google Play does not know this purchase")
        return self.purchases[(product, token)]

    def consume(self, product, token):
        self.consumed.append((product, token))


@pytest.fixture()
def apple(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "apple_iap_bundle_id", BUNDLE)
    monkeypatch.setattr(s, "apple_iap_environment", "sandbox")
    fake = FakeApple()
    monkeypatch.setattr(purchases, "get_apple_client", lambda: fake)
    return fake


@pytest.fixture()
def google(monkeypatch):
    monkeypatch.setattr(get_settings(), "google_play_notification_secret", "s3cret")
    fake = FakeGoogle()
    monkeypatch.setattr(purchases, "get_google_client", lambda: fake)
    return fake


def _balance(client, headers):
    return client.get("/api/v1/auth/me", headers=headers).json()["total_credits"]


def _rows(db, kind):
    from src.models import CreditTransaction
    return db.query(CreditTransaction).filter_by(transaction_type=kind).all()


def _redeem_apple(client, headers, tx="1000001"):
    return client.post("/api/v1/purchases/apple", headers=headers, json={"transaction_id": tx})


def _redeem_google(client, headers, token="tok-" + "x" * 20, product="credits_500"):
    return client.post("/api/v1/purchases/google", headers=headers, json={"product_id": product, "purchase_token": token})


# ---- Apple ----

def test_products_listing(app_client):
    body = app_client.get("/api/v1/purchases/products").json()
    assert {"product_id": "credits_100", "credits": 100} in body["products"]


def test_apple_purchase_grants_credits_with_a_ledger_row(app_client, apple, db_session):
    from src.models import Payment
    headers = make_user(app_client)
    apple.add("1000001")
    r = _redeem_apple(app_client, headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "granted", "credits_granted": 100.0, "balance": 130.0, "transaction_id": "apple:1000001"}
    assert _balance(app_client, headers) == 130.0
    rows = _rows(db_session, "purchase")
    assert len(rows) == 1 and rows[0].credit_amount == 100 and rows[0].reference_id == "apple:1000001"
    assert rows[0].balance_before == 30 and rows[0].balance_after == 130
    pay = db_session.query(Payment).one()
    assert pay.external_id == "apple:1000001" and pay.status == "completed" and pay.payment_type == "iap_apple"
    assert pay.amount == pytest.approx(1.99)


def test_replayed_apple_receipt_grants_nothing(app_client, apple, db_session):
    from src.models import Payment
    headers = make_user(app_client)
    apple.add("1000001")
    assert _redeem_apple(app_client, headers).json()["status"] == "granted"
    again = _redeem_apple(app_client, headers)
    assert again.status_code == 200
    assert again.json()["status"] == "already_granted" and again.json()["credits_granted"] == 0.0
    assert _balance(app_client, headers) == 130.0
    assert len(_rows(db_session, "purchase")) == 1 and db_session.query(Payment).count() == 1


def test_apple_receipt_cannot_be_redeemed_by_another_account(app_client, apple):
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    apple.add("1000001")
    assert _redeem_apple(app_client, a).status_code == 200
    r = _redeem_apple(app_client, b)
    assert r.status_code == 409 and r.json()["error"]["code"] == "purchase_belongs_to_another_account"
    assert _balance(app_client, b) == 30.0


@pytest.mark.parametrize("extra,code", [
    ({"bundleId": "com.other.app"}, "invalid_receipt"),
    ({"revocationDate": 1760000000000}, "purchase_revoked"),
    ({"environment": "Production"}, "invalid_receipt"),
    ({"productId": "credits_999999"}, "unknown_product"),
])
def test_bad_apple_transactions_are_rejected(app_client, apple, extra, code):
    headers = make_user(app_client)
    apple.add("2000002", **extra)
    r = _redeem_apple(app_client, headers, "2000002")
    assert r.status_code == 400 and r.json()["error"]["code"] == code
    assert _balance(app_client, headers) == 30.0


def test_unknown_apple_transaction_is_rejected(app_client, apple):
    headers = make_user(app_client)
    r = _redeem_apple(app_client, headers, "9999")
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_receipt"


def test_purchases_need_sign_in(app_client, apple):
    assert app_client.post("/api/v1/purchases/apple", json={"transaction_id": "1"}).status_code == 401


def _apple_notification(tx_id, kind="REFUND"):
    signed_tx = jwt.encode({"transactionId": tx_id}, "k", algorithm="HS256")
    payload = jwt.encode({"notificationType": kind, "data": {"signedTransactionInfo": signed_tx}}, "k", algorithm="HS256")
    return {"signedPayload": payload}


def test_apple_refund_notification_takes_the_credits_back(app_client, apple, db_session):
    from src.models import Payment
    headers = make_user(app_client)
    apple.add("1000001")
    _redeem_apple(app_client, headers)
    assert _balance(app_client, headers) == 130.0

    apple.txs["1000001"]["revocationDate"] = 1760000000000  # Apple now says: refunded
    r = app_client.post("/api/v1/purchases/apple/notifications", json=_apple_notification("1000001"))
    assert r.status_code == 200 and r.json() == {"result": "refunded"}
    assert _balance(app_client, headers) == 30.0
    rows = _rows(db_session, "purchase_refund")
    assert len(rows) == 1 and rows[0].credit_amount == -100
    assert db_session.query(Payment).one().status == "refunded"

    again = app_client.post("/api/v1/purchases/apple/notifications", json=_apple_notification("1000001"))
    assert again.json() == {"result": "already_refunded"} and _balance(app_client, headers) == 30.0
    # and the receipt can no longer be redeemed
    assert _redeem_apple(app_client, headers).status_code == 400


def test_forged_refund_notification_cannot_remove_credits(app_client, apple):
    headers = make_user(app_client)
    apple.add("1000001")
    _redeem_apple(app_client, headers)
    r = app_client.post("/api/v1/purchases/apple/notifications", json=_apple_notification("1000001"))
    assert r.json() == {"result": "ignored"}  # the store says it is not revoked
    assert _balance(app_client, headers) == 130.0
    assert app_client.post("/api/v1/purchases/apple/notifications", json={"signedPayload": "garbage" * 5}).status_code == 400
    assert app_client.post("/api/v1/purchases/apple/notifications",
                           json=_apple_notification("1000001", "DID_RENEW")).json() == {"result": "ignored"}


def test_refund_after_the_credits_were_spent_blocks_further_jobs(app_client, apple, db_session, queued):
    from src.models import CreditWallet
    headers = make_user(app_client)
    apple.add("1000001")
    _redeem_apple(app_client, headers)
    w = db_session.query(CreditWallet).one()
    w.subscription_credits, w.purchased_credits = 0.0, 5.0  # the user spent most of it
    db_session.commit()
    apple.txs["1000001"]["revocationDate"] = 1760000000000
    app_client.post("/api/v1/purchases/apple/notifications", json=_apple_notification("1000001"))
    assert _balance(app_client, headers) == -95.0
    r = app_client.post("/api/v1/jobs", headers=headers, data={"scale": "2"}, files={"file": ("a.png", png_bytes(), "image/png")})
    assert r.status_code == 402 and r.json()["error"]["code"] == "insufficient_credits"


# ---- Google ----

def test_google_purchase_grants_once_and_consumes(app_client, google, db_session):
    from src.models import Payment
    headers = make_user(app_client)
    google.add("tok-" + "x" * 20)
    r = _redeem_google(app_client, headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "granted" and r.json()["credits_granted"] == 500.0 and r.json()["balance"] == 530.0
    assert google.consumed == [("credits_500", "tok-" + "x" * 20)]
    assert db_session.query(Payment).one().external_id == "google:GPA.1111"
    assert _rows(db_session, "purchase")[0].reference_id == "google:GPA.1111"

    again = _redeem_google(app_client, headers)
    assert again.json()["status"] == "already_granted" and again.json()["credits_granted"] == 0.0
    assert _balance(app_client, headers) == 530.0 and len(google.consumed) == 1


def test_google_pending_canceled_unknown_and_bad_product(app_client, google):
    headers = make_user(app_client)
    google.add("tok-" + "p" * 20, order="GPA.2", state=2)
    google.add("tok-" + "c" * 20, order="GPA.3", state=1)
    assert _redeem_google(app_client, headers, "tok-" + "p" * 20).json()["error"]["code"] == "purchase_pending"
    assert _redeem_google(app_client, headers, "tok-" + "c" * 20).json()["error"]["code"] == "purchase_not_completed"
    assert _redeem_google(app_client, headers, "tok-" + "z" * 20).json()["error"]["code"] == "invalid_receipt"
    assert _redeem_google(app_client, headers, product="nope").json()["error"]["code"] == "unknown_product"
    assert _balance(app_client, headers) == 30.0


def _pubsub(order, token):
    data = base64.b64encode(json.dumps({"packageName": "x", "voidedPurchaseNotification":
                                        {"purchaseToken": token, "orderId": order, "productType": 2}}).encode()).decode()
    return {"message": {"data": data}}


def test_google_voided_purchase_takes_credits_back(app_client, google, db_session):
    headers = make_user(app_client)
    token = "tok-" + "x" * 20
    google.add(token)
    _redeem_google(app_client, headers, token)
    google.purchases[("credits_500", token)]["purchaseState"] = 1  # voided
    r = app_client.post("/api/v1/purchases/google/notifications?secret=s3cret", json=_pubsub("GPA.1111", token))
    assert r.status_code == 200 and r.json() == {"result": "refunded"}
    assert _balance(app_client, headers) == 30.0
    assert len(_rows(db_session, "purchase_refund")) == 1
    r2 = app_client.post("/api/v1/purchases/google/notifications?secret=s3cret", json=_pubsub("GPA.1111", token))
    assert r2.json() == {"result": "already_refunded"} and _balance(app_client, headers) == 30.0


def test_google_notification_needs_the_secret_and_is_rechecked(app_client, google):
    headers = make_user(app_client)
    token = "tok-" + "x" * 20
    google.add(token)
    _redeem_google(app_client, headers, token)
    body = _pubsub("GPA.1111", token)
    assert app_client.post("/api/v1/purchases/google/notifications", json=body).status_code == 403
    assert app_client.post("/api/v1/purchases/google/notifications?secret=wrong", json=body).status_code == 403
    # right secret but Google says the purchase is still valid: nothing happens
    assert app_client.post("/api/v1/purchases/google/notifications?secret=s3cret", json=body).json() == {"result": "ignored"}
    assert _balance(app_client, headers) == 530.0


# ---- the store HTTP clients ----

class _Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


def _ec_pem():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode(), key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def test_apple_client_authenticates_with_an_es256_jwt_and_reads_the_transaction(monkeypatch):
    from src import iap
    private, public = _ec_pem()
    s = get_settings()
    for k, v in {"apple_iap_bundle_id": BUNDLE, "apple_iap_issuer_id": "issuer-1", "apple_iap_key_id": "KEY123",
                 "apple_iap_private_key": private, "apple_iap_environment": "sandbox"}.items():
        monkeypatch.setattr(s, k, v)
    seen = {}
    signed = jwt.encode({"transactionId": "42", "bundleId": BUNDLE, "productId": "credits_100"}, "x", algorithm="HS256")

    def fake_get(url, headers, timeout):
        seen.update(url=url, headers=headers)
        return _Resp(200, {"signedTransactionInfo": signed})
    monkeypatch.setattr(iap.requests, "get", fake_get)
    tx = iap.AppleStoreClient(s).fetch_transaction("42")
    assert tx["productId"] == "credits_100"
    assert seen["url"] == "https://api.storekit-sandbox.itunes.apple.com/inApps/v1/transactions/42"
    token = seen["headers"]["Authorization"].split()[1]
    assert jwt.get_unverified_header(token) == {"alg": "ES256", "kid": "KEY123", "typ": "JWT"}
    claims = jwt.decode(token, public, algorithms=["ES256"], audience="appstoreconnect-v1")
    assert claims["iss"] == "issuer-1" and claims["bid"] == BUNDLE and claims["exp"] - claims["iat"] <= 3600

    monkeypatch.setattr(s, "apple_iap_environment", "production")
    iap.AppleStoreClient(s).fetch_transaction("42")
    assert seen["url"].startswith("https://api.storekit.itunes.apple.com/")


@pytest.mark.parametrize("status,code,http", [(404, "invalid_receipt", 400), (401, "store_unavailable", 502), (500, "store_unavailable", 502)])
def test_apple_client_maps_store_errors(monkeypatch, status, code, http):
    from src import iap
    private, _ = _ec_pem()
    s = get_settings()
    for k, v in {"apple_iap_bundle_id": BUNDLE, "apple_iap_issuer_id": "i", "apple_iap_key_id": "k", "apple_iap_private_key": private}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(iap.requests, "get", lambda *a, **k: _Resp(status))
    with pytest.raises(ApiError) as e:
        iap.AppleStoreClient(s).fetch_transaction("1")
    assert e.value.status_code == http and e.value.code == code


def test_google_client_calls_the_play_api_with_a_service_account_token(monkeypatch, tmp_path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from src import iap
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    sa = tmp_path / "play.json"
    sa.write_text(json.dumps({"client_email": "svc@x.iam.gserviceaccount.com", "private_key": pem,
                              "token_uri": "https://oauth2.googleapis.com/token"}))
    s = get_settings()
    monkeypatch.setattr(s, "google_play_package_name", "com.example.upscale")
    monkeypatch.setattr(s, "google_play_service_account_file", str(sa))
    calls = []
    monkeypatch.setattr(iap.requests, "post", lambda url, **k: (calls.append(("POST", url, k)), _Resp(200, {"access_token": "ya29.t", "expires_in": 3600}))[1])
    monkeypatch.setattr(iap.requests, "request", lambda m, url, **k: (calls.append((m, url, k)), _Resp(200, {"orderId": "GPA.9", "purchaseState": 0}))[1])
    client = iap.GooglePlayClient(s)
    assert client.get_product_purchase("credits_500", "tok")["orderId"] == "GPA.9"
    client.consume("credits_500", "tok")
    base = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/com.example.upscale/purchases/products/credits_500/tokens/tok"
    assert calls[1][:2] == ("GET", base) and calls[1][2]["headers"]["Authorization"] == "Bearer ya29.t"
    assert calls[2][:2] == ("POST", base + ":consume")
    assert len([c for c in calls if c[1].endswith("/token")]) == 1  # the OAuth token is cached


def test_not_configured_is_503(app_client, monkeypatch):
    from src import iap
    headers = make_user(app_client)
    monkeypatch.setattr(iap, "_apple", None)
    monkeypatch.setattr(iap, "_google", None)
    s = get_settings()
    monkeypatch.setattr(s, "apple_iap_bundle_id", None)
    monkeypatch.setattr(s, "google_play_package_name", None)
    r = _redeem_apple(app_client, headers)
    assert r.status_code == 503 and r.json()["error"]["code"] == "iap_not_configured"
    r = _redeem_google(app_client, headers)
    assert r.status_code == 503 and r.json()["error"]["code"] == "iap_not_configured"
