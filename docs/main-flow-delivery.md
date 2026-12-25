# Main flow delivery

Scope: sign up / sign in, upload, scale choice, progress, result, download. Changes are in the working tree and not committed.

## What shipped

- CORS now allows `http://127.0.0.1:5173` (default `cors_origins` in `packages/backend/src/config.py`).
- Results page previews the upscaled video.
- A failed job stays on the Processing page with a Retry button and a plain error message.
- The UI rejects unsupported file types before upload.
- Web session renewal with the refresh token, and server-side revoke of the refresh token on logout.
- Google sign-in now keeps its refresh token.
- End-to-end test: `packages/frontend/e2e/main-flow.spec.mjs` (run steps are in the README, "Main flow").

## Behaviour to know

- The register form derives the username from the email.
- New users get 30 welcome credits (`WELCOME_CREDITS` in `routes/auth.py`), about one small job.
- The free plan allows output up to 2K, so 4x / 4K needs a paid plan.
- Video scale 2x / 3x / 4x means the 1080p / 2K / 4K tiers, not literal multipliers.
- CPU mode uses FFmpeg Lanczos.

## Unverified

- N13: oversized upload handling was not tested.
- Slider drag (before/after comparison) was not tested.
- Multi-tab refresh race: two tabs refreshing at once with a rotating refresh token may log one tab out. Not tested.
- Access token stays valid for its lifetime (15 minutes) after logout. Only the refresh token is revoked.
- The refresh token is stored in `localStorage`. Any XSS can read it. An httpOnly cookie would avoid this but needs backend and CORS changes. This is an accepted tradeoff for now, pending owner decision.
- GPU mode and Real-ESRGAN were not tested.
- Stripe (billing), S3 storage and SMTP (email) need real keys and were not exercised.

## Follow-ups

- Test oversized upload (N13) and add it to the e2e test.
- Test slider drag and the multi-tab refresh race.
- Decide on refresh token storage (httpOnly cookie vs localStorage) and on a shorter access token or a denylist for logout.
- Run the flow on GPU / Real-ESRGAN hardware.
- Test billing, S3 and email with sandbox keys.
- Owner decision needed: final plan prices and the welcome credit amount.
- Existing root docs (`CREDITS_SYSTEM.md`, `OUTPUT_SIZE_REFERENCE.md`, `CPU_GPU_MODE_CONFIG.md`, `BUILD_AND_RUN_GUIDE.md`) have not been checked against this change. Review them for stale content.
