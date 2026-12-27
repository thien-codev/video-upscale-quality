import React, { useState } from 'react';
import { Button, Input } from './index';
import { theme } from '../theme';
import { authAPI } from '../services/api';

interface Props {
  user: { email: string; email_verified?: boolean; auth_provider?: string } | null | undefined;
}

// Settings section: email confirmation status and change password
export const AccountSecurity: React.FC<Props> = ({ user }) => {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [verifyNote, setVerifyNote] = useState('');

  if (!user) return null;

  const changePassword = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await authAPI.changePassword(current, next);
      setCurrent('');
      setNext('');
      setMessage({ ok: true, text: 'Password changed.' });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : 'Could not change the password' });
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    try {
      setVerifyNote(await authAPI.resendVerification());
    } catch (e) {
      setVerifyNote(e instanceof Error ? e.message : 'Could not send the email');
    }
  };

  return (
    <section data-testid="account-security" className="account-security" style={{ border: `1px solid ${theme.colors.border}`, borderRadius: theme.borderRadius, padding: theme.spacing.xxl, marginBottom: theme.spacing.xxxl }}>
      <h2 style={{ fontSize: '18px', fontWeight: 600, marginBottom: theme.spacing.md }}>Account</h2>
      <div style={{ fontSize: '14px', marginBottom: theme.spacing.xl }}>
        {user.email} ·{' '}
        {user.email_verified ? (
          <span data-testid="email-verified" style={{ color: theme.colors.success, fontWeight: 600 }}>Email confirmed</span>
        ) : (
          <>
            <span data-testid="email-unverified" style={{ color: '#7a5a00', fontWeight: 600 }}>Email not confirmed</span>{' '}
            <button type="button" onClick={resend} style={{ background: 'none', border: 'none', color: '#416180', textDecoration: 'underline', cursor: 'pointer', padding: 0 }}>
              Resend confirmation email
            </button>
            {verifyNote && <div style={{ fontSize: 13, color: theme.colors.textMuted, marginTop: 4 }}>{verifyNote}</div>}
          </>
        )}
      </div>

      <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: theme.spacing.md }}>Change password</h3>
      {user.auth_provider === 'google' && !current && (
        <p style={{ fontSize: 13, color: theme.colors.textMuted, marginBottom: theme.spacing.md }}>
          You sign in with Google. To add a password, use “Forgot password?” on the sign-in page.
        </p>
      )}
      <style>{`
        @media (max-width: 640px) {
          .account-security { padding: 16px !important; }
          .account-security .password-grid { grid-template-columns: minmax(0, 1fr) !important; }
          .account-security label, .account-security input { min-width: 0; width: 100%; box-sizing: border-box; }
        }
      `}</style>
      <div className="password-grid" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: theme.spacing.md, alignItems: 'end', maxWidth: 720 }}>
        <Input label="Current password" name="current_password" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        <Input label="New password" name="new_password" type="password" autoComplete="new-password" placeholder="8+ characters, 1 uppercase, 1 digit" value={next} onChange={(e) => setNext(e.target.value)} />
        <Button onClick={changePassword} disabled={busy || !current || !next}>{busy ? 'Saving…' : 'Change'}</Button>
      </div>
      {message && (
        <div role={message.ok ? 'status' : 'alert'} style={{ marginTop: theme.spacing.md, fontSize: 14, color: message.ok ? theme.colors.success : theme.colors.error }}>
          {message.text}
        </div>
      )}
    </section>
  );
};
