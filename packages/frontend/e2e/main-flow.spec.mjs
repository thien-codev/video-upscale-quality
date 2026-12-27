// Main-flow end-to-end run (M1-M7 + key negatives) against the real stack.
// Plain node script: no @playwright/test dependency.
//   NODE_PATH=/usr/local/lib/node_modules_global node e2e/main-flow.spec.mjs
// Env: API, WEB, QA_DIR, EVIDENCE_DIR, PY (python with backend deps), BACKEND_DIR.
// Optional REC_DIR: record one video per browser context into that directory, with a PASS/FAIL caption bar.
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const API = process.env.API || 'http://localhost:5001/api/v1';
const WEB = process.env.WEB || 'http://127.0.0.1:5173';
const QA = process.env.QA_DIR || '/tmp/qa';
const EV = process.env.EVIDENCE_DIR || '/mnt/project-files/main-flow-evidence';
const PY = process.env.PY || '/tmp/venv/bin/python';
const BACKEND = process.env.BACKEND_DIR || path.resolve(import.meta.dirname, '../../backend');
const DB_URL = process.env.DATABASE_URL || 'sqlite:////tmp/run/app.db';
const WORKER_LOG = process.env.WORKER_LOG || '/tmp/run/worker.log';
const REC_DIR = process.env.REC_DIR || '';
const JOB_TIMEOUT_MS = 10 * 60 * 1000;

const RUN = Date.now().toString(36).slice(-6);
const USER = { username: `qa_${RUN}`, email: `qa_${RUN}@example.com`, password: 'Passw0rdQA' };
const IN_MP4 = path.join(QA, 'in_480p.mp4');
const SLOW_MP4 = path.join(QA, 'slow_480p.mp4'); // 30s clip so progress/cancel can be observed

fs.mkdirSync(EV, { recursive: true });
fs.mkdirSync(path.join(EV, 'shots'), { recursive: true });
const logLines = [];
const results = {};
let shotN = 0;
const LOG_FILE = path.join(EV, 'test-log.txt');
const log = (m) => { const l = `[${new Date().toISOString().slice(11, 19)}] ${m}`; console.log(l); logLines.push(l); fs.appendFileSync(LOG_FILE, l + '\n'); };
// Caption bar for recorded videos: the latest PASS/FAIL line is drawn on every open page
const livePages = new Set();
let lastCaption = '';
const captionScript = () => {
  const draw = () => {
    const text = sessionStorage.getItem('__qa_cap');
    let bar = document.getElementById('__qa_cap');
    if (!text) { bar?.remove(); return; }
    if (!bar) {
      bar = document.createElement('div');
      bar.id = '__qa_cap';
      bar.setAttribute('aria-hidden', 'true');
      bar.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;padding:8px 14px;font:600 14px monospace;color:#fff;pointer-events:none;';
      (document.body || document.documentElement).appendChild(bar);
    }
    const [flag, ...rest] = text.split('|');
    bar.style.background = flag === 'PASS' ? '#1e7a3c' : '#b3261e';
    bar.textContent = rest.join('|');
  };
  document.addEventListener('DOMContentLoaded', draw);
  setInterval(draw, 500);
};
const caption = (ok, text) => {
  if (!REC_DIR) return;
  lastCaption = `${ok ? 'PASS' : 'FAIL'}|${ok ? 'PASS' : 'FAIL'} ${text}`.slice(0, 160);
  for (const p of livePages) p.evaluate((c) => sessionStorage.setItem('__qa_cap', c), lastCaption).catch(() => {});
};
const record = (id, ok, note = '') => { results[id] = { ok, note }; log(`${ok ? 'PASS' : 'FAIL'} ${id} ${note}`); caption(ok, `${id} ${note}`); };
const check = (id, cond, note = '') => record(id, !!cond, note);

// --- auth rate-limit pacing (backend: rate_limit_auth_per_minute per IP) ---
const authHits = [];
async function authBudget() {
  for (;;) {
    const now = Date.now();
    while (authHits.length && now - authHits[0] > 61000) authHits.shift();
    if (authHits.length < 8) break;
    await new Promise((r) => setTimeout(r, 1000));
  }
  authHits.push(Date.now());
}

async function api(method, url, { token, json, form, headers = {} } = {}) {
  if (url.startsWith('/auth/') && !url.endsWith('/me') && !url.endsWith('/logout')) await authBudget();
  const h = { ...headers };
  if (token) h.Authorization = `Bearer ${token}`;
  let body;
  if (json) { h['Content-Type'] = 'application/json'; body = JSON.stringify(json); }
  if (form) body = form;
  const res = await fetch(API + url, { method, headers: h, body });
  const text = await res.text();
  let data; try { data = JSON.parse(text); } catch { data = text; }
  return { status: res.status, data, headers: res.headers };
}
const errCode = (r) => r.data?.error?.code ?? r.data?.detail?.error?.code ?? r.data?.detail?.code ?? r.data?.code;
const fileForm = async (file, fields = {}, name) => {
  const f = new FormData();
  f.append('file', new Blob([fs.readFileSync(file)]), name || path.basename(file));
  for (const [k, v] of Object.entries(fields)) f.append(k, String(v));
  return f;
};
const wallet = async (t) => (await api('GET', '/jobs/credits/wallet', { token: t })).data.total_credits ?? (await api('GET', '/jobs/credits/wallet', { token: t })).data.balance;

const ffprobe = (file) => execFileSync('ffprobe', ['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,codec_name,duration', '-of', 'csv=p=0', file]).toString().trim();

function setPlan(username, plan) {
  const code = `
import os, sys, uuid
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from src.models import User, Subscription
e = create_engine(os.environ['DATABASE_URL'])
with Session(e) as s:
    u = s.query(User).filter(User.username == sys.argv[1]).one()
    sub = s.query(Subscription).filter(Subscription.user_id == u.id).first()
    now = datetime.utcnow()
    if sub is None:
        sub = Subscription(user_id=u.id, plan_id=sys.argv[2], status='active', billing_cycle='monthly',
                           current_period_start=now, current_period_end=now + timedelta(days=30))
        s.add(sub)
    else:
        sub.plan_id = sys.argv[2]; sub.status = 'active'; sub.current_period_end = now + timedelta(days=30)
    s.commit(); print('plan set', sys.argv[1], sys.argv[2])
`;
  log(execFileSync(PY, ['-c', code, username, plan], { cwd: BACKEND, env: { ...process.env, PYTHONPATH: BACKEND, DATABASE_URL: DB_URL } }).toString().trim());
}

function setCredits(username, amount) {
  execFileSync(PY, ['-I', '-c', `
import os, sys
from sqlalchemy import create_engine, text
e = create_engine(os.environ['DATABASE_URL'])
with e.begin() as c:
    c.execute(text("UPDATE credit_wallets SET subscription_credits=:a, purchased_credits=0 WHERE user_id IN (SELECT id FROM users WHERE username=:u)"), {'a': float(sys.argv[2]), 'u': sys.argv[1]})
`, username, String(amount)], { cwd: BACKEND, env: { ...process.env, PYTHONPATH: BACKEND, DATABASE_URL: DB_URL } });
  log(`test fixture: set ${username} credits to ${amount}`);
}

if (REC_DIR) fs.mkdirSync(REC_DIR, { recursive: true });
const browser = await chromium.launch();
const consoleErrors = [];
async function newCtx(opts = {}, label = 'neg') {
  const rec = REC_DIR ? { recordVideo: { dir: REC_DIR, size: { width: 1280, height: 800 } } } : {};
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1, acceptDownloads: true, ...rec, ...opts });
  if (REC_DIR) await ctx.addInitScript(captionScript);
  const page = await ctx.newPage();
  if (REC_DIR) {
    livePages.add(page);
    page.on('close', () => livePages.delete(page));
    if (lastCaption) page.evaluate((c) => sessionStorage.setItem('__qa_cap', c), lastCaption).catch(() => {});
  }
  page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(`[${label}] ${m.text()}`); });
  page.on('pageerror', (e) => consoleErrors.push(`[${label}] pageerror: ${e.message}`));
  return { ctx, page };
}
async function shot(page, name) {
  shotN += 1;
  const f = path.join(EV, 'shots', `${String(shotN).padStart(2, '0')}-${name}.png`);
  await page.screenshot({ path: f });
  log(`screenshot ${f}`);
  return f;
}
const visible = async (loc, timeout = 8000) => { try { await loc.first().waitFor({ state: 'visible', timeout }); return true; } catch { return false; } };

async function uiSubmitAuth(page, label) {
  await authBudget();
  await page.getByRole('main').getByRole('button', { name: label, exact: true }).click();
}
async function openSignIn(page) {
  await page.goto(WEB);
  await page.getByRole('button', { name: 'Sign in', exact: true }).first().click();
}
let registerHasUsernameField = null;
async function uiRegister(page, u) {
  await openSignIn(page);
  await page.getByRole('button', { name: 'Create an account' }).click();
  // The register form has no username field: the app derives it from the email local part.
  registerHasUsernameField = (await page.locator('input[name=username]').count()) > 0;
  await page.locator('input[name=email]').fill(u.email);
  await page.locator('input[name=password]').fill(u.password);
}

