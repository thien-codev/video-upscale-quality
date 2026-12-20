"""App Store and Google Play clients for in-app purchase validation (issue #27).

The server never trusts what the phone says about a purchase. It asks the store:
  * Apple: App Store Server API, GET /inApps/v1/transactions/{transactionId}, authorised with an
    ES256 JWT made from the App Store Connect API key. The signed transaction in the answer came
    straight from Apple over TLS.
  * Google: Google Play Developer API, purchases.products.get with a service-account token.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Optional

import requests
from jose import jwt

from .config import get_settings
from .errors import ApiError

logger = logging.getLogger(__name__)

APPLE_HOSTS = {"production": "https://api.storekit.itunes.apple.com",
               "sandbox": "https://api.storekit-sandbox.itunes.apple.com"}
PLAY_SCOPE = "https://www.googleapis.com/auth/androidpublisher"
PLAY_API = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications"


class StoreError(ApiError):
    """A store lookup failed: 400 invalid_receipt (the store does not know this purchase),
    502 store_unavailable, 503 iap_not_configured."""


def _not_configured(store: str, hint: str) -> StoreError:
    return StoreError(503, "iap_not_configured", f"{store} purchases are not configured on the server ({hint})")


class AppleStoreClient:
    def __init__(self, settings=None):
        self.s = settings or get_settings()

    def _token(self) -> str:
        s = self.s
        if not s.apple_iap_configured:
            raise _not_configured("App Store", "APPLE_IAP_BUNDLE_ID, APPLE_IAP_ISSUER_ID, APPLE_IAP_KEY_ID, APPLE_IAP_PRIVATE_KEY")
        key = s.apple_iap_private_key or Path(s.apple_iap_private_key_path).read_text()
        now = int(time.time())
        return jwt.encode({"iss": s.apple_iap_issuer_id, "iat": now, "exp": now + 1800, "aud": "appstoreconnect-v1",
                           "bid": s.apple_iap_bundle_id}, key, algorithm="ES256", headers={"kid": s.apple_iap_key_id})

    def fetch_transaction(self, transaction_id: str) -> dict:
        """The decoded transaction (transactionId, productId, bundleId, revocationDate, ...) as Apple has it."""
        url = f"{APPLE_HOSTS[self.s.apple_iap_environment]}/inApps/v1/transactions/{transaction_id}"
        try:
            r = requests.get(url, headers={"Authorization": f"Bearer {self._token()}"}, timeout=15)
        except requests.RequestException as e:
            logger.error("App Store Server API unreachable: %s", e)
            raise StoreError(502, "store_unavailable", "Could not reach the App Store. Try again.")
        if r.status_code in (400, 404):
            raise StoreError(400, "invalid_receipt", "The App Store does not know this purchase")
        if r.status_code in (401, 403):
            logger.error("App Store Server API rejected our credentials: HTTP %s", r.status_code)
            raise StoreError(502, "store_unavailable", "Could not verify the purchase with the App Store")
        if r.status_code != 200:
            raise StoreError(502, "store_unavailable", "Could not verify the purchase with the App Store")
        signed = r.json().get("signedTransactionInfo")
        if not signed:
            raise StoreError(400, "invalid_receipt", "The App Store returned no transaction")
        # Came from Apple over TLS in answer to our authenticated request; no further signature check needed
        return jwt.get_unverified_claims(signed)


class GooglePlayClient:
    def __init__(self, settings=None):
        self.s = settings or get_settings()
        self._token: Optional[tuple[str, float]] = None

    def _access_token(self) -> str:
        s = self.s
        if not (s.google_play_package_name and s.google_play_service_account_file):
            raise _not_configured("Google Play", "GOOGLE_PLAY_PACKAGE_NAME, GOOGLE_PLAY_SERVICE_ACCOUNT_FILE")
        if self._token and self._token[1] > time.time() + 60:
            return self._token[0]
        info = json.loads(Path(s.google_play_service_account_file).read_text())
        now = int(time.time())
        assertion = jwt.encode({"iss": info["client_email"], "scope": PLAY_SCOPE, "aud": info["token_uri"],
                                "iat": now, "exp": now + 3600}, info["private_key"], algorithm="RS256")
        r = requests.post(info["token_uri"], data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                                    "assertion": assertion}, timeout=15)
        if r.status_code != 200:
            raise StoreError(502, "store_unavailable", "Could not authorise with Google Play")
        body = r.json()
        self._token = (body["access_token"], now + int(body.get("expires_in", 3600)))
        return self._token[0]

    def _call(self, method: str, path: str) -> requests.Response:
        url = f"{PLAY_API}/{self.s.google_play_package_name}/{path}"
        try:
            return requests.request(method, url, headers={"Authorization": f"Bearer {self._access_token()}"}, timeout=15)
        except requests.RequestException as e:
            logger.error("Google Play API unreachable: %s", e)
            raise StoreError(502, "store_unavailable", "Could not reach Google Play. Try again.")

    def get_product_purchase(self, product_id: str, purchase_token: str) -> dict:
        """purchases.products.get: orderId, purchaseState (0 purchased, 1 canceled, 2 pending), consumptionState..."""
        r = self._call("GET", f"purchases/products/{product_id}/tokens/{purchase_token}")
        if r.status_code in (400, 404, 410):
            raise StoreError(400, "invalid_receipt", "Google Play does not know this purchase")
        if r.status_code != 200:
            raise StoreError(502, "store_unavailable", "Could not verify the purchase with Google Play")
        return r.json()

    def consume(self, product_id: str, purchase_token: str) -> None:
        """Mark a consumable as used so it can be bought again (also acknowledges it)."""
        r = self._call("POST", f"purchases/products/{product_id}/tokens/{purchase_token}:consume")
        if r.status_code not in (200, 204):
            logger.warning("Google Play consume failed: HTTP %s", r.status_code)


_apple: Optional[AppleStoreClient] = None
_google: Optional[GooglePlayClient] = None


def get_apple_client() -> AppleStoreClient:
    global _apple
    if _apple is None:
        _apple = AppleStoreClient()
    return _apple


def get_google_client() -> GooglePlayClient:
    global _google
    if _google is None:
        _google = GooglePlayClient()
    return _google
