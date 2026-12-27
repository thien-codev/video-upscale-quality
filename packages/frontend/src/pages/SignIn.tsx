import React, { useEffect, useState } from 'react';
import { Header, Input } from '../components';
import { theme } from '../theme';
import { authAPI, GOOGLE_LOGIN_URL, HttpError } from '../services/api';
import { usernameFromEmail, friendlyRegisterError } from '../username';

interface SignInProps {
  onNavigate: (page: string) => void;
  onLogin: () => void;
  initialError?: string | null;
  // From a password reset email link (#reset_token=...)
  resetToken?: string | null;
}

type Mode = 'signin' | 'register' | 'forgot' | 'reset';

const GoogleIcon = () => (
  <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
  </svg>
);

const makeErrorUserFriendly = (error: string): string => {
  // Convert technical error messages to user-friendly ones
  const messages: Record<string, string> = {
    'String should have at least 1 character': 'Please fill in all required fields',
    'String should have at least 3 characters': 'Username must be at least 3 characters',
    'String should have at least 8 characters': 'Password must be at least 8 characters',
    'ensure this value has at least 8 characters': 'Password must be at least 8 characters',
    'value_error.string.regex': 'Password must contain at least 1 uppercase letter and 1 digit',
    'User with this email already exists': 'This email is already registered',
    'Username already taken': 'This username is already taken',
    'Invalid username or password': 'Invalid username or password',
    'Your Google email is not verified': 'Please verify your Google email',
    'User account is disabled': 'Your account has been disabled',
  };

  for (const [techMsg, friendlyMsg] of Object.entries(messages)) {
    if (error.toLowerCase().includes(techMsg.toLowerCase())) {
      return friendlyMsg;
    }
  }

  return error;
};

