import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest';
import { jobsAPI, authAPI } from '../services/api';

const memoryStorage = () => {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => (data.has(k) ? (data.get(k) as string) : null),
    setItem: (k: string, v: string) => void data.set(k, String(v)),
    removeItem: (k: string) => void data.delete(k),
    clear: () => data.clear(),
  };
};

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('session renewal', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage());
    localStorage.clear();
    localStorage.setItem('token', 'old-access');
    localStorage.setItem('refresh_token', 'r'.repeat(32));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('refreshes an expired access token once and retries the request', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(401, { error: { code: 'invalid_token', message: 'expired' } }))
      .mockResolvedValueOnce(json(200, { access_token: 'new-access', refresh_token: 'n'.repeat(32), token_type: 'bearer', expires_in: 900 }))
      .mockResolvedValueOnce(json(200, { total_credits: 12 }));
    vi.stubGlobal('fetch', fetchMock);

    const wallet = await jobsAPI.getCreditsWallet();

    expect(wallet.total_credits).toBe(12);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(fetchMock.mock.calls[1][0]).toContain('/auth/refresh');
    const retryHeaders = new Headers(fetchMock.mock.calls[2][1].headers);
    expect(retryHeaders.get('Authorization')).toBe('Bearer new-access');
    expect(localStorage.getItem('token')).toBe('new-access');
    expect(localStorage.getItem('refresh_token')).toBe('n'.repeat(32));
  });

  it('does not retry when the refresh token is rejected', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(401, { error: { code: 'invalid_token', message: 'expired' } }))
      .mockResolvedValueOnce(json(401, { error: { code: 'invalid_refresh_token', message: 'no' } }));
    vi.stubGlobal('fetch', fetchMock);

    await expect(jobsAPI.getCreditsWallet()).rejects.toThrow(/Session expired/);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('logout revokes the refresh token and clears both tokens', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetchMock);

    await authAPI.logout();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toContain('/auth/logout');
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ refresh_token: 'r'.repeat(32) });
    expect(localStorage.getItem('token')).toBeNull();
    expect(localStorage.getItem('refresh_token')).toBeNull();
  });
});
