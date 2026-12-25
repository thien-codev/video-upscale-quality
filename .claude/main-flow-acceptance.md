# Main flow acceptance checks

Scope: sign up, sign in/out, upload a video, upscale, progress, result, download.
Env: API http://localhost:5001, frontend http://127.0.0.1:5173, CPU mode, Celery + Redis running.
Evidence goes in the PR description or an evidence folder, not committed as media.

## Test data (create once, outside the repo)
- `/tmp/qa/in_480p.mp4`: `ffmpeg -f lavfi -i testsrc=size=854x480:rate=24 -t 2 -pix_fmt yuv420p /tmp/qa/in_480p.mp4`
  (tiny, so CPU Real-ESRGAN finishes). Capture `ffprobe -v error -select_streams v:0 -show_entries stream=width,height,codec_name -of csv=p=0 /tmp/qa/in_480p.mp4`.
- `/tmp/qa/notes.txt` (any text), `/tmp/qa/fake.mp4` (`echo hi > fake.mp4`), `/tmp/qa/tool.exe`.
- User: `qa_user1` / `qa1@example.com` / `Passw0rdQA` (8+ chars, 1 uppercase, 1 digit).

## Known behaviours the checks rely on (from code)
- Register: username 3-50 chars, password 8-72 bytes with 1 uppercase and 1 digit; 30 welcome credits; 201 + token. Duplicate email 409 `email_taken`, duplicate username 409 `username_taken`.
- Login accepts username or email; wrong credentials 401 `invalid_credentials` (same message for unknown user).
- Video scales: 2x=1080p (1920x1080), 3x=2K (2560x1440), 4x=4K (3840x2160). Allowed video types: mp4, mov, mkv, webm. Max 5000 MB.
- Frontend blocks scale >= 4x for guests (toast "Sign in required for 4K and 8K upscaling"); backend allows guests only 2x.
- Free plan max video resolution is "2k" (plans.py), so 4x as a free user should be rejected 403 `plan_resolution_limit`. Check M4-b and M7 against this. If 4K is wanted for free users that is a product decision, not a test failure.

## Positive checks

### M1 Sign-up
1. UI: open `/`, click Header "Sign in", then "Create an account". Fill Username `qa_user1`, Email `qa1@example.com`, Password `Passw0rdQA`; click "Create account".
   Pass: lands on home signed in, Header shows user and "Sign out", no error banner.
   Evidence: screenshot of Header after sign-up.
2. API: `curl -s -X POST localhost:5001/auth/register -H 'Content-Type: application/json' -d '{"username":"qa_api1","email":"qa_api1@example.com","password":"Passw0rdQA"}'`
   Pass: HTTP 201, body has an access token. Evidence: status + body (token redacted).
3. `GET /auth/me` with `Authorization: Bearer <token>`: pass = 200 with the username and email. `GET /jobs/credits/wallet`: pass = balance 30. Evidence: both outputs.
4. Reload the browser page: pass = still signed in.

### M2 Sign-in / sign-out
1. In UI click "Sign out". Pass: Header shows sign-in option; reload stays signed out; `GET /auth/me` with the old token is 401 after `POST /auth/logout` (note actual result).
2. Sign in with username `qa_user1` + password; pass = signed in. Repeat with email `qa1@example.com`; pass = signed in. Case-insensitive check: `QA_USER1`, pass = signed in.
   Evidence: screenshots, `POST /auth/login` status codes (200).
3. `POST /auth/refresh` per its contract returns a new token (if refresh cookie/token flow is used). Evidence: status.

### M3 Upload video
1. Signed in, on `/` use the video input (`input[type=file][accept="video/*"]`) to select `/tmp/qa/in_480p.mp4`.
   Pass: Uploaded page shows the file name, an "Original" preview that plays/shows a frame, "Ready" label, and scale buttons `2x 3x 4x` (video set, not 8x).
   Evidence: screenshot.
2. Click "Add more" input with the same file: pass = list shows 2 files and the button reads "Export all (2 files)". Remove one if supported.

### M4 Pick scale and start upscale
1. Select `2x`; click "Export". Pass: `POST /jobs` returns 200 with a job id (watch Network tab or API log) and UI moves to the Processing page. Evidence: screenshot + job id.
2. Variant 4x (4K) as the free user: pass = either job created, or clear error naming the plan limit (API `403 plan_resolution_limit`). Record which. Not a silent failure.
3. Credits: `GET /jobs/credits/estimate` before; wallet balance after job creation is lower by the estimate. Evidence: wallet before/after.
4. API equivalent: `curl -s -X POST localhost:5001/jobs -H "Authorization: Bearer $T" -F file=@/tmp/qa/in_480p.mp4 -F scale=2 -F output_format=mp4`. Pass: 200 with job id.
5. Idempotency: repeat 4 with `-H 'Idempotency-Key: k1'` twice; pass = same job id both times, wallet charged once.

