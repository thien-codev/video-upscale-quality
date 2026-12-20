import React, { useEffect, useState } from 'react';
import { Header, Button, Input } from '../components';
import { theme } from '../theme';
import { adminAPI, AdminJob, AdminUser } from '../services/api';

interface AdminProps {
  onNavigate: (page: string) => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string; is_admin?: boolean } | null;
  onLogout?: () => void;
}

const cell: React.CSSProperties = { padding: '8px 10px', borderBottom: `1px solid ${theme.colors.border}`, fontSize: '13px', textAlign: 'left', verticalAlign: 'top' };
const head: React.CSSProperties = { ...cell, fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', color: theme.colors.textLight };
const sectionTitle: React.CSSProperties = { fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '24px', margin: `${theme.spacing.xxl} 0 ${theme.spacing.md}` };

export const Admin: React.FC<AdminProps> = ({ onNavigate, isAuthenticated = false, user, onLogout }) => {
  const [stats, setStats] = useState<{ users: number; jobs_by_status: Record<string, number>; credits_outstanding: number } | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [jobs, setJobs] = useState<AdminJob[]>([]);
  const [usersCursor, setUsersCursor] = useState<string | null>(null);
  const [jobsCursor, setJobsCursor] = useState<string | null>(null);
  const [jobFilter, setJobFilter] = useState('failed');
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [adjust, setAdjust] = useState<{ userId: string; amount: string; reason: string } | null>(null);

  const load = async (q = query, status = jobFilter) => {
    setError('');
    try {
      const [s, u, j] = await Promise.all([adminAPI.stats(), adminAPI.users(q), adminAPI.jobs(status)]);
      setStats(s);
      setUsers(u.items);
      setUsersCursor(u.next_cursor);
      setJobs(j.items);
      setJobsCursor(j.next_cursor);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load admin data');
    }
  };

  const loadMoreUsers = async () => {
    if (!usersCursor) return;
    try {
      const u = await adminAPI.users(query, usersCursor);
      setUsers((prev) => [...prev, ...u.items]);
      setUsersCursor(u.next_cursor);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load more users');
    }
  };

  const loadMoreJobs = async () => {
    if (!jobsCursor) return;
    try {
      const j = await adminAPI.jobs(jobFilter, jobsCursor);
      setJobs((prev) => [...prev, ...j.items]);
      setJobsCursor(j.next_cursor);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load more jobs');
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobFilter]);

  const submitAdjust = async () => {
    if (!adjust) return;
    const amount = parseFloat(adjust.amount);
    if (!amount || adjust.reason.trim().length < 3) {
      setError('Enter a non-zero amount and a reason (3+ characters).');
      return;
    }
    try {
      const r = await adminAPI.adjustCredits(adjust.userId, amount, adjust.reason.trim());
      setNotice(`Credits updated: ${r.balance_before} → ${r.balance_after}. Ledger row ${r.transaction_id.slice(0, 8)} written.`);
      setAdjust(null);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Credit adjustment failed');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="Admin" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />
      <main style={{ maxWidth: '1200px', width: '100%', margin: '0 auto', padding: `40px ${theme.spacing.xxl}`, boxSizing: 'border-box' }}>
        <h2 style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '40px' }}>Admin</h2>
        <p style={{ color: theme.colors.textLight }}>Users, jobs and credit adjustments for support.</p>

        {error && <div role="alert" style={{ background: '#ffe8e8', border: '1px solid #ff6b6b', color: '#c92a2a', padding: theme.spacing.md, margin: `${theme.spacing.lg} 0` }}>{error}</div>}
        {notice && <div role="status" style={{ background: '#e8f7ec', border: '1px solid #63b97a', color: '#1e6b33', padding: theme.spacing.md, margin: `${theme.spacing.lg} 0` }}>{notice}</div>}

        {stats && (
          <div data-testid="admin-stats" style={{ display: 'flex', gap: theme.spacing.xxl, marginTop: theme.spacing.xl, flexWrap: 'wrap' }}>
            <div><strong>{stats.users}</strong> users</div>
            {Object.entries(stats.jobs_by_status).map(([k, v]) => <div key={k}><strong>{v}</strong> {k}</div>)}
            <div><strong>{stats.credits_outstanding.toFixed(1)}</strong> credits outstanding</div>
          </div>
        )}

        <h3 style={sectionTitle}>Users</h3>
        <div style={{ display: 'flex', gap: theme.spacing.md, alignItems: 'flex-end', marginBottom: theme.spacing.md }}>
          <div style={{ flex: 1, maxWidth: 360 }}>
            <Input placeholder="Search email or username" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load(query)} />
          </div>
          <Button size="sm" onClick={() => load(query)}>Search</Button>
        </div>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead><tr>{['Email', 'Username', 'Provider', 'Credits', 'Jobs', 'Created', ''].map((h) => <th key={h} style={head}>{h}</th>)}</tr></thead>
          <tbody>
            {users.map((u) => (
              <React.Fragment key={u.id}>
                <tr>
                  <td style={cell}>{u.email}{u.is_admin && <span style={{ marginLeft: 6, fontSize: 11, color: theme.colors.primary }}>ADMIN</span>}</td>
                  <td style={cell}>{u.username}</td>
                  <td style={cell}>{u.auth_provider}</td>
                  <td style={cell}>{u.credits.toFixed(1)}</td>
                  <td style={cell}>{u.job_count}</td>
                  <td style={cell}>{new Date(u.created_at).toLocaleString()}</td>
                  <td style={cell}><Button size="sm" variant="secondary" onClick={() => setAdjust({ userId: u.id, amount: '', reason: '' })}>Adjust credits</Button></td>
                </tr>
                {adjust?.userId === u.id && (
                  <tr>
                    <td style={cell} colSpan={7}>
                      <div style={{ display: 'flex', gap: theme.spacing.md, alignItems: 'flex-end', flexWrap: 'wrap' }}>
                        <Input label="Amount (+/-)" name="amount" type="number" value={adjust.amount} onChange={(e) => setAdjust({ ...adjust, amount: e.target.value })} />
                        <div style={{ flex: 1, minWidth: 240 }}>
                          <Input label="Reason" name="reason" value={adjust.reason} onChange={(e) => setAdjust({ ...adjust, reason: e.target.value })} />
                        </div>
                        <Button size="sm" onClick={submitAdjust}>Apply</Button>
                        <Button size="sm" variant="secondary" onClick={() => setAdjust(null)}>Cancel</Button>
                      </div>
                    </td>
                  </tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
        {usersCursor && <div style={{ marginTop: theme.spacing.md }}><Button size="sm" variant="secondary" onClick={loadMoreUsers}>Load more users</Button></div>}

        <h3 style={sectionTitle}>Jobs</h3>
        <div style={{ display: 'flex', gap: theme.spacing.sm, marginBottom: theme.spacing.md }}>
          {['failed', 'processing', 'pending', 'completed', 'cancelled', ''].map((s) => (
            <Button key={s || 'all'} size="sm" variant={jobFilter === s ? 'primary' : 'secondary'} onClick={() => setJobFilter(s)}>{s || 'all'}</Button>
          ))}
        </div>
        {jobs.length === 0 ? (
          <p style={{ color: theme.colors.textMuted }}>No {jobFilter || ''} jobs.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead><tr>{['File', 'User', 'Type', 'Status', 'Progress', 'Credits', 'Error', 'Created'].map((h) => <th key={h} style={head}>{h}</th>)}</tr></thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td style={cell}>{j.input_filename}</td>
                  <td style={cell}>{j.user_email || 'anonymous'}</td>
                  <td style={cell}>{j.job_type}</td>
                  <td style={cell}>{j.status}</td>
                  <td style={cell}>{j.progress_percentage}%</td>
                  <td style={cell}>{j.credits_reserved}</td>
                  <td style={{ ...cell, maxWidth: 320, color: theme.colors.error, wordBreak: 'break-word' }}>{j.error_message}</td>
                  <td style={cell}>{new Date(j.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {jobsCursor && <div style={{ marginTop: theme.spacing.md }}><Button size="sm" variant="secondary" onClick={loadMoreJobs}>Load more jobs</Button></div>}
      </main>
    </div>
  );
};
