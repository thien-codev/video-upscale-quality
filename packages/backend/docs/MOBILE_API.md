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

Access tokens last 15 minutes (`Authorization: Bearer`). On `token_expired`, refresh once and retry. An access token is tied
to its sign-in: after `POST /auth/logout`, `POST /auth/logout/all`, a password reset, or a password change made on another
device, it stops working at once with `401 session_revoked` (do not refresh; sign in again). Timestamps in every response
are UTC ISO 8601 ending in `Z`. A refresh token
used twice revokes the whole family: sign in again. Store refresh tokens in the Keychain / Keystore.

## Jobs

* Small files: `POST /jobs` (multipart). Large or flaky networks: resumable upload below.
* Send an `Idempotency-Key` header (any unique string, a new UUID per user action, reused for every retry of it) on
  `POST /jobs`, `POST /jobs/batch` and `POST /uploads/{id}/complete` so a retry or a double click returns the same job and
  charges once. Signed-in users only; keys are per user. The same key with a different upload is `409 idempotency_conflict`.
  The web client must send one on every export. CORS allows the header.
* Output size: `scale` is a true multiple of the source size (2x of 1280x720 is 2560x1440), aspect ratio kept, capped at 4K
  (3840x2160, mirrored 2160x3840 for portrait) and never smaller than the source. If the source already reaches the cap at
  that scale there is nothing to upscale: `400 source_too_large_for_scale` (nothing is charged). The plan limit (free: up to
  2K) is checked against this real output size, not against the scale name. The job `config` carries `source_width`,
  `source_height`, `output_width`, `output_height`, `effective_scale`. Result files are named `<name>_upscaled.<ext>`.
* Uploads are inspected before any credit is taken: `400` `empty_file`, `invalid_image`, `invalid_video`, `no_video_stream`,
  `image_too_large`, `video_too_long`. The extension allowlist still applies. Names longer than 255 characters are shortened
  (extension kept); `denoise` and `sharpening` must be 0-100 (`422` otherwise).
* Guests (no account): the response has `access_token`; send it as `X-Job-Token` on status, events, links, download and cancel.
  Free guest limits: HD output, `GUEST_JOBS_PER_DAY` jobs per IP per day.
* Guest access rules (`X-Job-Token`, enforced in `load_job_for`):
  * An account job is visible only to its owner (Bearer token). A guest job is visible to whoever sends its `X-Job-Token`.
  * Status, events, links, thumbnail/preview, download, cancel and delete all follow the same rule.
  * No access always gives `404 not_found`, never 403, so job ids cannot be probed. An account job ignores `X-Job-Token`.
  * `Authorization` present but bad or expired is `401`, never a silent guest.
  * Download: `400 job_not_completed` until the job completes, `410 output_expired` after the retention period; the job then
    shows `status: "expired"` in `GET /jobs/{id}` and `GET /jobs`.
  * Cancel: `204` for a pending or processing job and for one that is already cancelled (no second refund);
    `409 job_not_cancellable` once it is completed or failed.
  * Guests cannot call `GET /jobs`, `/jobs/credits/wallet` or `/jobs/credits/transactions` (`401`).
* Job `status` is one of `pending`, `queued`, `processing`, `completed`, `failed`, `cancelled`, `expired`. Jobs start as
  `pending` and a worker moves them to `processing`; `queued` is accepted and counted as active but never set today, so show it
  like `pending`. `completed`, `failed`, `cancelled` and `expired` (a completed job whose files were deleted after retention)
  are final. A job a worker lost is failed and refunded by the reaper (`processing` > 60 min, or `pending` > 15 min and gone
  from the queue). If queueing fails in a batch, that file and all later ones are failed and refunded (`503 queue_unavailable`
  lists `failed_job_ids` and `queued_job_ids`). There is no stage field: use `progress_percentage`.
* `GET /jobs` and `GET /jobs/credits/transactions`: `?limit=&cursor=` -> `{items, next_cursor}`.
* Live status: `GET /jobs/{id}/events` (Server-Sent Events: `progress`, then `completed` / `failed` / `cancelled`).
* Push: `POST /devices` `{platform: ios|android, token}` once per launch (idempotent). One push when a job completes or fails.
* Results: `GET /jobs/{id}/links` -> signed `download_url`, `thumbnail_url`, `preview_url` (valid ~5 min, no header needed,
  correct `Content-Type`, Range supported).

## Resumable upload

1. `POST /uploads` `{filename, size, scale, denoise, sharpening, output_format, source_width?, source_height?}` -> `upload_id`
   (+ `access_token` for guests). Send the pixel size when known so the output size and plan limit are checked up front.
2. `PATCH /uploads/{id}` with header `Upload-Offset: <n>` and the raw bytes (<= `chunk_size`). 204 returns the new `Upload-Offset`.
3. After a dropped connection: `HEAD /uploads/{id}` -> `Upload-Offset`; continue from there. A wrong offset gets 409 `offset_mismatch`.
4. `POST /uploads/{id}/complete` -> the job.

## Credits and purchases

`GET /jobs/credits/wallet`, `POST /jobs/credits/estimate` (send `source_width` and `source_height` to price the real output; the
response then has `output_width`, `output_height`, `effective_scale`, `output_label`; credits use the effective scale),
`GET /jobs/supported-scales?file_type=image|video` (`resolution` is the result for an example source: 960x540 video, 640x360 image)
(typed schemas; the full spec is `docs/openapi.json`, regenerate with `scripts/export_openapi.py`). In-app purchases: `GET /purchases/products`, then
`POST /purchases/apple {transaction_id}` or `POST /purchases/google {product_id, purchase_token}`. A replay grants nothing.

## Server settings the mobile features need

| Feature | Settings |
|---|---|
| Production safety | `ENVIRONMENT=production` refuses to start unless `JWT_SECRET` is at least 32 characters and not a known default |
| Admin by email | `ADMIN_EMAILS` only grants admin once the account's email is verified |
| Rate limits | `RATE_LIMIT_BACKEND=auto` (Redis when `REDIS_URL` is set, else memory; Redis errors fall back to memory), `TRUSTED_PROXIES=10.0.0.0/8,...` (`X-Forwarded-For` is believed only from these peers) |
| Reaper | `REAPER_INTERVAL_SECONDS=300`, `REAPER_PROCESSING_TIMEOUT_MINUTES=60`, `REAPER_PENDING_TIMEOUT_MINUTES=15` (needs Celery beat) |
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
