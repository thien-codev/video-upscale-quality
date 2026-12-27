import toast from 'react-hot-toast';
import { FACE_ENHANCE_AVAILABLE } from '../features';
import { MISSING_JOB_MESSAGE } from '../routing';
import type { Estimate } from '../outputSize';

// The API base URL comes from one env var, VITE_API_URL, set at build time
// (e.g. https://api.example.com/api/v1). Without it, `vite dev` talks to the local
// backend and a production build uses the same origin it was served from.
export const API_URL: string =
  (import.meta as any).env.VITE_API_URL || ((import.meta as any).env.DEV ? 'http://localhost:5001/api/v1' : '/api/v1');

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  refresh_token?: string | null;
}

export interface Job {
  id: string;
  status: string;
  job_type: string;
  input_filename: string;
  input_file_type: string;
  output_filename?: string | null;
  result_available?: boolean;
  progress_percentage: number;
  created_at: string;
  started_at?: string;
  completed_at?: string;
  error_message?: string;
  estimated_remaining_seconds?: number | null;
  credits_reserved?: number;
  config?: {
    output_format?: string;
    [key: string]: any;
  };
}

export interface CreateJobResponse {
  id: string;
  status: string;
  job_type: string;
  input_filename: string;
  input_file_type: string;
  output_filename?: string | null;
  result_available?: boolean;
  access_token?: string | null;
  progress_percentage: number;
  credits_reserved: number;
  credits_consumed: number;
  estimated_remaining_seconds?: number | null;
  error_message?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

// Access tokens are short-lived (15 min). The refresh token is kept next to them and traded for a
// new pair when the API answers 401, so a long upscale or a long visit does not sign the user out.
const REFRESH_TOKEN_KEY = 'refresh_token';

export const storeSession = (session: { access_token: string; refresh_token?: string | null }) => {
  localStorage.setItem('token', session.access_token);
  if (session.refresh_token) localStorage.setItem(REFRESH_TOKEN_KEY, session.refresh_token);
};

let refreshInFlight: Promise<boolean> | null = null;

const refreshSession = (): Promise<boolean> => {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
      if (!refreshToken) return false;
      try {
        const response = await fetch(`${API_URL}/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (!response.ok) return false;
        storeSession(await response.json());
        return true;
      } catch {
        return false;
      }
    })().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
};

// fetch that renews an expired access token once and retries the request
const authedFetch = async (input: string, init: RequestInit = {}): Promise<Response> => {
  const response = await fetch(input, init);
  if (response.status !== 401 || !localStorage.getItem(REFRESH_TOKEN_KEY)) return response;
  const headers = new Headers(init.headers);
  if (!headers.get('Authorization')) return response;
  if (!(await refreshSession())) return response;
  headers.set('Authorization', `Bearer ${localStorage.getItem('token')}`);
  return fetch(input, { ...init, headers });
};

let onTokenExpired: (() => void) | null = null;

export const setTokenExpiredHandler = (handler: () => void) => {
  onTokenExpired = handler;
};

const handleTokenExpired = () => {
  // Already signed out (e.g. a poll that was in flight when the user clicked Sign out): stay quiet
  if (!localStorage.getItem('token')) return;
  localStorage.removeItem('token');
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  toast.error('Your session has expired. Please sign in again.', {
    duration: 5000,
    position: 'top-center',
    style: {
      background: '#fee2e2',
      color: '#991b1b',
      fontWeight: '600',
      padding: '16px',
    },
  });
  if (onTokenExpired) {
    onTokenExpired();
  }
};

const handleResponse = async (response: Response) => {
  if (response.status === 401) {
    handleTokenExpired();
    throw new Error('Session expired. Please sign in again.');
  }
  return response;
};

const getToken = () => localStorage.getItem('token');

// Guest jobs: the server returns an access token once, at creation. Keep it per job
// (sessionStorage) and send it as X-Job-Token for status, download and cancel.
const GUEST_TOKENS_KEY = 'guestJobTokens';
const rememberGuestToken = (jobId: string, token?: string | null) => {
  if (!token) return;
  const all = JSON.parse(sessionStorage.getItem(GUEST_TOKENS_KEY) || '{}');
  all[jobId] = token;
  sessionStorage.setItem(GUEST_TOKENS_KEY, JSON.stringify(all));
};
const jobHeaders = (jobId: string): HeadersInit => {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const guest = JSON.parse(sessionStorage.getItem(GUEST_TOKENS_KEY) || '{}')[jobId];
  if (guest) headers['X-Job-Token'] = guest;
  return headers;
};

const getHeaders = (includeAuth = true) => {
  const headers: HeadersInit = {
    'Content-Type': 'application/json',
  };
  if (includeAuth && getToken()) {
    headers['Authorization'] = `Bearer ${getToken()}`;
  }
  return headers;
};

// Backend origin (the Google OAuth routes live outside /api/v1)
export const BACKEND_URL = API_URL.replace('/api/v1', '');
export const GOOGLE_LOGIN_URL = `${BACKEND_URL}/auth/google/login`;

// Error that remembers the HTTP status, so the UI can tell plan/login limits from real failures
export class HttpError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const errorCode = async (response: Response): Promise<string | undefined> => {
  try {
    const body = await response.clone().json();
    return body?.error?.code ?? body?.detail?.error?.code ?? body?.detail?.code;
  } catch {
    return undefined;
  }
};

// Turn a FastAPI error body into a readable message
const errorMessage = async (response: Response, fallback: string): Promise<string> => {
  try {
    const body = await response.json();
    // Server error shape: {error: {code, message, details}}
    if (body.error && typeof body.error.message === 'string') {
      const fields = body.error.details?.fields;
      if (body.error.code === 'validation_error' && Array.isArray(fields) && fields.length > 0) {
        return fields.map((d: { msg?: string }) => d.msg || '').filter(Boolean).join('. ') || body.error.message;
      }
      return body.error.message;
    }
    if (typeof body.detail === 'string') return body.detail;
    if (body.detail && typeof body.detail.message === 'string') return body.detail.message;
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      return body.detail
        .map((d: { msg?: string }) => (d.msg || '').replace(/^Value error, /, ''))
        .filter(Boolean)
        .join('. ') || fallback;
    }
  } catch {
    // not JSON
  }
  return fallback;
};

// Auth API
export const authAPI = {
  // `identifier` is a username or an email address
  login: async (identifier: string, password: string): Promise<LoginResponse> => {
    const response = await authedFetch(`${API_URL}/auth/login`, {
      method: 'POST',
      headers: getHeaders(false),
      body: JSON.stringify({ username: identifier, password }),
    });
    if (!response.ok) throw new Error(await errorMessage(response, 'Login failed'));
    const session: LoginResponse = await response.json();
    storeSession(session);
    return session;
  },

  register: async (username: string, email: string, password: string): Promise<LoginResponse> => {
    const response = await authedFetch(`${API_URL}/auth/register`, {
      method: 'POST',
      headers: getHeaders(false),
      body: JSON.stringify({ username, email, password }),
    });
    if (!response.ok) {
      const code = await errorCode(response); // read before errorMessage consumes the body
      throw new HttpError(await errorMessage(response, 'Registration failed'), response.status, code);
    }
    const session: LoginResponse = await response.json();
    storeSession(session);
    return session;
  },

  config: async (): Promise<{ password: boolean; google: boolean }> => {
    try {
      const response = await authedFetch(`${API_URL}/auth/config`);
      if (!response.ok) return { password: true, google: false };
      return response.json();
    } catch {
      return { password: true, google: false };
    }
  },

  forgotPassword: async (email: string): Promise<string> => {
    const response = await authedFetch(`${API_URL}/auth/password/forgot`, {
      method: 'POST',
      headers: getHeaders(false),
      body: JSON.stringify({ email }),
    });
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not send the reset email'));
    return (await response.json()).message;
  },

  resetPassword: async (token: string, newPassword: string): Promise<string> => {
    const response = await authedFetch(`${API_URL}/auth/password/reset`, {
      method: 'POST',
      headers: getHeaders(false),
      body: JSON.stringify({ token, new_password: newPassword }),
    });
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not reset the password'));
    return (await response.json()).message;
  },

  changePassword: async (currentPassword: string, newPassword: string): Promise<void> => {
    const response = await authedFetch(`${API_URL}/auth/password/change`, {
      method: 'POST',
      headers: getHeaders(),
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not change the password'));
  },

  verifyEmail: async (token: string): Promise<string> => {
    const response = await authedFetch(`${API_URL}/auth/email/verify`, {
      method: 'POST',
      headers: getHeaders(false),
      body: JSON.stringify({ token }),
    });
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not confirm the email'));
    return (await response.json()).message;
  },

  resendVerification: async (): Promise<string> => {
    const response = await authedFetch(`${API_URL}/auth/email/verify/resend`, { method: 'POST', headers: getHeaders() });
    await handleResponse(response);
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not send the email'));
    return (await response.json()).message;
  },

  getCurrentUser: async (): Promise<{ id: string; email: string; username: string; is_admin?: boolean; email_verified?: boolean; auth_provider?: string; profile_picture_url?: string | null }> => {
    const response = await authedFetch(`${API_URL}/auth/me`, {
      headers: getHeaders(),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error('Failed to fetch user profile');
    return response.json();
  },

  // Revokes this device's refresh token on the server, then forgets both tokens locally.
  logout: async () => {
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem('token');
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    if (typeof sessionStorage !== 'undefined') sessionStorage.removeItem(GUEST_TOKENS_KEY);
    if (!refreshToken) return;
    try {
      await fetch(`${API_URL}/auth/logout`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch {
      // offline: the refresh token expires on its own
    }
  },
};

// Jobs API
export const jobsAPI = {
  createJob: async (file: File, scale: string = '4x', denoise: number = 40, sharpening: number = 30, faceEnhance: boolean = false, format: string = 'PNG', idempotencyKey?: string): Promise<CreateJobResponse> => {
    const formData = new FormData();
    const scaleValue = scale.replace('x', '');
    formData.append('file', file);
    formData.append('scale', scaleValue);
    formData.append('denoise', denoise.toString());
    formData.append('sharpening', sharpening.toString());
    if (FACE_ENHANCE_AVAILABLE && faceEnhance) formData.append('face_enhance_enabled', 'true');
    formData.append('output_format', format.toLowerCase());

    // Build headers - include auth if available, but don't fail if not
    const headers: HeadersInit = {};
    const token = getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey;

    const response = await authedFetch(`${API_URL}/jobs`, {
      method: 'POST',
      headers,
      body: formData,
    });
    const created = response.ok ? await response.clone().json() : null;
    if (created) rememberGuestToken(created.id, created.access_token);

    // Anonymous users asking for more than the free tier get 401 login_required;
    // that's not an expired session.
    if (response.status === 401 && !token) throw new HttpError(await errorMessage(response, 'Please sign in'), 401);
    await handleResponse(response);
    // 402 insufficient credits, 403 plan limit, 429 too many running jobs: show the server's message
    if (!response.ok) throw new HttpError(await errorMessage(response, 'Failed to create job'), response.status);
    return created;
  },

  // Several files with the same settings; the server creates one job per file
  createBatch: async (files: File[], scale: string = '4x', denoise: number = 40, sharpening: number = 30, faceEnhance: boolean = false, format: string = 'PNG', idempotencyKey?: string): Promise<{ count: number; jobs: CreateJobResponse[] }> => {
    const formData = new FormData();
    files.forEach((f) => formData.append('files', f));
    formData.append('scale', scale.replace('x', ''));
    formData.append('denoise', denoise.toString());
    formData.append('sharpening', sharpening.toString());
    if (FACE_ENHANCE_AVAILABLE && faceEnhance) formData.append('face_enhance_enabled', 'true');
    formData.append('output_format', format.toLowerCase());

    const token = getToken();
    const batchHeaders: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
    if (idempotencyKey) batchHeaders['Idempotency-Key'] = idempotencyKey;
    const response = await authedFetch(`${API_URL}/jobs/batch`, {
      method: 'POST',
      headers: batchHeaders,
      body: formData,
    });
    if (response.status === 401 && !token) throw new HttpError(await errorMessage(response, 'Please sign in'), 401);
    await handleResponse(response);
    if (!response.ok) throw new HttpError(await errorMessage(response, 'Failed to create jobs'), response.status);
    const batch = await response.clone().json();
    for (const j of batch.jobs || []) rememberGuestToken(j.id, j.access_token);
    return batch;
  },

  getJob: async (jobId: string): Promise<Job> => {
    const response = await authedFetch(`${API_URL}/jobs/${jobId}`, {
      headers: jobHeaders(jobId),
    });
    if (response.status === 401 && !getToken()) throw new HttpError('Sign in to see this job', 401);
    await handleResponse(response);
    if (response.status === 404) throw new HttpError(MISSING_JOB_MESSAGE, 404);
    if (!response.ok) throw new HttpError('Failed to get job', response.status);
    return response.json();
  },

  // One page of jobs (newest first). Pass next_cursor back as `cursor` for the next page.
  listJobs: async (cursor?: string | null, limit = 50): Promise<{ items: Job[]; next_cursor: string | null }> => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (cursor) params.set('cursor', cursor);
    const response = await authedFetch(`${API_URL}/jobs?${params}`, {
      headers: getHeaders(),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error(await errorMessage(response, 'Failed to list jobs'));
    return response.json();
  },

  cancelJob: async (jobId: string) => {
    const response = await authedFetch(`${API_URL}/jobs/${jobId}/cancel`, {
      method: 'POST',
      headers: jobHeaders(jobId),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error(await errorMessage(response, 'Failed to cancel job'));
  },

  deleteJob: async (jobId: string) => {
    const response = await authedFetch(`${API_URL}/jobs/${jobId}`, {
      method: 'DELETE',
      headers: getHeaders(),
    });
    if (!response.ok) throw new Error('Failed to delete job');
  },

  // The file plus the name the server gave it (Content-Disposition), if the header is readable
  downloadJobFile: async (jobId: string): Promise<{ blob: Blob; contentDisposition: string | null }> => {
    const response = await authedFetch(`${API_URL}/jobs/${jobId}/download`, {
      headers: jobHeaders(jobId),
    });
    await handleResponse(response);
    if (response.status === 404) throw new HttpError(MISSING_JOB_MESSAGE, 404);
    if (!response.ok) throw new HttpError('Failed to download job', response.status);
    return { blob: await response.blob(), contentDisposition: response.headers.get('Content-Disposition') };
  },

  downloadJob: async (jobId: string) => (await jobsAPI.downloadJobFile(jobId)).blob,

  // Credit methods
  getCreditsWallet: async () => {
    const response = await authedFetch(`${API_URL}/jobs/credits/wallet`, {
      headers: getHeaders(),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error('Failed to fetch credits');
    return response.json();
  },

  estimateCredits: async (fileSizeMB: number, scale: number, fileType: string, denoise: number, sharpening: number, faceEnhance: boolean, source?: { w: number; h: number } | null): Promise<Estimate> => {
    const formData = new FormData();
    // Optional: lets the server report the real output size (output_width/output_height)
    if (source) {
      formData.append('source_width', String(source.w));
      formData.append('source_height', String(source.h));
    }
    formData.append('file_size_mb', fileSizeMB.toString());
    formData.append('scale', scale.toString());
    formData.append('file_type', fileType);
    formData.append('denoise', denoise.toString());
    formData.append('sharpening', sharpening.toString());
    if (FACE_ENHANCE_AVAILABLE && faceEnhance) formData.append('face_enhance', 'true');

    const response = await authedFetch(`${API_URL}/jobs/credits/estimate`, {
      method: 'POST',
      body: formData,
    });
    if (!response.ok) throw new Error('Failed to estimate credits');
    return response.json();
  },

  getTransactions: async (limit = 50, cursor?: string | null) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (cursor) params.set('cursor', cursor);
    const response = await authedFetch(`${API_URL}/jobs/credits/transactions?${params}`, {
      headers: getHeaders(),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error('Failed to fetch transactions');
    return response.json();
  },

  getCurrentUser: async (): Promise<{ id: string; email: string; username: string; is_admin?: boolean; email_verified?: boolean; auth_provider?: string; profile_picture_url?: string | null }> => {
    const response = await authedFetch(`${API_URL}/auth/me`, {
      headers: getHeaders(),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error('Failed to fetch user profile');
    return response.json();
  },
};

// Billing API
export interface Plan {
  id: string;
  name: string;
  monthly_price: number;
  annual_price: number;
  monthly_credits: number;
  max_image_resolution: string;
  max_video_resolution: string;
  concurrent_jobs: number;
  batch_size_limit: number;
}

export interface CreditPack {
  id: string;
  credits: number;
  price: number;
}

export const billingAPI = {
  plans: async (): Promise<{ plans: Plan[]; credit_packs: CreditPack[]; checkout_enabled: boolean }> => {
    const response = await authedFetch(`${API_URL}/billing/plans`);
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not load plans'));
    return response.json();
  },

  subscription: async (): Promise<{ plan: string; status: string; billing_cycle: string | null; current_period_end: string | null }> => {
    const response = await authedFetch(`${API_URL}/billing/subscription`, { headers: getHeaders() });
    await handleResponse(response);
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not load subscription'));
    return response.json();
  },

  // Returns the Stripe Checkout URL; the caller redirects the browser there
  checkout: async (body: { kind: 'subscription'; plan: string; billing_cycle: 'monthly' | 'annual' } | { kind: 'credits'; pack: string }): Promise<string> => {
    const response = await authedFetch(`${API_URL}/billing/checkout`, {
      method: 'POST',
      headers: getHeaders(),
      body: JSON.stringify(body),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error(await errorMessage(response, 'Could not start checkout'));
    const data = await response.json();
    return data.checkout_url;
  },
};

// Admin API (admin users only; the server returns 403 for everyone else)
export interface AdminUser {
  id: string;
  email: string;
  username: string | null;
  auth_provider: string;
  is_active: boolean;
  is_admin: boolean;
  credits: number;
  job_count: number;
  created_at: string;
}

export interface AdminJob {
  id: string;
  user_id: string | null;
  user_email: string | null;
  job_type: string;
  status: string;
  input_filename: string;
  progress_percentage: number;
  credits_reserved: number;
  error_message: string | null;
  worker_id: string | null;
  created_at: string;
  completed_at: string | null;
}

const adminGet = async <T,>(path: string): Promise<T> => {
  const response = await authedFetch(`${API_URL}/admin${path}`, { headers: getHeaders() });
  await handleResponse(response);
  if (!response.ok) throw new Error(await errorMessage(response, 'Admin request failed'));
  return response.json();
};

export const adminAPI = {
  stats: () => adminGet<{ users: number; jobs_by_status: Record<string, number>; credits_outstanding: number }>('/stats'),
  users: (q = '', cursor = '') => adminGet<{ total: number; items: AdminUser[]; next_cursor: string | null }>(`/users?limit=50${q ? `&q=${encodeURIComponent(q)}` : ''}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`),
  jobs: (status = '', cursor = '') => adminGet<{ total: number; items: AdminJob[]; next_cursor: string | null }>(`/jobs?limit=50${status ? `&status=${encodeURIComponent(status)}` : ''}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`),
  adjustCredits: async (userId: string, amount: number, reason: string) => {
    const response = await authedFetch(`${API_URL}/admin/users/${userId}/credits`, {
      method: 'POST',
      headers: getHeaders(),
      body: JSON.stringify({ amount, reason }),
    });
    await handleResponse(response);
    if (!response.ok) throw new Error(await errorMessage(response, 'Credit adjustment failed'));
    return response.json() as Promise<{ transaction_id: string; balance_before: number; balance_after: number }>;
  },
};

// Health check
export const healthAPI = {
  check: async () => {
    const response = await authedFetch(`${API_URL.replace('/api/v1', '')}/health`);
    return response.ok;
  },
};
