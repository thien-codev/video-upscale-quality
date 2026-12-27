import { describe, it, expect, vi, afterEach } from 'vitest';
import { parseRoute, buildHash } from '../routing';
import { usernameFromEmail, friendlyRegisterError } from '../username';
import { createSubmissionKeys, fingerprintOf } from '../idempotency';
import { startPolling, nextDelay } from '../polling';
import { filenameFromContentDisposition, downloadFilename, fallbackFilename } from '../download';
import { hasOutputSize, capMessage, CAP_MESSAGE } from '../outputSize';
import { normalizeScale } from '../scales';

describe('routing (F7)', () => {
  it('parses pages and job deep links', () => {
    expect(parseRoute('')).toEqual({ page: 'home', jobId: null });
    expect(parseRoute('#/history')).toEqual({ page: 'history', jobId: null });
    expect(parseRoute('#/results/abc-123')).toEqual({ page: 'results', jobId: 'abc-123' });
    expect(parseRoute('#/processing/x')).toEqual({ page: 'processing', jobId: 'x' });
    expect(parseRoute('#/upload')).toEqual({ page: 'uploaded', jobId: null });
    expect(parseRoute('#/nonsense')).toEqual({ page: 'home', jobId: null });
  });
  it('builds hashes that parse back', () => {
    for (const [page, id] of [['pricing', null], ['results', 'j1'], ['processing', 'j2'], ['settings', null]] as const) {
      expect(parseRoute(buildHash(page, id)).page).toBe(page);
    }
    expect(buildHash('uploading')).toBe('#/upload');
    expect(buildHash('home')).toBe('#/');
  });
});

describe('username (F4)', () => {
  it('uses the part before @ and removes characters the server rejects', () => {
    expect(usernameFromEmail('john@gmail.com')).toBe('john');
    expect(usernameFromEmail('name+tag@example.com')).toBe('name');
    expect(usernameFromEmail('a b#c@example.com')).toBe('abc');
  });
  it('pads short names and falls back when nothing is left', () => {
    expect(usernameFromEmail('a@x.com')).toBe('a00');
    expect(usernameFromEmail('+++@x.com')).toBe('user');
  });
  it('adds a random suffix on retry and stays within the pattern', () => {
    const u = usernameFromEmail('john@gmail.com', 1, () => 0.5);
    expect(u).toMatch(/^john_\d{5}$/);
    expect(usernameFromEmail('x'.repeat(80) + '@a.com', 2).length).toBeLessThanOrEqual(30);
    expect(usernameFromEmail('we!rd@x.com', 3)).toMatch(/^[A-Za-z0-9_.-]+$/);
  });
  it('never shows the raw pattern error', () => {
    const msg = friendlyRegisterError("String should match pattern '^[A-Za-z0-9_.-]+$'");
    expect(msg).not.toMatch(/pattern|\^/);
  });
});

describe('idempotency keys (F1)', () => {
  it('reuses the key for the same submission and changes it for a different one', () => {
    const keys = createSubmissionKeys();
    const f = [{ name: 'a.png', size: 10 }];
    const fp = fingerprintOf(f, { scale: '2x' });
    const k1 = keys.keyFor(fp);
    expect(keys.keyFor(fp)).toBe(k1);
    expect(keys.keyFor(fingerprintOf(f, { scale: '4x' }))).not.toBe(k1);
    const k3 = keys.keyFor(fp);
    keys.reset();
    expect(keys.keyFor(fp)).not.toBe(k3);
  });
});

