import React, { useState } from 'react';
import { Header, Button, Input } from '../components';
import { theme } from '../theme';
import { authAPI } from '../services/api';

interface SignInProps {
  onNavigate: (page: string) => void;
  onLogin: () => void;
}

export const SignIn: React.FC<SignInProps> = ({ onNavigate, onLogin }) => {
  const [email, setEmail] = useState('test@example.com');
  const [password, setPassword] = useState('TestPassword123');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSignIn = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await authAPI.login(email, password);
      localStorage.setItem('token', response.access_token);
      onLogin();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleSignIn();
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
          Sign in
        </h2>

        <p className="signin-desc" style={{ margin: `0 0 ${theme.spacing.xxxl}`, color: theme.colors.textLight }}>
          Sign in to keep your results and see your processing history.
        </p>

        {error && (
          <div style={{ background: '#ffe8e8', border: '1px solid #ff6b6b', color: '#c92a2a', padding: theme.spacing.md, borderRadius: theme.borderRadius, marginBottom: theme.spacing.lg, fontSize: '14px' }}>
            {error}
          </div>
        )}

        <div style={{ display: 'flex', flexDirection: 'column', gap: theme.spacing.lg }}>
          <Input
            label="Email"
            type="email"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            onKeyPress={handleKeyPress}
          />

          <Input
            label="Password"
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            onKeyPress={handleKeyPress}
          />

          <Button size="lg" onClick={handleSignIn} disabled={loading} style={{ opacity: loading ? 0.6 : 1 }}>
            {loading ? 'Signing in...' : 'Sign in'}
          </Button>

          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', color: theme.colors.textMuted }}>
            <span>New here? Create an account</span>
            <span>Forgot password?</span>
          </div>
        </div>

        <div className="signin-demo" style={{ marginTop: theme.spacing.xxxl, padding: theme.spacing.lg, background: '#f0f7ff', borderRadius: theme.borderRadius, fontSize: '12px', color: theme.colors.textMuted }}>
          <strong style={{ color: theme.colors.text, fontWeight: 600 }}>Demo credentials:</strong>
          <div>Email: test@example.com</div>
          <div>Password: TestPassword123</div>
        </div>
      </main>
    </div>
  );
};
