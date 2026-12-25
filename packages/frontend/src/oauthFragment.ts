import { storeSession } from './services/api';

// Google sign-in returns to the frontend with the result in the URL fragment:
// #access_token=...&refresh_token=...&expires_in=... on success, #auth_error=... on failure.
// Read it once at load, store the token, and remove it from the address bar.
export const consumeOAuthFragment = (): { error: string | null; signedIn: boolean } => {
  const hash = window.location.hash.replace(/^#/, '');
  if (!hash) return { error: null, signedIn: false };
  const params = new URLSearchParams(hash);
  const token = params.get('access_token');
  const error = params.get('auth_error');
  if (!token && !error) return { error: null, signedIn: false };
  window.history.replaceState(null, '', window.location.pathname + window.location.search);
  if (token) {
    const refresh = params.get('refresh_token');
    localStorage.removeItem('refresh_token'); // never keep a stale one from an earlier account
    storeSession({ access_token: token, refresh_token: refresh });
    return { error: null, signedIn: true };
  }
  return { error, signedIn: false };
};
