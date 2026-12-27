import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Header, Button } from '../components';
import { theme } from '../theme';
import { Job, jobsAPI } from '../services/api';
import { downloadFilename } from '../download';

interface HistoryProps {
  onNavigate: (page: string) => void;
  onOpenJob: (job: Job) => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string; is_admin?: boolean } | null;
  onLogout?: () => void;
}

const ACTIVE = ['pending', 'queued', 'processing'];

const STATUS_STYLE: Record<string, { bg: string; fg: string }> = {
  completed: { bg: '#e8f7ec', fg: '#1e6b33' },
  failed: { bg: '#ffe8e8', fg: '#c92a2a' },
  cancelled: { bg: '#eeeeee', fg: '#555555' },
  processing: { bg: '#eef6ff', fg: '#2f5f8f' },
  pending: { bg: '#fff7e0', fg: '#7a5a00' },
  queued: { bg: '#fff7e0', fg: '#7a5a00' },
};

export const formatEta = (seconds?: number | null): string => {
  if (seconds === null || seconds === undefined) return '';
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))}s left`;
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m left` : `${m}m ${s}s left`;
};

const cell: React.CSSProperties = { padding: '12px 10px', borderBottom: `1px solid ${theme.colors.border}`, fontSize: '14px', textAlign: 'left', verticalAlign: 'middle' };
const head: React.CSSProperties = { ...cell, fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', color: theme.colors.textLight };

export const History: React.FC<HistoryProps> = ({ onNavigate, onOpenJob, isAuthenticated = false, user, onLogout }) => {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  const load = useCallback(async () => {
    try {
      const list = (await jobsAPI.listJobs()).items;
      setJobs(list);
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load your jobs');
    }
  }, []);

  useEffect(() => {
    if (isAuthenticated) load();
  }, [isAuthenticated, load]);

  // Refresh while something is still running so progress and ETA move
  useEffect(() => {
    if (timer.current) window.clearTimeout(timer.current);
    if (jobs && jobs.some((j) => ACTIVE.includes(j.status))) {
      timer.current = window.setTimeout(load, 3000);
    }
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [jobs, load]);

  const download = async (job: Job) => {
    setBusyId(job.id);
    try {
      const { blob, contentDisposition } = await jobsAPI.downloadJobFile(job.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = downloadFilename(contentDisposition, job);
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Download failed');
    } finally {
      setBusyId(null);
    }
  };

  const cancel = async (job: Job) => {
    setBusyId(job.id);
    try {
      await jobsAPI.cancelJob(job.id);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cancel failed');
    } finally {
      setBusyId(null);
    }
  };

  let body: React.ReactNode;
  if (!isAuthenticated) {
    body = (
      <div data-testid="history-signin" style={{ padding: theme.spacing.xxl, border: `1px dashed ${theme.colors.border}`, textAlign: 'center' }}>
        <p style={{ marginBottom: theme.spacing.lg }}>Sign in to see your processing history.</p>
        <Button onClick={() => onNavigate('signin')}>Sign in</Button>
      </div>
    );
  } else if (error && jobs === null) {
    body = (
      <div role="alert" data-testid="history-error" style={{ background: '#ffe8e8', border: '1px solid #ff6b6b', color: '#c92a2a', padding: theme.spacing.lg }}>
        <p style={{ marginBottom: theme.spacing.md }}>Could not load your jobs: {error}</p>
        <Button size="sm" onClick={load}>Try again</Button>
      </div>
    );
  } else if (jobs === null) {
    body = <p style={{ color: theme.colors.textMuted }}>Loading…</p>;
  } else if (jobs.length === 0) {
    body = (
      <div data-testid="history-empty" style={{ padding: theme.spacing.xxl, border: `1px dashed ${theme.colors.border}`, textAlign: 'center' }}>
        <p style={{ marginBottom: theme.spacing.lg }}>No jobs yet. Upscaled images and videos will show up here.</p>
        <Button onClick={() => onNavigate('home')}>Upload a file</Button>
      </div>
    );
  } else {
    body = (
      <>
        {error && <div role="alert" style={{ color: theme.colors.error, marginBottom: theme.spacing.md }}>{error}</div>}
        <style>{`
          @media (max-width: 640px) {
            .history-table, .history-table tbody { display: block; width: 100%; }
            .history-table thead { display: none; }
            .history-table tr { display: block; border: 1px solid ${theme.colors.border}; border-radius: 4px; margin-bottom: 12px; padding: 4px 0; }
            .history-table td { display: block; border-bottom: none !important; max-width: none !important; min-width: 0 !important; padding: 6px 12px !important; }
            .history-main { padding: 24px 12px !important; }
          }
        `}</style>
        <table className="history-table" data-testid="history-table" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>{['File', 'Type', 'Status', 'Progress', 'Created', ''].map((h) => <th key={h} style={head}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {jobs.map((job) => {
              const st = STATUS_STYLE[job.status] || STATUS_STYLE.pending;
              const active = ACTIVE.includes(job.status);
              return (
                <tr key={job.id} data-testid="history-row">
                  <td style={{ ...cell, maxWidth: 280, wordBreak: 'break-word', overflowWrap: 'anywhere' }}>{job.input_filename}</td>
                  <td style={cell}>{job.input_file_type}</td>
                  <td style={cell}>
                    <span style={{ background: st.bg, color: st.fg, padding: '2px 8px', borderRadius: 10, fontSize: 12, fontWeight: 600 }}>{job.status}</span>
                    {job.status === 'failed' && job.error_message && (
                      <div style={{ fontSize: 12, color: theme.colors.error, marginTop: 4, maxWidth: 260 }}>{job.error_message.slice(0, 120)}</div>
                    )}
                  </td>
                  <td style={{ ...cell, minWidth: 160 }}>
                    <div style={{ height: 6, background: theme.colors.background, borderRadius: 3, overflow: 'hidden' }}>
                      <div style={{ width: `${job.progress_percentage || 0}%`, height: '100%', background: job.status === 'failed' ? theme.colors.error : theme.colors.primary }} />
                    </div>
                    <div style={{ fontSize: 12, color: theme.colors.textMuted, marginTop: 4 }}>
                      {job.progress_percentage || 0}%{active && job.estimated_remaining_seconds != null ? ` · ${formatEta(job.estimated_remaining_seconds)}` : ''}
                    </div>
                  </td>
                  <td style={cell}>{new Date(job.created_at + (job.created_at.endsWith('Z') ? '' : 'Z')).toLocaleString()}</td>
                  <td style={{ ...cell, whiteSpace: 'nowrap' }}>
                    {job.status === 'completed' && (
                      <div style={{ display: 'flex', gap: 8 }}>
                        <Button size="sm" variant="secondary" onClick={() => onOpenJob(job)}>Open</Button>
                        <Button size="sm" disabled={busyId === job.id} onClick={() => download(job)}>{busyId === job.id ? 'Downloading…' : 'Download'}</Button>
                      </div>
                    )}
                    {active && (
                      <Button size="sm" variant="secondary" disabled={busyId === job.id} onClick={() => cancel(job)}>Cancel</Button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="History" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />
      <main className="history-main" style={{ maxWidth: '1120px', width: '100%', margin: '0 auto', padding: `48px ${theme.spacing.xxl}`, boxSizing: 'border-box' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: theme.spacing.xl }}>
          <h2 style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '40px' }}>History</h2>
          {isAuthenticated && jobs && <Button size="sm" variant="secondary" onClick={load}>Refresh</Button>}
        </div>
        {body}
      </main>
    </div>
  );
};