### M5 Progress to completion
1. Processing page: pass = progress shows a percent that rises, ETA text (`[data-testid=eta]`) appears, and a Cancel button (`[data-testid=cancel-job]`) is present. Evidence: 2 screenshots at different percents, or a short GIF.
2. Poll `GET /jobs/{id}` every 2s: pass = status goes pending/queued -> processing -> completed, progress monotonic non-decreasing, ends 100. Evidence: poll log, Celery worker log lines for the job.
3. On completion the UI auto-navigates to Results. Pass without manual reload. Time budget: record elapsed seconds (set a ceiling, e.g. 10 min for a 2s clip on CPU; fail and report if exceeded).
4. Cancel: start another job, click Cancel; pass = `POST /jobs/{id}/cancel` 204, status becomes cancelled, credits refunded (note actual), worker stops.
5. History: open History page; pass = the job appears (`[data-testid=history-row]`) with status completed.

### M6 View result (before/after)
1. Results page: pass = shows "Done · in_480p.mp4 processed", Original and upscaled previews both render (no broken image/video), comparison slider/toggle moves. Evidence: screenshot of both states.
2. `GET /jobs/{id}/links` (or `/file`) returns 200; result plays in the browser `<video>`.
3. Quality: extract frame 1 of input and output (`ffmpeg -i X -frames:v 1 f.png`); upscale input frame to output size with bicubic and compute `ffmpeg -i out.png -i ref.png -lavfi ssim -f null -` (and psnr). Record the numbers (no pass threshold unless Thien sets one); output must not be identical to a plain bicubic resize (differs, SSIM < 1.0). Evidence: before/after frames + scores.

### M7 Download and verify
1. Click "Download Result". Pass: file saved as `in_480p_upscaled.mp4`, size > 0. Evidence: `ls -l`.
2. API: `curl -s -o /tmp/qa/out.mp4 -D - -H "Authorization: Bearer $T" localhost:5001/jobs/{id}/download`. Pass: 200, `Content-Type: video/mp4`.
3. `ffprobe -v error -select_streams v:0 -show_entries stream=width,height,codec_name,duration -of csv=p=0 /tmp/qa/out.mp4`.
   Pass: 2x gives 1920x1080 (matches utils.get_target_resolution; if aspect ratio differs, record the exact expected value from the code); 4x gives 3840x2160 where the plan allows it. codec h264 (or as configured), duration within 0.1s of the input (2.0s). Evidence: ffprobe output for input and output.
4. Playback: `ffmpeg -v error -i out.mp4 -f null -` prints no errors.
5. Not-ready download: `GET /jobs/{id}/download` while processing returns 400 `job_not_completed`.
6. Access control: download with another user's token or no token returns 401/403/404, not the file.

## Negative checks
N1. Register weak password `password` (no uppercase/digit): UI shows a readable error, no account; API 422. Also 7 chars `Ab1defg`: rejected.
N2. Register duplicate email, then duplicate username (case-different): 409 `email_taken` / `username_taken`, UI message readable.
N3. Register bad email `abc` and username with disallowed chars/length 2: rejected, no 500.
N4. Sign in wrong password: 401 `invalid_credentials`, UI error "Invalid username or password"; unknown user gives the identical message. Evidence: both responses.
N5. Sign in with empty fields: form blocks or shows error, no crash.
N6. Rate limit: 10+ rapid wrong logins from the same IP: eventually 429 (check `rate_limit_auth_per_minute` value) and later normal login still works after the window. Report actual threshold.
N7. Unsupported file: choose `/tmp/qa/notes.txt` and `/tmp/qa/tool.exe` in the upload; pass = UI rejects or API `400 unsupported_format`, no job created, no wallet change.
N8. Wrong extension content: `/tmp/qa/fake.mp4` (text renamed). Pass: job ends `failed` with a clear `error_message` (Processing page shows "Error"), worker not stuck, credits refunded or not charged (record actual). Fail if it hangs in processing.
N9. Invalid scale via API: `scale=8` for video gives 400 `invalid_scale`; `scale=5` same.
N10. Guest: not signed in, `scale=4` in UI shows toast "Sign in required for 4K and 8K upscaling"; API guest `scale=4` is rejected (403 login_required or plan error). Guest 2x succeeds and returns `access_token`; download requires `X-Job-Token`.
N11. Insufficient credits: drain the wallet (or use an account with 0), start a job; pass = Export disabled in UI, API 402 `insufficient_credits`.
N12. Expired/garbage token: `Authorization: Bearer abc` on `/jobs` list returns 401, UI sends user to sign in.
N13. Oversized file (above `max_file_size_mb`, may need a lowered setting): 413 `file_too_large`. Mark as needs-config.
N14. Refresh the browser mid-processing: Processing/History still shows the job and reaches Results (or can be reopened from History).

## Reporting
For each id record PASS / FAIL / BLOCKED, evidence path, and any deviation. Do not mark pass without the evidence. Failures go back to the owner agent with this id and the raw output.
