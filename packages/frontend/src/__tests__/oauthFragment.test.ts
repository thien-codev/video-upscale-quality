import { describe, it, expect, beforeEach, vi } from 'vitest';
import { consumeOAuthFragment } from '../oauthFragment';

describe('consumeOAuthFragment', () => {
  const data = new Map<string, string>();
  const win = {
    location: { hash: '', pathname: '/', search: '' },
    history: { replaceState: () => { win.location.hash = ''; } },
  };
  beforeEach(() => {
    data.clear();
    win.location.hash = '';
    vi.stubGlobal('localStorage', {
      getItem: (k: string) => (data.has(k) ? (data.get(k) as string) : null),
      setItem: (k: string, v: string) => void data.set(k, String(v)),
      removeItem: (k: string) => void data.delete(k),
    });
    vi.stubGlobal('window', win);
  });

  it('stores access and refresh tokens and clears the fragment', () => {
    localStorage.setItem('refresh_token', 'stale');
    win.location.hash = '#access_token=a1&refresh_token=r1&expires_in=900';
    expect(consumeOAuthFragment()).toEqual({ error: null, signedIn: true });
    expect(localStorage.getItem('token')).toBe('a1');
    expect(localStorage.getItem('refresh_token')).toBe('r1');
    expect(win.location.hash).toBe('');
  });

  it('drops a stale refresh token when none is returned', () => {
    localStorage.setItem('refresh_token', 'stale');
    win.location.hash = '#access_token=a2';
    consumeOAuthFragment();
    expect(localStorage.getItem('refresh_token')).toBeNull();
  });
});