describe('job polling (F2)', () => {
  afterEach(() => { vi.useRealTimers(); });

  it('backs off while offline, reports it, resumes, and only a terminal status ends it', async () => {
    vi.useFakeTimers();
    const fetchJob = vi.fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce({ status: 'processing' })
      .mockResolvedValueOnce({ status: 'completed' });
    const offline: boolean[] = [];
    const updates: string[] = [];
    const terminal = vi.fn();
    startPolling({ fetchJob, onUpdate: (j) => updates.push(j.status), onTerminal: terminal, onOffline: (o) => offline.push(o), baseMs: 1000, maxMs: 8000 });
    await vi.advanceTimersByTimeAsync(0);
    expect(offline).toEqual([true]);
    expect(terminal).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(2000); // 1st backoff (2s)
    await vi.advanceTimersByTimeAsync(4000); // 2nd backoff (4s) -> processing
    expect(offline).toEqual([true, true, false]);
    expect(updates).toEqual(['processing']);
    await vi.advanceTimersByTimeAsync(1000);
    expect(terminal).toHaveBeenCalledWith({ status: 'completed' });
  });

  it('a slow request counts as a failed poll, not as an end', async () => {
    vi.useFakeTimers();
    const fetchJob = vi.fn().mockReturnValue(new Promise(() => {}));
    const offline = vi.fn();
    const terminal = vi.fn();
    startPolling({ fetchJob, onUpdate: () => {}, onTerminal: terminal, onOffline: offline, timeoutMs: 500 });
    await vi.advanceTimersByTimeAsync(600);
    expect(offline).toHaveBeenCalledWith(true);
    expect(terminal).not.toHaveBeenCalled();
  });

  it('stop() silences everything, including a response already in flight', async () => {
    vi.useFakeTimers();
    let resolve!: (j: { status: string }) => void;
    const fetchJob = vi.fn().mockReturnValue(new Promise((r) => { resolve = r; }));
    const onUpdate = vi.fn();
    const terminal = vi.fn();
    const stop = startPolling({ fetchJob, onUpdate, onTerminal: terminal });
    await vi.advanceTimersByTimeAsync(0);
    stop();
    resolve({ status: 'completed' });
    await vi.advanceTimersByTimeAsync(5000);
    expect(onUpdate).not.toHaveBeenCalled();
    expect(terminal).not.toHaveBeenCalled();
    expect(fetchJob).toHaveBeenCalledTimes(1);
  });

  it('stops quietly on a job that no longer exists', async () => {
    vi.useFakeTimers();
    const onGone = vi.fn();
    startPolling({ fetchJob: () => Promise.reject(new Error('404')), onUpdate: () => {}, onTerminal: () => {}, isGone: () => true, onGone });
    await vi.advanceTimersByTimeAsync(10);
    expect(onGone).toHaveBeenCalledTimes(1);
  });

  it('delay grows and is capped', () => {
    expect([0, 1, 2, 3, 10].map((n) => nextDelay(n, 1000, 15000))).toEqual([1000, 2000, 4000, 8000, 15000]);
  });
});

describe('download file name (F9)', () => {
  it('prefers filename* (RFC 5987) over filename', () => {
    expect(filenameFromContentDisposition(`attachment; filename="fallback.png"; filename*=UTF-8''my%20vid%C3%A9o_upscaled.mp4`)).toBe('my vidéo_upscaled.mp4');
  });
  it('reads plain and quoted filename', () => {
    expect(filenameFromContentDisposition('attachment; filename="a b.png"')).toBe('a b.png');
    expect(filenameFromContentDisposition('attachment; filename=a.png')).toBe('a.png');
  });
  it('rejects path tricks and missing headers', () => {
    expect(filenameFromContentDisposition(null)).toBeNull();
    expect(filenameFromContentDisposition('attachment')).toBeNull();
    expect(filenameFromContentDisposition(`attachment; filename*=UTF-8''..%2F..%2Fevil.png`)).toBe('.._.._evil.png');
  });
  it('falls back to the job name with only the last extension replaced', () => {
    const job = { input_filename: 'my.holiday.photo.png', config: { output_format: 'JPG' } };
    expect(fallbackFilename(job)).toBe('my.holiday.photo_upscaled.jpg');
    expect(downloadFilename(null, job)).toBe('my.holiday.photo_upscaled.jpg');
    expect(downloadFilename(`attachment; filename="x.mp4"`, job)).toBe('x.mp4');
    expect(fallbackFilename({ input_filename: 'a.png', output_filename: 'a_out.png' })).toBe('a_out.png');
  });
});

describe('output size and cap (F8)', () => {
  it('uses output_width/height only when present', () => {
    expect(hasOutputSize({ credits_required: 4 })).toBe(false);
    expect(hasOutputSize({ output_width: 3840, output_height: 2160 })).toBe(true);
  });
  it('shows the cap message when the server flags it or the output is smaller than the factor', () => {
    expect(capMessage({ capped: true }, '4x', null)).toBe(CAP_MESSAGE);
    expect(capMessage({ output_width: 3840, output_height: 2160 }, '4x', { w: 3000, h: 2000 })).toBe(CAP_MESSAGE);
    expect(capMessage({ output_width: 1280, output_height: 720 }, '2x', { w: 640, h: 360 })).toBeNull();
    expect(capMessage({ credits_required: 3 }, '4x', { w: 640, h: 360 })).toBeNull();
    expect(capMessage(null, '4x', null)).toBeNull();
  });
});

describe('scale carry-over (M9)', () => {
  it('keeps valid scales and maps invalid ones to the nearest offered', () => {
    expect(normalizeScale('8x', 'Video')).toBe('4x');
    expect(normalizeScale('3x', 'Image')).toBe('2x');
    expect(normalizeScale('2x', 'Video')).toBe('2x');
    expect(normalizeScale('8x', 'Image')).toBe('8x');
  });
});