export const SignIn: React.FC<SignInProps> = ({ onNavigate, onLogin, initialError, resetToken }) => {
  const [mode, setMode] = useState<Mode>(resetToken ? 'reset' : 'signin');
  const [notice, setNotice] = useState('');
  const [identifier, setIdentifier] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(initialError ? makeErrorUserFriendly(initialError) : '');
  // null while we ask the backend; false when GOOGLE_CLIENT_ID/SECRET aren't set
  const [googleEnabled, setGoogleEnabled] = useState<boolean | null>(null);

  useEffect(() => {
    authAPI.config().then((cfg) => setGoogleEnabled(cfg.google));
  }, []);

  const handleGoogleClick = (e: React.MouseEvent) => {
    if (googleEnabled === false) {
      e.preventDefault();
      setError('Google sign-in is not set up on the server yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to packages/backend/.env and restart the backend.');
    }
  };

  const switchMode = (next: Mode) => {
    setMode(next);
    setError('');
    setNotice('');
  };

  const handleSubmit = async () => {
    setLoading(true);
    setError('');
    setNotice('');
    try {
      if (mode === 'forgot') {
        setNotice(await authAPI.forgotPassword(email.trim()));
      } else if (mode === 'reset') {
        const message = await authAPI.resetPassword(resetToken || '', password);
        setPassword('');
        setMode('signin');
        setNotice(message);
      } else if (mode === 'signin') {
        const response = await authAPI.login(identifier.trim(), password);
        localStorage.setItem('token', response.access_token);
        onLogin();
      } else {
        // The username is generated from the email; if it is taken, retry with a random suffix
        let response;
        for (let attempt = 0; ; attempt++) {
          try {
            response = await authAPI.register(usernameFromEmail(email, attempt), email.trim(), password);
            break;
          } catch (err) {
            if (err instanceof HttpError && err.code === 'username_taken' && attempt < 4) continue;
            throw err;
          }
        }
        localStorage.setItem('token', response.access_token);
        onLogin();
      }
    } catch (err) {
      const errorMsg = err instanceof Error ? err.message : 'Something went wrong';
      setError(makeErrorUserFriendly(friendlyRegisterError(errorMsg)));
    } finally {
      setLoading(false);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleSubmit();
  };

  const isSignIn = mode === 'signin';
  const isRecovery = mode === 'forgot' || mode === 'reset';
  const heading = { signin: 'Sign in', register: 'Create account', forgot: 'Forgot password', reset: 'Set a new password' }[mode];
  const description = {
    signin: 'Sign in to keep your results and see your processing history.',
    register: 'New accounts get 30 free credits to start upscaling.',
    forgot: "Enter your account email and we'll send you a link to set a new password.",
    reset: 'Choose a new password for your account.',
  }[mode];
  const submitLabel = {
    signin: loading ? 'Signing in...' : 'Sign in',
    register: loading ? 'Creating account...' : 'Create account',
    forgot: loading ? 'Sending...' : 'Send reset link',
    reset: loading ? 'Saving...' : 'Set new password',
  }[mode];
  const linkStyle: React.CSSProperties = {
    background: 'none', border: 'none', padding: 0, color: '#416180', cursor: 'pointer', fontSize: '13px', textDecoration: 'underline',
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 1024px) {
          .signin-main { padding: 48px 24px !important; }
          .signin-heading { font-size: 36px !important; }
        }
        @media (max-width: 768px) {
          .signin-main { padding: 32px 16px !important; }
          .signin-label { font-size: 12px !important; margin-bottom: 12px !important; }
          .signin-heading { font-size: 28px !important; margin: 12px 0 20px !important; }
          .signin-desc { font-size: 14px !important; margin-bottom: 24px !important; }
        }
        @media (max-width: 480px) {
          .signin-main { padding: 24px 12px !important; }
          .signin-heading { font-size: 24px !important; }
          .signin-demo { font-size: 11px !important; padding: 12px !important; }
        }
      `}</style>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('home')} isAuthenticated={false} onNavigate={onNavigate} />

      <main className="signin-main" style={{ maxWidth: '420px', width: '100%', margin: '0 auto', padding: `72px ${theme.spacing.xxxl}`, boxSizing: 'border-box' }}>
        <div className="signin-label" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
          Account
        </div>

        <h2 className="signin-heading" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '44px', margin: `0 0 ${theme.spacing.md}` }}>
          {heading}
        </h2>

        <p className="signin-desc" style={{ margin: `0 0 ${theme.spacing.xxxl}`, color: theme.colors.textLight }}>
          {description}
        </p>

        {error && (
          <div role="alert" style={{ background: '#ffe8e8', border: '1px solid #ff6b6b', color: '#c92a2a', padding: theme.spacing.md, borderRadius: theme.borderRadius, marginBottom: theme.spacing.lg, fontSize: '14px' }}>
            {error}
          </div>
        )}

        {notice && (
          <div role="status" style={{ background: '#e8f7ec', border: '1px solid #63b97a', color: '#1e6b33', padding: theme.spacing.md, borderRadius: theme.borderRadius, marginBottom: theme.spacing.lg, fontSize: '14px' }}>
            {notice}
          </div>
        )}

        <div style={{ display: 'flex', flexDirection: 'column', gap: theme.spacing.lg }}>
          {!isRecovery && <>
              <a
                href={GOOGLE_LOGIN_URL}
                data-testid="google-signin"
                onClick={handleGoogleClick}
                title={googleEnabled === false ? 'Google sign-in is not configured on the server' : undefined}
                style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '10px',
                  padding: '11px 20px', border: `1px solid ${theme.colors.border}`, borderRadius: theme.borderRadius,
                  color: theme.colors.text, textDecoration: 'none', fontWeight: 600, fontSize: '16px', background: 'white',
                  cursor: 'pointer', transition: 'all 0.2s',
                }}
              >
                <GoogleIcon />
                {isSignIn ? 'Sign in with Google' : 'Sign up with Google'}
              </a>
              <div style={{ display: 'flex', alignItems: 'center', gap: '12px', color: theme.colors.textMuted, fontSize: '12px' }}>
                <span style={{ flex: 1, height: 1, background: theme.colors.border }} />
                or
                <span style={{ flex: 1, height: 1, background: theme.colors.border }} />
              </div>
          </>}

          {mode === 'reset' ? null : isSignIn ? (
            <Input
              label="Username or email"
              name="identifier"
              autoComplete="username"
              placeholder="yourname or you@example.com"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              onKeyPress={handleKeyPress}
            />
          ) : (
            <Input
              label="Email"
              name="email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onKeyPress={handleKeyPress}
            />
          )}

          {mode !== 'forgot' && (
            <Input
              label={mode === 'reset' ? 'New password' : 'Password'}
              name="password"
              type="password"
              autoComplete={isSignIn ? 'current-password' : 'new-password'}
              placeholder={isSignIn ? 'Password' : '8+ characters, 1 uppercase, 1 digit'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyPress={handleKeyPress}
            />
          )}

          <button
            onClick={handleSubmit}
            disabled={loading}
            style={{
              width: '100%',
              padding: '12px 26px',
              fontSize: '18px',
              fontFamily: theme.fonts.barlowCondensed,
              fontWeight: 600,
              borderRadius: theme.borderRadius,
              cursor: loading ? 'not-allowed' : 'pointer',
              border: 'none',
              transition: 'all 0.2s',
              background: theme.colors.primary,
              color: 'white',
              opacity: loading ? 0.6 : 1,
            }}
          >
            {submitLabel}
          </button>

          <div style={{ fontSize: '13px', color: theme.colors.textMuted }}>
            {isSignIn ? (
              <>
                New here? <button type="button" style={linkStyle} onClick={() => switchMode('register')}>Create an account</button>
                {' · '}
                <button type="button" style={linkStyle} onClick={() => switchMode('forgot')}>Forgot password?</button>
              </>
            ) : isRecovery ? (
              <>Remembered it? <button type="button" style={linkStyle} onClick={() => switchMode('signin')}>Back to sign in</button></>
            ) : (
              <>Already have an account? <button type="button" style={linkStyle} onClick={() => switchMode('signin')}>Sign in</button></>
            )}
          </div>
        </div>
      </main>
    </div>
  );
};
