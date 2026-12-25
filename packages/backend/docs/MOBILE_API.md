# Mobile API guide

Base URL: `https://<host>/api/v1`. The full, typed contract is `/openapi.json` (every route has a
response schema; `python scripts/check_openapi_responses.py` lists any that do not). Start the app
with `GET /app/config`.

## Errors

Every error is `{"error": {"code", "message", "details"}}`. Switch on `code`, show `message`.
`details` is an object or null (`details.fields` lists validation problems). Common codes:
`not_authenticated`, `token_expired`, `invalid_token`, `insufficient_credits` (402), `plan_resolution_limit`,
`plan_batch_limit`, `concurrent_job_limit`, `rate_limited` (429, `Retry-After`), `file_too_large` (413),
`offset_mismatch` (409, `details.offset`), `not_found`, `validation_error` (422).

## Sign-in and tokens

| Call | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/login` | password sign-in |
| `POST /auth/google/token` `{id_token}` | Google Sign-In SDK (iOS/Android) |
| `POST /auth/apple` `{identity_token, first_name?, last_name?, nonce?}` | Sign in with Apple |
| `GET /auth/google/login?app_redirect=<deep link>` | browser flow that ends on your deep link (`APP_DEEP_LINKS`) |
| `POST /auth/refresh` `{refresh_token}` | new access + refresh pair; the old refresh token dies |
| `POST /auth/logout` `{refresh_token, device_token?}` | sign out this device |
| `POST /auth/logout/all` | sign out every device |
| `GET /auth/me` | profile, `profile_picture_url`, credit totals |
| `DELETE /auth/me` `{password}` | delete the account and its files (Google/Apple accounts send no password) |

Access tokens last 15 minutes (`Authorization: Bearer`). On `token_expired`, refresh once and retry. A refresh token
used twice revokes the whole family: sign in again. Store refresh tokens in the Keychain / Keystore.

## Jobs

* Small files: `POST /jobs` (multipart). Large or flaky networks: resumable upload below.
* Send an `Idempotency-Key` header (any unique string) on `POST /jobs`, `POST /jobs/batch` and `POST /uploads/{id}/complete`
  so a retry returns the same job and charges once. Signed-in users only.
* Guests (no account): the response has `access_token`; send it as `X-Job-Token` on status, events, links, download and cancel.
  Free guest limits: HD output, `GUEST_JOBS_PER_DAY` jobs per IP per day.
* Guest access rules (`X-Job-Token`, enforced in `load_job_for`):
  * An account job is visible only to its owner (Bearer token). A guest job is visible to whoever sends its `X-Job-Token`.
  * Status, events, links, thumbnail/preview, download, cancel and delete all follow the same rule.
  * No access always gives `404 not_found`, never 403, so job ids cannot be probed. An account job ignores `X-Job-Token`.
  * `Authorization` present but bad or expired is `401`, never a silent guest.
  * Download: `400 job_not_completed` until the job completes, `410 output_expired` after the retention period.
  * Cancel: `204` for a pending or processing job and for one that is already cancelled (no second refund);
    `409 job_not_cancellable` once it is completed or failed.
  * Guests cannot call `GET /jobs`, `/jobs/credits/wallet` or `/jobs/credits/transactions` (`401`).
* Job `status` is one of `pending`, `queued`, `processing`, `completed`, `failed`, `cancelled`. Jobs start as `pending`
  and a worker moves them to `processing`; `queued` is accepted and counted as active but never set today, so show it like
  `pending`. `completed`, `failed` and `cancelled` are final. There is no stage field: use `progress_percentage`.
* `GET /jobs` and `GET /jobs/credits/transactions`: `?limit=&cursor=` -> `{items, next_cursor}`.
* Live status: `GET /jobs/{id}/events` (Server-Sent Events: `progress`, then `completed` / `failed` / `cancelled`).
* Push: `POST /devices` `{platform: ios|android, token}` once per launch (idempotent). One push when a job completes or fails.
* Results: `GET /jobs/{id}/links` -> signed `download_url`, `thumbnail_url`, `preview_url` (valid ~5 min, no header needed,
  correct `Content-Type`, Range supported).

## Resumable upload

1. `POST /uploads` `{filename, size, scale, denoise, sharpening, output_format}` -> `upload_id` (+ `access_token` for guests).
2. `PATCH /uploads/{id}` with header `Upload-Offset: <n>` and the raw bytes (<= `chunk_size`). 204 returns the new `Upload-Offset`.
3. After a dropped connection: `HEAD /uploads/{id}` -> `Upload-Offset`; continue from there. A wrong offset gets 409 `offset_mismatch`.
4. `POST /uploads/{id}/complete` -> the job.

## Credits and purchases

`GET /jobs/credits/wallet`, `POST /jobs/credits/estimate`, `GET /jobs/supported-scales?file_type=image|video`
(typed schemas; the full spec is `docs/openapi.json`, regenerate with `scripts/export_openapi.py`). In-app purchases: `GET /purchases/products`, then
`POST /purchases/apple {transaction_id}` or `POST /purchases/google {product_id, purchase_token}`. A replay grants nothing.

## Server settings the mobile features need

| Feature | Settings |
|---|---|
| Native Google sign-in | `GOOGLE_CLIENT_ID`, `GOOGLE_IOS_CLIENT_ID`, `GOOGLE_ANDROID_CLIENT_ID` |
| Sign in with Apple | `APPLE_CLIENT_IDS` (bundle id / Services ID) |
| Deep link | `APP_DEEP_LINKS='["myapp://auth/callback"]'` |
| Apple purchases | `APPLE_IAP_BUNDLE_ID`, `APPLE_IAP_ISSUER_ID`, `APPLE_IAP_KEY_ID`, `APPLE_IAP_PRIVATE_KEY` (or `_PATH`), `APPLE_IAP_ENVIRONMENT` |
| Google purchases | `GOOGLE_PLAY_PACKAGE_NAME`, `GOOGLE_PLAY_SERVICE_ACCOUNT_FILE`, `GOOGLE_PLAY_NOTIFICATION_SECRET` |
| Credit products | `IAP_CREDIT_PRODUCTS='{"credits_100":100}'` |
| Push | `PUSH_BACKEND=fcm\|apns\|both`, `FCM_SERVICE_ACCOUNT_FILE`, `APNS_KEY_ID`, `APNS_TEAM_ID`, `APNS_BUNDLE_ID`, `APNS_PRIVATE_KEY_PATH` |
| Several API workers | `RATE_LIMIT_BACKEND=redis`; keep resumable uploads on one host or a shared volume (`TEMP_DIR`) |
| Behind a proxy | `PUBLIC_BASE_URL`, `TRUST_PROXY_HEADERS=true` |
| Force update | `MINIMUM_APP_VERSION`, `LATEST_APP_VERSION`, `IOS_STORE_URL`, `ANDROID_STORE_URL` |