async function pollJob(token, id, onTick) {
  const t0 = Date.now(); const seen = []; let last = -1; let monotonic = true; let job;
  while (Date.now() - t0 < JOB_TIMEOUT_MS) {
    job = (await api('GET', `/jobs/${id}`, { token })).data;
    seen.push(`${((Date.now() - t0) / 1000).toFixed(0)}s ${job.status} ${job.progress_percentage}`);
    if (job.progress_percentage < last) monotonic = false;
    last = job.progress_percentage;
    if (onTick) await onTick(job);
    if (['completed', 'failed', 'cancelled'].includes(job.status)) break;
    await new Promise((r) => setTimeout(r, 2000));
  }
  return { job, seen, monotonic, secs: (Date.now() - t0) / 1000 };
}

let exitCode = 0;
try {
  // ===== source media info =====
  const srcInfo = ffprobe(IN_MP4);
  fs.writeFileSync(path.join(EV, 'ffprobe-source.txt'), `${srcInfo}\n`);
  log(`source: ${srcInfo}`);

  // ===== M1 sign-up via UI =====
  const { ctx, page } = await newCtx({}, 'happy-path');
  await uiRegister(page, USER);
  await shot(page, 'm1-register-form');
  await uiSubmitAuth(page, 'Create account');
  const signedUp = await visible(page.getByRole('button', { name: 'Sign out' }), 15000);
  await shot(page, 'm1-after-signup');
  check('M1.1 ui sign-up', signedUp && !(await page.locator('[role=alert]').count()), 'header shows Sign out');
  const token1 = await page.evaluate(() => localStorage.getItem('token'));
  check('M1.1b token stored', !!token1);
  const me = await api('GET', '/auth/me', { token: token1 });
  check('M1.3 /auth/me', me.status === 200 && me.data.username === USER.username && me.data.email === USER.email, `${me.status}`);
  const w0 = await api('GET', '/jobs/credits/wallet', { token: token1 });
  log(`wallet ${JSON.stringify(w0.data)}`);
  check('M1.3 wallet 30', w0.status === 200 && (w0.data.total_credits === 30 || w0.data.balance === 30), JSON.stringify(w0.data));
  const apiUser = { username: `qa_api_${RUN}`, email: `qa_api_${RUN}@example.com`, password: USER.password };
  const reg = await api('POST', '/auth/register', { json: apiUser });
  check('M1.2 api register 201', reg.status === 201 && !!reg.data.access_token, `${reg.status}`);
  await page.reload();
  check('M1.4 reload stays signed in', await visible(page.getByRole('button', { name: 'Sign out' }), 10000));

  // ===== M3 upload =====
  await page.setInputFiles('input[type=file][accept="video/*"]', IN_MP4);
  await page.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  await page.getByText('Ready', { exact: false }).first().waitFor({ timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(500);
  const bodyTxt = await page.locator('body').innerText();
  const scales = await page.locator('button', { hasText: /^[2-8]x$/ }).allInnerTexts();
  await shot(page, 'm3-uploaded');
  const vidOk = await page.evaluate(() => { const v = document.querySelector('video'); return !!v && v.readyState >= 1; });
  check('M3.1 uploaded page', bodyTxt.includes('in_480p.mp4') && bodyTxt.includes('Ready') && scales.join() === '2x,3x,4x' && vidOk, `scales=${scales} video=${vidOk}`);
  await page.setInputFiles('[data-testid=add-more-input]', IN_MP4);
  await page.waitForTimeout(500);
  const exportTxt = await page.locator('button', { hasText: /Export/ }).first().innerText();
  const filesTxt = await page.getByText(/Files\s*·\s*\d+/).first().innerText();
  await shot(page, 'm3-two-files');
  check('M3.2 add more -> 2 files + Export all', /Files\s*·\s*2/.test(filesTxt) && /Export all \(2 files\)/.test(exportTxt), `${filesTxt} | ${exportTxt}`);

  // fresh single-file state for the main run
  setCredits(USER.username, 300); // fixture: the 12s progress clip costs more than the 30 welcome credits
  await page.goto(WEB);
  await page.setInputFiles('input[type=file][accept="video/*"]', IN_MP4);
  await page.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });

  // ===== M4 start 2x =====
  const walletBefore = (await api('GET', '/jobs/credits/wallet', { token: token1 })).data;
  const est = await api('POST', '/jobs/credits/estimate', { token: token1, form: (() => { const f = new FormData(); f.append('file_size_mb', '0.1'); f.append('scale', '2'); f.append('file_type', 'video'); return f; })() });
  log(`estimate ${est.status} ${JSON.stringify(est.data)}`);
  await page.locator('button', { hasText: /^2x$/ }).click();
  const jobReq = page.waitForResponse((r) => r.url().endsWith('/jobs') && r.request().method() === 'POST', { timeout: 60000 });
  await page.locator('button', { hasText: /^Export/ }).first().click();
  const jr = await jobReq;
  const jobBody = await jr.json().catch(() => ({}));
  const jobId = jobBody.id;
  check('M4.1 POST /jobs 200 + id', jr.status() === 200 && !!jobId, `${jr.status()} id=${jobId}`);
  await page.getByText('Enhancing your file').waitFor({ timeout: 15000 }).catch(() => {});
  await shot(page, 'm4-processing-start');
  const walletAfter = (await api('GET', '/jobs/credits/wallet', { token: token1 })).data;
  log(`wallet before ${JSON.stringify(walletBefore)} after ${JSON.stringify(walletAfter)}`);
  check('M4.3 wallet decreased', (walletAfter.total_credits ?? walletAfter.balance) < (walletBefore.total_credits ?? walletBefore.balance), `${walletBefore.total_credits} -> ${walletAfter.total_credits}`);

  // ===== M5 (main job) API poll =====
  const poll = await pollJob(token1, jobId);
  fs.writeFileSync(path.join(EV, 'm5-poll-log-2s-clip.txt'), poll.seen.join('\n') + '\n');
  log(`job final ${poll.job.status} in ${poll.secs}s`);
  check('M5.2a 2s clip: completed, 100%', poll.job.status === 'completed' && poll.job.progress_percentage === 100, `${poll.job.status} ${poll.job.progress_percentage} err=${poll.job.error_message}`);
  check('M5.3 elapsed under ceiling', poll.secs < JOB_TIMEOUT_MS / 1000, `${poll.secs.toFixed(0)}s`);
  // UI auto-navigates to results
  const doneUi = await visible(page.getByText(/Done\s*·/), 30000);
  await page.waitForTimeout(1500);
  await shot(page, 'm6-results-slider');
  check('M5.3b UI auto-navigates to Results', doneUi);

  // ===== M6 results =====
  const resTxt = await page.locator('body').innerText();
  check('M6.1 "Done · in_480p.mp4 processed"', /Done\s*·\s*in_480p\.mp4 processed/.test(resTxt));
  const media = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('img,video').forEach((e) => {
      if (e.tagName === 'IMG') out.push({ tag: 'img', alt: e.alt, ok: e.complete && e.naturalWidth > 0, src: e.src.slice(0, 40) });
      else out.push({ tag: 'video', ok: e.readyState >= 1, src: e.src.slice(0, 40) });
    });
    return out;
  });
  log(`results media: ${JSON.stringify(media)}`);
  const hasVideoEls = media.filter((m) => m.tag === 'video' && m.ok).length;
  const brokenImgs = media.filter((m) => m.tag === 'img' && m.alt && !m.ok).length;
  check('M6.1b results previews render (video elements, no broken img)', hasVideoEls >= 1 && brokenImgs === 0, `videos ok=${hasVideoEls} broken imgs=${brokenImgs}`);
  const sbs = page.getByRole('button', { name: 'Side by side' });
  if (await sbs.count()) { await sbs.click(); await page.waitForTimeout(600); await shot(page, 'm6-results-side-by-side'); }
  const resultsLabel = await page.locator('.results-toolbar').innerText().catch(() => '');
  log(`results toolbar: ${resultsLabel.replace(/\s+/g, ' ')}`);
  check('M6.1c toolbar shows real dimensions (not hardcoded 8192x6144)', !/8192×6144/.test(resultsLabel), resultsLabel.replace(/\s+/g, ' '));

  const links = await api('GET', `/jobs/${jobId}/links`, { token: token1 });
  check('M6.2 /links 200', links.status === 200, `${links.status}`);

  // ===== M7 download =====
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), page.getByRole('button', { name: 'Download', exact: true }).click()]);
  const outUi = path.join(EV, dl.suggestedFilename());
  await dl.saveAs(outUi);
  const sz = fs.statSync(outUi).size;
  check('M7.1 UI download in_480p_upscaled.mp4 > 0', dl.suggestedFilename() === 'in_480p_upscaled.mp4' && sz > 0, `${dl.suggestedFilename()} ${sz}B`);
  const outApi = path.join(EV, 'out_api_2x.mp4');
  const dRes = await fetch(`${API}/jobs/${jobId}/download`, { headers: { Authorization: `Bearer ${token1}` } });
  fs.writeFileSync(outApi, Buffer.from(await dRes.arrayBuffer()));
  check('M7.2 API download 200 video/mp4', dRes.status === 200 && /video\/mp4/.test(dRes.headers.get('content-type') || ''), `${dRes.status} ${dRes.headers.get('content-type')}`);
  const outInfo = ffprobe(outUi);
  fs.writeFileSync(path.join(EV, 'ffprobe-output-2x.txt'), `${outInfo}\n`);
  const [codec, ow, oh, dur] = outInfo.split(',');
  const [, sw, sh, sdur] = ffprobe(IN_MP4).split(',');
  log(`output: ${outInfo}`);
  check('M7.3 2x -> true 2x of the 854x480 source (1708x960) h264, duration ~2.0s', codec === 'h264' && +ow === 1708 && +oh === 960 && Math.abs(+dur - 2.0) <= 0.1, outInfo);
  let playErr = '';
  try { execFileSync('ffmpeg', ['-v', 'error', '-i', outUi, '-f', 'null', '-'], { stdio: ['ignore', 'pipe', 'pipe'] }); } catch (e) { playErr = String(e.stderr || e); }
  check('M7.4 ffmpeg decodes with no errors', playErr === '', playErr.slice(0, 200));
  const other = await api('POST', '/auth/register', { json: { username: `qa_o_${RUN}`, email: `qa_o_${RUN}@example.com`, password: USER.password } });
  const dOther = await fetch(`${API}/jobs/${jobId}/download`, { headers: { Authorization: `Bearer ${other.data.access_token}` } });
  const dNone = await fetch(`${API}/jobs/${jobId}/download`);
  check('M7.6 access control', [401, 403, 404].includes(dOther.status) && [401, 403, 404].includes(dNone.status), `other=${dOther.status} none=${dNone.status}`);

  // before/after frame + quality
  const fr = (f, o, vf) => execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', f, ...(vf ? ['-vf', vf] : []), '-frames:v', '1', o]);
  fr(IN_MP4, path.join(EV, 'before_frame.png'));
  fr(outUi, path.join(EV, 'after_frame.png'));
  fr(IN_MP4, path.join(EV, 'ref_bicubic.png'), `scale=${ow}:${oh}:flags=bicubic`);
  const q = (m) => execFileSync('ffmpeg', ['-i', path.join(EV, 'after_frame.png'), '-i', path.join(EV, 'ref_bicubic.png'), '-lavfi', m, '-f', 'null', '-'], { stdio: ['ignore', 'pipe', 'pipe'] });
  let qual = '';
  for (const m of ['ssim', 'psnr']) { const r = require('node:child_process').spawnSync('ffmpeg', ['-i', path.join(EV, 'after_frame.png'), '-i', path.join(EV, 'ref_bicubic.png'), '-lavfi', m, '-f', 'null', '-'], { encoding: 'utf8' }); qual += (r.stderr.split('\n').filter((l) => /SSIM|PSNR/.test(l)).pop() || '') + '\n'; }
  void q;
  fs.writeFileSync(path.join(EV, 'quality-scores.txt'), qual);
  log(`quality vs bicubic: ${qual.trim().replace(/\n/g, ' | ')}`);
  const ssim = parseFloat((qual.match(/All:([\d.]+)/) || [])[1]);
  check('M6.3 output differs from bicubic (SSIM<1)', ssim < 1, `ssim=${ssim}`);

  // ===== Wallet history / history page (M5.5) =====
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await visible(page.locator('[data-testid=history-row]'));
  const rowTxt = await page.locator('[data-testid=history-row]').first().innerText().catch(() => '');
  await shot(page, 'm5-history');
  check('M5.5 history row completed', /completed/i.test(rowTxt) && /in_480p/.test(rowTxt), rowTxt.replace(/\s+/g, ' '));

  // ===== M5.1-M5.3 progress on the 30s clip (UI + API poll) =====
  await page.goto(WEB);
  await page.setInputFiles('input[type=file][accept="video/*"]', SLOW_MP4);
  await page.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  await page.locator('button', { hasText: /^2x$/ }).click();
  const sReq = page.waitForResponse((r) => r.url().endsWith('/jobs') && r.request().method() === 'POST');
  await page.locator('button', { hasText: /^Export/ }).first().click();
  const slowId = (await (await sReq).json()).id;
  let etaSeen = false; let cancelSeen = false; let midShots = 0; const pctSeen = [];
  const poll2 = await pollJob(token1, slowId, async () => {
    const txt = await page.locator('body').innerText().catch(() => '');
    const m = txt.match(/Progress:\s*(\d+)%/);
    if (m) { pctSeen.push(+m[1]); }
    if (await page.locator('[data-testid=eta]').count()) etaSeen = true;
    if (await page.locator('[data-testid=cancel-job]').count()) cancelSeen = true;
    if (m && +m[1] > 0 && +m[1] < 100 && midShots < 2) { midShots += 1; await shot(page, `m5-processing-${m[1]}pct`); }
  });
  fs.writeFileSync(path.join(EV, 'm5-poll-log.txt'), poll2.seen.join('\n') + '\n');
  log(`slow job ${poll2.job.status} in ${poll2.secs}s; ui pcts ${pctSeen.join(',')}`);
  const risingUi = pctSeen.length >= 2 && pctSeen.some((x) => x > 0 && x < 100) && pctSeen.every((x, i) => i === 0 || x >= pctSeen[i - 1]);
  check('M5.1 percent rises in UI, ETA + cancel visible', risingUi && etaSeen && cancelSeen, `eta=${etaSeen} cancel=${cancelSeen} pcts=${pctSeen.join(',')}`);
  check('M5.2 status ends completed, monotonic, 100', poll2.job.status === 'completed' && poll2.monotonic && poll2.job.progress_percentage === 100, `${poll2.job.status} ${poll2.job.progress_percentage} mono=${poll2.monotonic} err=${poll2.job.error_message}`);
  check('M5.3 UI auto-navigates to Results on completion', await visible(page.getByText(/Done\s*·/), 30000));
  fs.writeFileSync(path.join(EV, 'worker-log-excerpt.txt'), execFileSync('bash', ['-c', `grep -E "${slowId}|${jobId}" ${WORKER_LOG} | tail -20 || true`]).toString());

  // ===== M5.4 cancel (UI) =====
  await page.goto(WEB);
  await page.setInputFiles('input[type=file][accept="video/*"]', SLOW_MP4);
  await page.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  const wCancel0 = (await api('GET', '/jobs/credits/wallet', { token: token1 })).data.total_credits;
  await page.locator('button', { hasText: /^2x$/ }).click();
  const cReq = page.waitForResponse((r) => r.url().endsWith('/jobs') && r.request().method() === 'POST');
  await page.locator('button', { hasText: /^Export/ }).first().click();
  const cJob = (await (await cReq).json()).id;
  await page.locator('[data-testid=cancel-job]').waitFor({ timeout: 15000 });
  const cancelResp = page.waitForResponse((r) => /\/jobs\/.+\/cancel/.test(r.url()));
  await page.locator('[data-testid=cancel-job]').click();
  const cr = await cancelResp;
  await page.waitForTimeout(1500);
  await shot(page, 'm5-after-cancel');
  const cj = (await api('GET', `/jobs/${cJob}`, { token: token1 })).data;
  const wCancel1 = (await api('GET', '/jobs/credits/wallet', { token: token1 })).data.total_credits;
  check('M5.4 cancel 204 + cancelled + refund', cr.status() === 204 && cj.status === 'cancelled' && wCancel1 === wCancel0, `${cr.status()} ${cj.status} wallet ${wCancel0}->${wCancel1}`);

  // ===== M4.4/M4.5 API job + idempotency =====
  const idemKey = `k-${RUN}`;
  const wI0 = (await api('GET', '/jobs/credits/wallet', { token: token1 })).data.total_credits;
  const j1 = await api('POST', '/jobs', { token: token1, form: await fileForm(SLOW_MP4, { scale: 2, output_format: 'mp4' }), headers: { 'Idempotency-Key': idemKey } });
  const j2 = await api('POST', '/jobs', { token: token1, form: await fileForm(SLOW_MP4, { scale: 2, output_format: 'mp4' }), headers: { 'Idempotency-Key': idemKey } });
  const wI1 = (await api('GET', '/jobs/credits/wallet', { token: token1 })).data.total_credits;
  check('M4.4/5 API job + idempotency', j1.status === 200 && j2.status === 200 && j1.data.id === j2.data.id, `ids ${j1.data.id}/${j2.data.id} wallet ${wI0}->${wI1}`);
  const chargedOnce = Math.abs((wI0 - wI1) - j1.data.credits_reserved) < 0.01;
  check('M4.5 charged once (wallet delta == one job reservation)', chargedOnce, `two identical requests charged ${wI0 - wI1}; credits_reserved on the job ${j1.data.credits_reserved}`);
  // not-ready download
  const nr = await api('GET', `/jobs/${j1.data.id}/download`, { token: token1 });
  log(`not-ready download: ${nr.status} ${JSON.stringify(nr.data).slice(0, 120)}`);
  check('M7.5 not-ready download 400 job_not_completed', nr.status === 400 && errCode(nr) === 'job_not_completed', `${nr.status} ${errCode(nr)}`);

  // free plan runs one job at a time: let the idempotency job finish first
  await pollJob(token1, j1.data.id);
  // ===== N14 reload mid-processing =====
  await page.goto(WEB);
  await page.setInputFiles('input[type=file][accept="video/*"]', SLOW_MP4);
  await page.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  await page.locator('button', { hasText: /^2x$/ }).click();
  const rReq = page.waitForResponse((r) => r.url().endsWith('/jobs') && r.request().method() === 'POST');
  await page.locator('button', { hasText: /^Export/ }).first().click();
  const rJob = (await (await rReq).json()).id;
  await page.getByText('Enhancing your file').waitFor();
  await page.reload();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await visible(page.locator('[data-testid=history-row]'));
  const rows = await page.locator('[data-testid=history-row]').allInnerTexts();
  await shot(page, 'n14-history-after-reload');
  const rPoll = await pollJob(token1, rJob);
  check('N14 reload mid-processing: job in History and completes', rows.length >= 1 && rPoll.job.status === 'completed', `rows=${rows.length} final=${rPoll.job.status}`);
  await ctx.close();

  // ===== M2 sign-out / sign-in =====
  const s2 = await newCtx();
  const p2 = s2.page;
  await openSignIn(p2);
  await p2.locator('input[name=identifier]').fill(USER.username);
  await p2.locator('input[name=password]').fill(USER.password);
  await uiSubmitAuth(p2, 'Sign in');
  await visible(p2.getByRole('button', { name: 'Sign out' }), 15000);
  const sess = await p2.evaluate(() => ({ token: localStorage.getItem('token'), refresh: localStorage.getItem('refresh_token') }));
  check('M2.0 UI sign-in stores access + refresh token', !!sess.token && !!sess.refresh);
  // Session renewal: an expired access token must not sign the user out while the refresh token is valid.
  await p2.evaluate(() => localStorage.setItem('token', 'expired.invalid.token'));
  await p2.reload();
  const renewed = await visible(p2.getByRole('button', { name: 'Sign out' }), 15000);
  await p2.waitForFunction(() => localStorage.getItem('token') !== 'expired.invalid.token', null, { timeout: 15000 }).catch(() => {});
  const newTok = await p2.evaluate(() => localStorage.getItem('token'));
  check('M2.4 expired access token is renewed via refresh token (stays signed in)', renewed && newTok !== 'expired.invalid.token', `renewed=${renewed}`);
  await shot(p2, 'm2-session-renewed');
  const refreshBefore = await p2.evaluate(() => localStorage.getItem('refresh_token'));
  await p2.getByRole('button', { name: 'Sign out' }).click();
  await visible(p2.getByRole('button', { name: 'Sign in', exact: true })); // sign-out lands on a clean home
  await shot(p2, 'm2-after-signout');
  await p2.reload();
  const signedOut = await visible(p2.getByRole('button', { name: 'Sign in', exact: true }), 10000) && !(await p2.getByRole('button', { name: 'Sign out' }).count());
  const tokenGone = (await p2.evaluate(() => localStorage.getItem('token'))) === null && (await p2.evaluate(() => localStorage.getItem('refresh_token'))) === null;
  check('M2.1 sign out, reload stays signed out, tokens cleared', signedOut && tokenGone);
  const revoked = await api('POST', '/auth/refresh', { json: { refresh_token: refreshBefore } });
  check('M2.1c sign out revokes the refresh token server-side', revoked.status === 401, `refresh with old token -> ${revoked.status}`);
  const meOld = await api('GET', '/auth/me', { token: token1 });
  log(`/auth/me with a pre-logout access token -> ${meOld.status} (access tokens are stateless JWTs, valid until they expire in jwt_access_minutes=15)`);

  for (const ident of [USER.username, USER.email, USER.username.toUpperCase()]) {
    await openSignIn(p2).catch(async () => { await p2.goto(WEB); });
    await p2.locator('input[name=identifier]').fill(ident);
    await p2.locator('input[name=password]').fill(USER.password);
    await uiSubmitAuth(p2, 'Sign in');
    const ok = await visible(p2.getByRole('button', { name: 'Sign out' }), 15000);
    await shot(p2, `m2-signin-${ident.includes('@') ? 'email' : ident === ident.toUpperCase() ? 'upper' : 'username'}`);
    check(`M2.2 sign in with ${ident}`, ok);
    if (ok) { await p2.getByRole('button', { name: 'Sign out' }).click(); await visible(p2.getByRole('button', { name: 'Sign in', exact: true })); }
  }
  const login = await api('POST', '/auth/login', { json: { username: USER.username, password: USER.password } });
  check('M2.2b POST /auth/login 200', login.status === 200, `${login.status}`);
  const ref = await api('POST', '/auth/refresh', { json: { refresh_token: login.data.refresh_token } });
  log(`refresh ${ref.status} ${JSON.stringify(ref.data).slice(0, 80)}`);
  check('M2.3 /auth/refresh', ref.status === 200 && !!ref.data.access_token, `${ref.status}`);
  const token = login.data.access_token;

  // ===== M4.2 + M7 4x/4K as free then pro =====
  const free4 = await api('POST', '/jobs', { token, form: await fileForm(IN_MP4, { scale: 4, output_format: 'mp4' }) });
  log(`free 4x -> ${free4.status} ${errCode(free4)}`);
  check('M4.2 free 4x rejected with plan_resolution_limit', free4.status === 403 && errCode(free4) === 'plan_resolution_limit', `${free4.status} ${errCode(free4)} ${free4.data?.error?.message || ''}`);
  // UI view of the same rejection
  await p2.goto(WEB);
  await p2.evaluate((t) => localStorage.setItem('token', t), token);
  await p2.reload();
  await p2.setInputFiles('input[type=file][accept="video/*"]', IN_MP4);
  await p2.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  const dialogs = []; p2.on('dialog', async (d) => { dialogs.push(d.message()); await d.dismiss(); });
  await p2.locator('button', { hasText: /^4x$/ }).click();
  await p2.locator('button', { hasText: /^Export/ }).first().click();
  await p2.waitForTimeout(2500);
  await shot(p2, 'm4-free-4x-ui');
  const toastTxt = await p2.locator('[role=status]').allInnerTexts().catch(() => []);
  log(`UI feedback for free 4x: dialogs=${JSON.stringify(dialogs)} toasts=${JSON.stringify(toastTxt)}`);
  check('M4.2b UI shows a clear plan-limit message (not silent)', dialogs.some((d) => /plan|upgrade|4K/i.test(d)) || toastTxt.some((t) => /plan|upgrade|4K/i.test(t)), `dialogs=${dialogs} toasts=${toastTxt}`);

  setPlan(USER.username, 'pro');
  const pro4 = await api('POST', '/jobs', { token, form: await fileForm(IN_MP4, { scale: 4, output_format: 'mp4' }) });
  check('M7.3b pro 4x job accepted', pro4.status === 200, `${pro4.status} ${errCode(pro4)}`);
  if (pro4.status === 200) {
    const p4 = await pollJob(token, pro4.data.id);
    const d4 = await fetch(`${API}/jobs/${pro4.data.id}/download`, { headers: { Authorization: `Bearer ${token}` } });
    const f4 = path.join(EV, 'out_api_4x.mp4');
    fs.writeFileSync(f4, Buffer.from(await d4.arrayBuffer()));
    const i4 = ffprobe(f4);
    fs.writeFileSync(path.join(EV, 'ffprobe-output-4x.txt'), `${i4}\n`);
    check('M7.3c 4x output 3416x1920 (true 4x, within the 4K cap)', p4.job.status === 'completed' && i4.startsWith('h264,3416,1920'), `${p4.job.status} ${i4} (${p4.secs.toFixed(0)}s)`);
  }
  setPlan(USER.username, 'free');
  await s2.ctx.close();

  // ===== Negatives =====
  const n = await newCtx();
  const np = n.page;
  const uiRegAttempt = async (u, expectText) => {
    await uiRegister(np, u);
    await uiSubmitAuth(np, 'Create account');
    await np.waitForTimeout(1200);
    const txt = await np.locator('body').innerText();
    const signedIn = (await np.getByRole('button', { name: 'Sign out' }).count()) > 0;
    return { txt, signedIn };
  };
  // N1
  const n1 = await uiRegAttempt({ username: `qa_w_${RUN}`, email: `qa_w_${RUN}@example.com`, password: 'password' });
  await shot(np, 'n1-weak-password');
  const n1api = await api('POST', '/auth/register', { json: { username: `qa_w2_${RUN}`, email: `qa_w2_${RUN}@example.com`, password: 'password' } });
  const n1b = await api('POST', '/auth/register', { json: { username: `qa_w3_${RUN}`, email: `qa_w3_${RUN}@example.com`, password: 'Ab1defg' } });
  check('N1 weak password rejected (UI msg + API 422)', !n1.signedIn && /uppercase|digit|password/i.test(n1.txt) && n1api.status === 422 && n1b.status === 422, `ui="${(n1.txt.match(/Password must[^\n]*/) || [''])[0]}" api=${n1api.status}/${n1b.status}`);
  // N2
  const dupE = await api('POST', '/auth/register', { json: { username: `qa_d_${RUN}`, email: USER.email, password: USER.password } });
  const dupU = await api('POST', '/auth/register', { json: { username: USER.username.toUpperCase(), email: `qa_d2_${RUN}@example.com`, password: USER.password } });
  const n2 = await uiRegAttempt({ username: `qa_d3_${RUN}`, email: USER.email, password: USER.password });
  await shot(np, 'n2-duplicate-email');
  check('N2 duplicates 409', dupE.status === 409 && errCode(dupE) === 'email_taken' && dupU.status === 409 && errCode(dupU) === 'username_taken' && !n2.signedIn && /already|taken|registered|exists/i.test(n2.txt), `${dupE.status}/${errCode(dupE)} ${dupU.status}/${errCode(dupU)} ui=${(n2.txt.match(/[^\n]*(already|taken)[^\n]*/i) || [''])[0]}`);
  // N3
  const badEmail = await api('POST', '/auth/register', { json: { username: `qa_b_${RUN}`, email: 'abc', password: USER.password } });
  const badUser2 = await api('POST', '/auth/register', { json: { username: 'ab', email: `qa_b2_${RUN}@example.com`, password: USER.password } });
  const badUserChars = await api('POST', '/auth/register', { json: { username: 'bad user!', email: `qa_b3_${RUN}@example.com`, password: USER.password } });
  check('N3 bad email/username no 500', [badEmail, badUser2, badUserChars].every((r) => r.status === 422 || r.status === 400), `${badEmail.status}/${badUser2.status}/${badUserChars.status}`);
  // N4
  await openSignIn(np);
  await np.locator('input[name=identifier]').fill(USER.username);
  await np.locator('input[name=password]').fill('WrongPass1');
  await uiSubmitAuth(np, 'Sign in');
  await np.waitForTimeout(1200);
  const wrongTxt = await np.locator('body').innerText();
  await shot(np, 'n4-wrong-password');
  const wrongApi = await api('POST', '/auth/login', { json: { username: USER.username, password: 'WrongPass1' } });
  const unkApi = await api('POST', '/auth/login', { json: { username: `nobody_${RUN}`, password: 'WrongPass1' } });
  check('N4 wrong password: 401 invalid_credentials, UI msg, unknown identical', wrongApi.status === 401 && errCode(wrongApi) === 'invalid_credentials' && /Invalid username or password/i.test(wrongTxt) && JSON.stringify(wrongApi.data) === JSON.stringify(unkApi.data) && !(await np.getByRole('button', { name: 'Sign out' }).count()), `${wrongApi.status} ${JSON.stringify(wrongApi.data)} | unknown ${unkApi.status} ${JSON.stringify(unkApi.data)}`);
  // N5
  await np.locator('input[name=identifier]').fill('');
  await np.locator('input[name=password]').fill('');
  await uiSubmitAuth(np, 'Sign in');
  await np.waitForTimeout(800);
  const n5txt = await np.locator('body').innerText();
  await shot(np, 'n5-empty-fields');
  check('N5 empty sign-in shows error, no crash', /enter|required|fill|provide|empty/i.test(n5txt) && (await np.locator('input[name=identifier]').count()) === 1, (n5txt.match(/[^\n]*(enter|required|fill|provide)[^\n]*/i) || ['(no message)'])[0]);
  await n.ctx.close();

  // N7/N8 with signed-in user (fresh login via API token injected)
  const u2 = await newCtx();
  const up = u2.page;
  const tkn = (await api('POST', '/auth/login', { json: { username: USER.username, password: USER.password } })).data.access_token;
  await up.goto(WEB);
  await up.evaluate((t) => localStorage.setItem('token', t), tkn);
  await up.reload();
  const wN7a = (await api('GET', '/jobs/credits/wallet', { token: tkn })).data.total_credits;
  const jobsBefore = (await api('GET', '/jobs', { token: tkn })).data;
  const countJobs = (d) => (Array.isArray(d) ? d.length : (d.items || d.jobs || []).length);
  // API-level unsupported
  const txtJob = await api('POST', '/jobs', { token: tkn, form: await fileForm(path.join(QA, 'notes.txt'), { scale: 2, output_format: 'mp4' }) });
  const exeJob = await api('POST', '/jobs', { token: tkn, form: await fileForm(path.join(QA, 'tool.exe'), { scale: 2, output_format: 'mp4' }) });
  // UI-level: the Home input accepts video/* only (browser filter); setInputFiles bypasses it, so see what the app does
  await up.setInputFiles('input[type=file][accept="video/*"]', path.join(QA, 'notes.txt'));
  await up.waitForTimeout(2500);
  const n7ui = await up.locator('body').innerText();
  await shot(up, 'n7-unsupported-file-ui');
  const onUploaded = (await up.locator('[data-testid=add-more-input]').count()) > 0;
  const wN7b = (await api('GET', '/jobs/credits/wallet', { token: tkn })).data.total_credits;
  const jobsAfter = (await api('GET', '/jobs', { token: tkn })).data;
  check('N7 unsupported files: API 400 unsupported_format, no job, no wallet change', txtJob.status === 400 && errCode(txtJob) === 'unsupported_format' && exeJob.status === 400 && errCode(exeJob) === 'unsupported_format' && wN7a === wN7b && countJobs(jobsBefore) === countJobs(jobsAfter), `${txtJob.status}/${errCode(txtJob)} ${exeJob.status}/${errCode(exeJob)} wallet ${wN7a}->${wN7b} jobs ${countJobs(jobsBefore)}->${countJobs(jobsAfter)}`);
  check('N7b UI rejects a non-media file with a clear message, stays on Home', !onUploaded && /Unsupported file/i.test(n7ui), `uploadedPage=${onUploaded}`);

  // N8 fake.mp4
  await up.goto(WEB);
  await up.setInputFiles('input[type=file][accept="video/*"]', path.join(QA, 'fake.mp4'));
  await up.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  await up.locator('button', { hasText: /^2x$/ }).click();
  const w8a = (await api('GET', '/jobs/credits/wallet', { token: tkn })).data.total_credits;
  const f8req = up.waitForResponse((r) => r.url().endsWith('/jobs') && r.request().method() === 'POST');
  const dlg8 = []; up.on('dialog', async (d) => { dlg8.push(d.message()); await d.dismiss(); });
  await up.locator('button', { hasText: /^Export/ }).first().click();
  const f8 = await f8req;
  const f8body = await f8.json().catch(() => ({}));
  log(`fake.mp4 POST /jobs -> ${f8.status()} ${JSON.stringify(f8body).slice(0, 150)}`);
  let f8job = f8body;
  if (f8.status() === 200) {
    const p8 = await pollJob(tkn, f8body.id);
    f8job = p8.job;
    await up.waitForTimeout(2500);
    await shot(up, 'n8-fake-mp4-ui');
    const t8 = await up.locator('body').innerText();
    const w8b = (await api('GET', '/jobs/credits/wallet', { token: tkn })).data.total_credits;
    check('N8 fake.mp4 ends failed with clear error (no traceback), refunded, Error shown in UI', p8.job.status === 'failed' && !!p8.job.error_message && !/Traceback/.test(p8.job.error_message) && w8a === w8b && /Error\s*·/.test(t8) && !/Done\s*·/.test(t8), `ui=${/Error\s*·/.test(t8) && !/Done\s*·/.test(t8) ? 'Error shown on Processing page' : 'NO error state'} status=${p8.job.status} err="${p8.job.error_message}" wallet ${w8a}->${w8b} secs=${p8.secs.toFixed(0)} ui="${t8.replace(/\s+/g, ' ').slice(0, 160)}" dialogs=${dlg8}`);
  } else {
    await up.waitForTimeout(1500);
    await shot(up, 'n8-fake-mp4-ui');
    check('N8 fake.mp4 rejected up front with clear error', f8.status() >= 400 && f8.status() < 500, `${f8.status()} ${JSON.stringify(f8body).slice(0, 150)} dialogs=${dlg8}`);
  }
  await u2.ctx.close();

  // N9
  const sc8 = await api('POST', '/jobs', { token: tkn, form: await fileForm(IN_MP4, { scale: 8, output_format: 'mp4' }) });
  const sc5 = await api('POST', '/jobs', { token: tkn, form: await fileForm(IN_MP4, { scale: 5, output_format: 'mp4' }) });
  check('N9 invalid scale 400 invalid_scale', sc8.status === 400 && errCode(sc8) === 'invalid_scale' && sc5.status === 400 && errCode(sc5) === 'invalid_scale', `${sc8.status}/${errCode(sc8)} ${sc5.status}/${errCode(sc5)}`);

  // N10 guest
  const g = await newCtx();
  const gp = g.page;
  await gp.goto(WEB);
  await gp.setInputFiles('input[type=file][accept="video/*"]', IN_MP4);
  await gp.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  await gp.locator('button', { hasText: /^4x$/ }).click();
  await gp.locator('button', { hasText: /^Export/ }).first().click();
  const toastOk = await visible(gp.getByText('Sign in to use 4x and 8x upscaling'), 5000);
  await shot(gp, 'n10-guest-4x-toast');
  const g4 = await api('POST', '/jobs', { form: await fileForm(IN_MP4, { scale: 4, output_format: 'mp4' }) });
  const g2 = await api('POST', '/jobs', { form: await fileForm(IN_MP4, { scale: 2, output_format: 'mp4' }) });
  const gTok = g2.data.access_token;
  const gNoTok = await fetch(`${API}/jobs/${g2.data.id}/download`);
  check('N10 guest: UI toast, API 4x rejected, 2x ok with access_token', toastOk && [401, 403].includes(g4.status) && g2.status === 200 && !!gTok, `toast=${toastOk} g4=${g4.status}/${errCode(g4)} g2=${g2.status} token=${!!gTok} dl-no-token=${gNoTok.status}`);
  if (gTok) {
    // guest job status/download need X-Job-Token
    const gj2 = await fetch(`${API}/jobs/${g2.data.id}`, { headers: { 'X-Job-Token': gTok } });
    check('N10b guest job readable only with X-Job-Token', gj2.status === 200 && gNoTok.status !== 200, `with token ${gj2.status}, download without ${gNoTok.status}`);
  }
  await g.ctx.close();

  // N11 zero credits
  const z = await api('POST', '/auth/register', { json: { username: `qa_z_${RUN}`, email: `qa_z_${RUN}@example.com`, password: USER.password } });
  const zt = z.data.access_token;
  // drain via DB
  execFileSync(PY, ['-I', '-c', `
import os, sys
from sqlalchemy import create_engine, text
e = create_engine(os.environ['DATABASE_URL'])
with e.begin() as c:
    cols = [r[1] for r in c.execute(text('PRAGMA table_info(credit_wallets)'))]
    print(cols)
    sets = ', '.join(f"{k}=0" for k in cols if k in ('balance','total_credits','credits','free_credits','paid_credits','bonus_credits','welcome_credits','subscription_credits','purchased_credits'))
    c.execute(text(f"UPDATE credit_wallets SET {sets} WHERE user_id IN (SELECT id FROM users WHERE username=:u)"), {'u': sys.argv[1]})
`, `qa_z_${RUN}`], { cwd: BACKEND, env: { ...process.env, PYTHONPATH: BACKEND, DATABASE_URL: DB_URL } });
  const zw = (await api('GET', '/jobs/credits/wallet', { token: zt })).data;
  const zj = await api('POST', '/jobs', { token: zt, form: await fileForm(IN_MP4, { scale: 2, output_format: 'mp4' }) });
  const zc = await newCtx(); const zp = zc.page;
  await zp.goto(WEB); await zp.evaluate((t) => localStorage.setItem('token', t), zt); await zp.reload();
  await zp.setInputFiles('input[type=file][accept="video/*"]', IN_MP4);
  await zp.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
  await zp.waitForTimeout(1500);
  const disabled = await zp.locator('button', { hasText: /^Export/ }).first().isDisabled();
  await shot(zp, 'n11-zero-credits');
  check('N11 zero credits: API 402 insufficient_credits, Export disabled', zj.status === 402 && errCode(zj) === 'insufficient_credits' && disabled, `wallet=${JSON.stringify(zw)} ${zj.status}/${errCode(zj)} disabled=${disabled}`);
  await zc.ctx.close();

  // N12 garbage token
  const gj = await api('GET', '/jobs', { token: 'abc' });
  const gc = await newCtx(); const gcp = gc.page;
  await gcp.goto(WEB); await gcp.evaluate(() => localStorage.setItem('token', 'abc')); await gcp.reload();
  await gcp.waitForTimeout(2500);
  const atSignIn = (await gcp.locator('input[name=identifier]').count()) > 0 || (await gcp.getByRole('button', { name: 'Sign in', exact: true }).count()) > 0;
  const stillAuthed = (await gcp.getByRole('button', { name: 'Sign out' }).count()) > 0;
  await shot(gcp, 'n12-garbage-token');
  check('N12 garbage token: API 401, UI not signed in', gj.status === 401 && atSignIn && !stillAuthed, `api=${gj.status} atSignIn=${atSignIn} stillAuthed=${stillAuthed}`);
  await gc.ctx.close();

  // N13 oversized: needs config
  log('BLOCKED N13 oversized file 413: needs-config (max_file_size_mb is 5000); not exercised');


  // =====================================================================================
  // F-series: frontend fixes (double Export, offline polling, sign-out, usernames, mobile,
  // drop zone, routing, output size, download name). Each flow seeds its own user via the API.
  // =====================================================================================
  const SEED_PNG = path.join(os.tmpdir(), `fe-seed-${RUN}.png`);
  execFileSync('ffmpeg', ['-y', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=0x336699:s=64x48', '-frames:v', '1', SEED_PNG]);
  const seedUser = async (tag) => {
    const u = { username: `qa_${tag}_${RUN}`, email: `qa_${tag}_${RUN}@example.com`, password: USER.password };
    const r = await api('POST', '/auth/register', { json: u });
    return { ...u, token: r.data.access_token, refresh: r.data.refresh_token };
  };
  const authedCtx = async (u, opts = {}, label = 'f') => {
    const c = await newCtx(opts, label);
    await c.page.goto(WEB);
    await c.page.evaluate(([t, r]) => { localStorage.setItem('token', t); if (r) localStorage.setItem('refresh_token', r); }, [u.token, u.refresh]);
    await c.page.reload();
    await visible(c.page.getByRole('button', { name: 'Sign out' }), 15000);
    return c;
  };
  const flow = async (id, fn) => { try { await fn(); } catch (e) { record(id, false, `exception: ${String(e.message || e).split('\n')[0]}`); } };
  const cancelAll = async (u) => {
    const list = (await api('GET', '/jobs', { token: u.token })).data.items || [];
    for (const j of list) if (['pending', 'queued', 'processing'].includes(j.status)) await api('POST', `/jobs/${j.id}/cancel`, { token: u.token });
  };
  const pageErrors = [];

  // F1 double-click Export: one POST /jobs, with an Idempotency-Key, button busy meanwhile
  await flow('F1', async () => {
    const u = await seedUser('f1');
    const c = await authedCtx(u, {}, 'f1'); const pg = c.page;
    const posts = [];
    await pg.route('**/api/v1/jobs', async (route) => {
      const req = route.request();
      if (req.method() === 'POST') { posts.push(req.headers()['idempotency-key'] || null); await new Promise((r) => setTimeout(r, 2500)); }
      await route.continue();
    });
    await pg.setInputFiles('input[type=file][accept="video/*"]', IN_MP4);
    await pg.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
    await pg.locator('button', { hasText: /^2x$/ }).click();
    const exp = pg.getByTestId('export-button');
    await exp.click();
    await exp.click({ force: true, timeout: 1000 }).catch(() => {});
    const busyText = await exp.innerText().catch(() => '');
    const busyDisabled = await exp.isDisabled().catch(() => false);
    await shot(pg, 'f1-export-busy');
    await pg.getByText('Enhancing your file').waitFor({ timeout: 20000 });
    check('F1 double Export: one POST /jobs, Idempotency-Key sent, button disabled+"Uploading" meanwhile', posts.length === 1 && !!posts[0] && busyDisabled && /Uploading/.test(busyText), `posts=${posts.length} key=${posts[0]} disabled=${busyDisabled} text="${busyText}"`);
    await cancelAll(u);
    await c.ctx.close();
  });

  // F2 + F6(cancel) + F3(sign-out while processing): offline polling keeps the page; bottom Cancel cancels
  await flow('F2', async () => {
    const u = await seedUser('f2');
    const c = await authedCtx(u, {}, 'f2'); const pg = c.page;
    await pg.setInputFiles('input[type=file][accept="video/*"]', SLOW_MP4);
    await pg.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
    await pg.locator('button', { hasText: /^2x$/ }).click();
    const created = pg.waitForResponse((r) => r.url().endsWith('/jobs') && r.request().method() === 'POST', { timeout: 60000 });
    await pg.locator('button', { hasText: /^Export/ }).first().click();
    const jobId = (await (await created).json()).id;
    await pg.getByText('Enhancing your file').waitFor({ timeout: 20000 });
    let blocking = true;
    await pg.route(new RegExp(`/api/v1/jobs/${jobId}$`), (route) => (blocking ? route.abort('connectionfailed') : route.continue()));
    const offlineShown = await visible(pg.getByTestId('offline-note'), 20000);
    await shot(pg, 'f2-offline-reconnecting');
    const stillOnProcessing = await pg.getByText('Enhancing your file').isVisible();
    blocking = false;
    const recovered = await pg.getByTestId('offline-note').waitFor({ state: 'hidden', timeout: 40000 }).then(() => true).catch(() => false);
    check('F2 failed polls: offline note, page stays on Processing, resumes and note clears', offlineShown && stillOnProcessing && recovered, `offline=${offlineShown} stayed=${stillOnProcessing} recovered=${recovered}`);
    // bottom Cancel cancels the job on the server
    await pg.getByRole('main').getByRole('button', { name: 'Cancel', exact: true }).click();
    await pg.waitForTimeout(1500);
    const st = (await api('GET', `/jobs/${jobId}`, { token: u.token })).data.status;
    check('F6 bottom Cancel cancels the job', st === 'cancelled', `job status ${st}`);
    await c.ctx.close();
  });

  await flow('F3', async () => {
    const u = await seedUser('f3');
    const c = await authedCtx(u, {}, 'f3'); const pg = c.page;
    const dialogs = []; pg.on('dialog', (d) => { dialogs.push(d.message()); d.dismiss(); });
    await pg.setInputFiles('input[type=file][accept="video/*"]', SLOW_MP4);
    await pg.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
    await pg.locator('button', { hasText: /^2x$/ }).click();
    const created = pg.waitForResponse((r) => r.url().endsWith('/jobs') && r.request().method() === 'POST', { timeout: 60000 });
    await pg.locator('button', { hasText: /^Export/ }).first().click();
    const jobId = (await (await created).json()).id;
    await pg.getByText('Enhancing your file').waitFor({ timeout: 20000 });
    // second tab in the same browser profile
    const tab2 = await c.ctx.newPage();
    await tab2.goto(WEB);
    await visible(tab2.getByRole('button', { name: 'Sign out' }), 10000);
    await pg.getByRole('button', { name: 'Sign out' }).click(); // on the Processing page
    const home = await visible(pg.getByText('Upscale Images & Videos with AI'), 10000);
    await pg.waitForTimeout(4000);
    const body = await pg.locator('body').innerText();
    const store = await pg.evaluate(() => ({ t: localStorage.getItem('token'), r: localStorage.getItem('refresh_token'), g: sessionStorage.getItem('guestJobTokens'), h: location.hash }));
    await shot(pg, 'f3-after-signout-on-processing');
    check('F3 Sign out on Processing: clean home, no error toast, nothing left in storage', home && !/Could not process|session has expired|Failed to get job/.test(body) && !store.t && !store.r && !store.g && store.h === '#/' && !/slow_480p/.test(body), `home=${home} hash=${store.h} store=${JSON.stringify(store)}`);
    const other = await visible(tab2.getByRole('button', { name: 'Sign in', exact: true }), 8000) && (await tab2.getByRole('button', { name: 'Sign out' }).count()) === 0;
    await shot(tab2, 'f3-other-tab-signed-out');
    check('F3 other tab detects sign-out (storage event)', other);
    check('F6 no blocking alert()/confirm() dialogs in the sign-out flow', dialogs.length === 0, dialogs.join('|'));
    await api('POST', `/jobs/${jobId}/cancel`, { token: u.token });
    await c.ctx.close();
  });

  // F4 usernames: same local part on two domains, +tag emails
  await flow('F4', async () => {
    const results4 = [];
    for (const email of [`dupe_${RUN}@one.example.com`, `dupe_${RUN}@two.example.com`, `plus_${RUN}+tag@example.com`]) {
      const c = await newCtx({}, 'f4'); const pg = c.page;
      await openSignIn(pg);
      await pg.getByRole('button', { name: 'Create an account' }).click();
      await pg.locator('input[name=email]').fill(email);
      await pg.locator('input[name=password]').fill(USER.password);
      await uiSubmitAuth(pg, 'Create account');
      const ok = await visible(pg.getByRole('button', { name: 'Sign out' }), 15000);
      const txt = ok ? '' : (await pg.locator('[role=alert]').allInnerTexts()).join(' ');
      if (!ok) await shot(pg, 'f4-register-error');
      results4.push({ email, ok, txt });
      await c.ctx.close();
    }
    check('F4 sign-up works for same local part on two domains and for +tag emails, no raw regex error', results4.every((r) => r.ok && !/pattern|\^\[/.test(r.txt)), JSON.stringify(results4.map((r) => [r.email, r.ok, r.txt])));
  });

  // F5 mobile 390px
  let seededJob = null;
  await flow('F5', async () => {
    const u = await seedUser('f5');
    const sj = await api('POST', '/jobs', { token: u.token, form: await fileForm(SEED_PNG, { scale: 2, output_format: 'png' }, 'a_really_long_holiday_photo_name_for_mobile_layout.png') });
    seededJob = { id: sj.data.id, user: u };
    const c = await authedCtx(u, { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }, 'f5'); const pg = c.page;
    const menu = pg.getByRole('button', { name: 'Menu' });
    const hasMenu = await visible(menu, 5000);
    await shot(pg, 'f5-mobile-home');
    const reached = {};
    for (const name of ['History', 'Pricing', 'Settings']) {
      await menu.click();
      await pg.getByRole('navigation', { name: 'Main' }).getByRole('button', { name, exact: true }).click();
      await pg.waitForTimeout(700);
      reached[name] = await pg.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, h: location.hash }));
      await shot(pg, `f5-mobile-${name.toLowerCase()}`);
    }
    const noOverflow = reached.History.sw <= reached.History.cw && reached.Settings.sw <= reached.Settings.cw;
    check('F5 mobile: hamburger reaches History/Pricing/Settings; History+Settings have no horizontal overflow', hasMenu && reached.History.h === '#/history' && reached.Pricing.h === '#/pricing' && reached.Settings.h === '#/settings' && noOverflow, JSON.stringify(reached));
    // upload page: Export reachable without a tiny inner scroller
    await menu.click();
    await pg.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Upscaler', exact: true }).click();
    await pg.setInputFiles('input[type=file][accept="image/*"]', SEED_PNG);
    await pg.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
    const exp = pg.getByTestId('export-button');
    await exp.scrollIntoViewIfNeeded();
    const inScroller = await exp.evaluate((el) => { for (let n = el.parentElement; n && n !== document.body; n = n.parentElement) { const o = getComputedStyle(n).overflowY; if ((o === 'auto' || o === 'scroll') && n.scrollHeight > n.clientHeight + 2 && n.clientHeight < 400) return true; } return false; });
    const box = await exp.boundingBox();
    await shot(pg, 'f5-mobile-export');
    check('F5 mobile upload: Export visible and not inside a small inner scroller', !!box && box.y < 844 && !inScroller, `y=${box && box.y} inScroller=${inScroller}`);
    await c.ctx.close();
  });

  // F6 drop zone, wallet flash, wallet error, download error as toast
  await flow('F6', async () => {
    const u = await seedUser('f6');
    const c = await authedCtx(u, {}, 'f6'); const pg = c.page;
    const dialogs = []; pg.on('dialog', (d) => { dialogs.push(d.message()); d.dismiss(); });
    const chooser = pg.waitForEvent('filechooser', { timeout: 5000 }).then(() => true).catch(() => false);
    await pg.getByTestId('home-dropzone').click({ position: { x: 40, y: 40 } });
    check('F6 clicking the drop zone opens the file chooser', await chooser);
    let wallet = 'slow';
    await pg.route('**/jobs/credits/wallet', async (route) => {
      if (wallet === 'slow') { await new Promise((r) => setTimeout(r, 2000)); return route.continue(); }
      return route.fulfill({ status: 500, contentType: 'application/json', body: '{"error":{"code":"x","message":"boom"}}', headers: { 'access-control-allow-origin': '*' } });
    });
    await pg.setInputFiles('input[type=file][accept="image/*"]', SEED_PNG);
    await pg.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
    await pg.waitForTimeout(800);
    const early = await pg.locator('body').innerText();
    const exportEnabled = await pg.getByTestId('export-button').isEnabled();
    check('F6 no false "0 credits" / "Insufficient credits" flash while the wallet loads, Export enabled', !/balance:\s*0\.0/i.test(early) && !/Insufficient credits/.test(early) && exportEnabled, early.replace(/\s+/g, ' ').match(/Your balance[^C]*C?[^ ]*/i)?.[0] || '');
    await shot(pg, 'f6-wallet-loading');
    wallet = 'error';
    await pg.reload();
    await pg.setInputFiles('input[type=file][accept="image/*"]', SEED_PNG);
    await pg.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
    const retry = await visible(pg.getByTestId('wallet-retry'), 8000);
    await shot(pg, 'f6-wallet-error');
    check('F6 wallet failure: "Could not load balance" with Retry (no fake 0)', retry && !/balance:\s*0\.0/i.test(await pg.locator('body').innerText()));
    check('F6 no blocking dialogs', dialogs.length === 0, dialogs.join('|'));
    await c.ctx.close();
  });

  // F7 + F9: completed job deep link, refresh, Back, expired job, download name
  await flow('F7', async () => {
    if (!seededJob) throw new Error('no seeded job (F5 failed)');
    const { id, user: u } = seededJob;
    const done = await pollJob(u.token, id);
    if (done.job.status !== 'completed') throw new Error(`seed job ${done.job.status}`);
    const c = await authedCtx(u, {}, 'f7'); const pg = c.page;
    await pg.goto(`${WEB}/#/results/${id}`);
    const loaded = await visible(pg.getByText(/Done\s*·/), 15000);
    await pg.reload();
    const afterReload = await visible(pg.getByText(/Done\s*·/), 15000);
    const hash = await pg.evaluate(() => location.hash);
    await shot(pg, 'f7-results-deeplink');
    const noSliderOriginal = (await pg.getByText('Original', { exact: true }).count()) === 0;
    check('F7 /results/<id> deep link loads from the API and survives refresh (no empty Original side)', loaded && afterReload && hash === `#/results/${id}` && noSliderOriginal, `loaded=${loaded} reload=${afterReload} hash=${hash} noOriginal=${noSliderOriginal}`);
    // F9 download name from Content-Disposition
    const apiDl = await fetch(`${API}/jobs/${id}/download`, { headers: { Authorization: `Bearer ${u.token}` } });
    const cd = apiDl.headers.get('content-disposition') || '';
    const serverName = (/filename\*=UTF-8''([^;]+)/i.exec(cd) || /filename="?([^";]+)"?/i.exec(cd) || [])[1];
    const [dl] = await Promise.all([pg.waitForEvent('download', { timeout: 30000 }), pg.getByRole('button', { name: 'Download', exact: true }).click()]);
    check('F9 Download uses the server Content-Disposition name', !!serverName && dl.suggestedFilename() === decodeURIComponent(serverName), `header="${cd}" saved="${dl.suggestedFilename()}"`);
    // RFC 5987 name via a faithful mock
    await pg.route(`**/api/v1/jobs/${id}/download`, async (route) => {
      const real = await route.fetch();
      await route.fulfill({ response: real, headers: { ...real.headers(), 'content-disposition': `attachment; filename="fallback.png"; filename*=UTF-8''my%20photo_upscaled.png`, 'access-control-expose-headers': 'content-disposition' } });
    });
    const [dl2] = await Promise.all([pg.waitForEvent('download', { timeout: 30000 }), pg.getByRole('button', { name: 'Download', exact: true }).click()]);
    check('F9 filename* (RFC 5987) is honoured', dl2.suggestedFilename() === 'my photo_upscaled.png', dl2.suggestedFilename());
    // download failure -> toast, not alert
    const dialogs = []; pg.on('dialog', (d) => { dialogs.push(d.message()); d.dismiss(); });
    await pg.unroute(`**/api/v1/jobs/${id}/download`);
    await pg.route(`**/api/v1/jobs/${id}/download`, (route) => route.fulfill({ status: 500, contentType: 'application/json', body: '{}', headers: { 'access-control-allow-origin': '*' } }));
    await pg.getByRole('button', { name: 'Download', exact: true }).click();
    const toasted = await visible(pg.getByText(/Download failed/), 5000);
    check('F6 download failure shows a toast, no alert()', toasted && dialogs.length === 0, `toast=${toasted} dialogs=${dialogs}`);
    await pg.unroute(`**/api/v1/jobs/${id}/download`);
    // history deep link + Back button
    await pg.goto(`${WEB}/#/history`);
    const hist = await visible(pg.locator('[data-testid=history-row]'), 10000);
    await pg.getByRole('button', { name: 'Pricing', exact: true }).click();
    await pg.getByRole('button', { name: 'Settings', exact: true }).click();
    await pg.goBack();
    const onPricing = (await pg.evaluate(() => location.hash)) === '#/pricing';
    await pg.goBack();
    const onHistory = await visible(pg.locator('[data-testid=history-row]'), 10000);
    check('F7 /history deep link and Back button keep the page', hist && onPricing && onHistory, `hist=${hist} pricing=${onPricing} history=${onHistory}`);
    // unknown / expired job
    await pg.goto(`${WEB}/#/results/00000000-0000-0000-0000-000000000000`);
    await pg.reload();
    const msg = await visible(pg.getByTestId('job-error'), 10000);
    await shot(pg, 'f7-unknown-job');
    check('F7 unknown or expired job shows a clear message', msg && /no longer exists|expired/i.test(await pg.getByTestId('job-error').innerText()));
    await c.ctx.close();
  });

  // F8 output size from the estimate endpoint (faithful mocks: field present, capped, absent)
  await flow('F8', async () => {
    const u = await seedUser('f8');
    const c = await authedCtx(u, {}, 'f8'); const pg = c.page;
    let mode = 'size';
    await pg.route('**/jobs/credits/estimate', async (route) => {
      const real = await route.fetch();
      const body = await real.json();
      if (mode === 'size') { body.output_width = 128; body.output_height = 96; }
      if (mode === 'none') { delete body.output_width; delete body.output_height; delete body.capped; delete body.output_label; delete body.effective_scale; }
      if (mode === 'cap') { body.output_width = 3840; body.output_height = 2160; body.capped = true; }
      await route.fulfill({ response: real, json: body });
    });
    await pg.setInputFiles('input[type=file][accept="image/*"]', SEED_PNG);
    await pg.locator('[data-testid=add-more-input]').waitFor({ state: 'attached', timeout: 30000 });
    const size = await visible(pg.getByTestId('output-size'), 8000);
    const sizeTxt = size ? await pg.getByTestId('output-size').innerText() : '';
    await shot(pg, 'f8-output-size');
    mode = 'cap';
    await pg.locator('button', { hasText: /^8x$/ }).click();
    const cap = await visible(pg.getByTestId('cap-message'), 8000);
    await shot(pg, 'f8-cap-message');
    mode = 'none';
    await pg.locator('button', { hasText: /^2x$/ }).click();
    await pg.waitForTimeout(1200);
    const none = (await pg.getByTestId('output-size').count()) === 0 && (await pg.getByTestId('cap-message').count()) === 0;
    check('F8 output size shown when the estimate has it, cap message when capped, old text when absent', size && /128×96/.test(sizeTxt) && cap && none, `size="${sizeTxt}" cap=${cap} absentOk=${none}`);
    await c.ctx.close();
  });

  // F9 path-style deep links open the same page as the hash form
  await flow('F9', async () => {
    const c = await newCtx({}, 'f9'); const pg = c.page;
    await pg.goto(`${WEB}/pricing`);
    const pricing = await visible(pg.getByRole('heading', { name: /simple, transparent pricing/i }), 8000);
    const url = pg.url();
    await pg.goto(`${WEB}/results/00000000-0000-0000-0000-000000000000`);
    const gone = await visible(pg.getByTestId('job-error'), 8000) || await visible(pg.getByTestId('job-loading'), 3000);
    check('F9 /pricing and /results/<id> open their pages (hash form in the address bar)', pricing && /#\/pricing$/.test(url) && gone, `pricing=${pricing} url=${url} jobPage=${gone}`);
    await c.ctx.close();
  });

  // N6 rate limit last
  const ipHits = []; let first429 = -1;
  await new Promise((r) => setTimeout(r, 62000));
  authHits.length = 0;
  for (let i = 1; i <= 15; i++) {
    const r = await fetch(`${API}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: USER.username, password: `Wrong${i}x` }) });
    ipHits.push(r.status);
    if (r.status === 429 && first429 < 0) first429 = i;
  }
  log(`rapid wrong logins: ${ipHits.join(',')}`);
  await new Promise((r) => setTimeout(r, 62000));
  const after = await fetch(`${API}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: USER.username, password: USER.password }) });
  check('N6 rate limit 429 then recovers', first429 > 0 && after.status === 200, `first 429 at attempt ${first429}; after window ${after.status}`);

  const happyErrors = consoleErrors.filter((e) => e.startsWith('[happy-path]'));
  check('Console: no errors in the happy-path browser session (M1,M3-M7,N14)', happyErrors.length === 0, happyErrors.join(' | ').slice(0, 300));
  log(`console errors in negative-test sessions (expected 4xx noise): ${consoleErrors.length - happyErrors.length}`);
  for (const e of consoleErrors) log(`  console.error: ${e.slice(0, 160)}`);
} catch (e) {
  log(`SCRIPT ERROR: ${e.stack || e}`);
  exitCode = 1;
} finally {
  await browser.close();
  const fails = Object.entries(results).filter(([, v]) => !v.ok);
  log(`SUMMARY: ${Object.keys(results).length - fails.length} passed, ${fails.length} failed`);
  for (const [k, v] of fails) log(`  FAIL ${k}: ${v.note}`);
  fs.writeFileSync(path.join(EV, 'results.json'), JSON.stringify(results, null, 2));
  if (fails.length) exitCode = 1;
  process.exit(exitCode);
}
