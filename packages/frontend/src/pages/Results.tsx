import React, { useState } from 'react';
import { Header, Button, SegmentControl } from '../components';
import { theme } from '../theme';
import { Job, jobsAPI } from '../services/api';

interface ResultsProps {
  onNavigate: (page: string) => void;
  currentJob: Job | null;
  onLogout: () => void;
}

export const Results: React.FC<ResultsProps> = ({ onNavigate, currentJob, onLogout }) => {
  const [viewMode, setViewMode] = useState('Slider');
  const [downloading, setDownloading] = useState(false);

  if (!currentJob) {
    return (
      <div style={{ padding: theme.spacing.xxxl, textAlign: 'center' }}>
        <p>No job completed. <a onClick={() => onNavigate('home')} style={{cursor: 'pointer'}}>Go back home</a></p>
      </div>
    );
  }

  const handleDownload = async () => {
    setDownloading(true);
    try {
      const blob = await jobsAPI.downloadJob(currentJob.id);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${currentJob.input_filename.split('.')[0]}_upscaled.${currentJob.input_file_type}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      alert('Download failed: ' + (error instanceof Error ? error.message : 'Unknown error'));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={true} onLogout={onLogout} onNavigate={onNavigate} />

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 340px', flex: 1, minHeight: 0 }}>
        {/* Center - Preview */}
        <section style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderBottom: `1px solid ${theme.colors.border}` }}>
            <SegmentControl options={['Slider', 'Side by side']} value={viewMode} onChange={setViewMode} />
            <div style={{ flex: 1 }} />
            <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
              8192×6144 → 32768×24576 · 4x
            </span>
          </div>

          <div style={{ flex: 1, background: '#1d2d3d', padding: theme.spacing.xxxl, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <div style={{ position: 'relative', width: '100%', maxWidth: '820px', aspectRatio: '4/3', overflow: 'hidden', borderRadius: theme.borderRadius }}>
              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  background: 'repeating-linear-gradient(45deg, #d6ebff 0 6px, #eef6ff 6px 12px)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: '#416180',
                  fontSize: '12px',
                }}
              >
                [Original]
              </div>

              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  background: 'repeating-linear-gradient(-45deg, #416180 0 4px, #2c455d 4px 12px)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: '#eef6ff',
                  fontSize: '12px',
                  clipPath: 'inset(0 0 0 50%)',
                }}
              >
                [Enhanced]
              </div>

              <div style={{ position: 'absolute', top: 0, bottom: 0, left: '50%', width: '2px', background: '#f2f2f3' }}>
                <div
                  style={{
                    position: 'absolute',
                    top: '50%',
                    left: '-17px',
                    width: '34px',
                    height: '34px',
                    marginTop: '-17px',
                    background: '#f2f2f3',
                    border: `1px solid ${theme.colors.primary}`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: theme.colors.text,
                    fontWeight: 600,
                    borderRadius: '50%',
                  }}
                >
                  ⇆
                </div>
              </div>

              <span style={{ position: 'absolute', top: '12px', left: '12px', background: 'rgba(29,31,32,0.7)', color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px' }}>
                Original
              </span>

              <span style={{ position: 'absolute', top: '12px', right: '12px', background: theme.colors.primary, color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px' }}>
                Enhanced
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderTop: `1px solid ${theme.colors.border}`, flexWrap: 'wrap' }}>
            <div style={{ fontSize: '14px', color: theme.colors.textLight }}>
              <strong style={{ color: theme.colors.text, fontWeight: 600 }}>Done</strong> · {currentJob.input_filename} processed
            </div>
            <div style={{ flex: 1 }} />
            <Button variant="secondary">Share</Button>
            <Button onClick={handleDownload} disabled={downloading}>
              {downloading ? 'Downloading...' : 'Download'}
            </Button>
          </div>
        </section>

        {/* Right Sidebar - Metadata */}
        <aside style={{ borderLeft: `1px solid ${theme.colors.border}`, padding: theme.spacing.xxxl, display: 'flex', flexDirection: 'column', gap: `${theme.spacing.xxxl} * 1.25` }}>
          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, marginBottom: theme.spacing.md }}>
              Job Info
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', borderTop: `1px solid ${theme.colors.border}`, fontSize: '14px' }}>
              <div style={{ padding: `${theme.spacing.md} 0`, borderBottom: `1px solid ${theme.colors.border}`, color: theme.colors.textMuted }}>
                File
              </div>
              <div style={{ padding: `${theme.spacing.md} 0`, borderBottom: `1px solid ${theme.colors.border}`, fontFamily: theme.fonts.mono, fontSize: '12px', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {currentJob.input_filename}
              </div>

              <div style={{ padding: `${theme.spacing.md} 0`, borderBottom: `1px solid ${theme.colors.border}`, color: theme.colors.textMuted }}>
                Status
              </div>
              <div style={{ padding: `${theme.spacing.md} 0`, borderBottom: `1px solid ${theme.colors.border}`, fontFamily: theme.fonts.mono }}>
                <span style={{ background: '#c3fad3', color: '#2f8559', padding: '2px 6px', borderRadius: '3px' }}>
                  {currentJob.status}
                </span>
              </div>

              <div style={{ padding: `${theme.spacing.md} 0`, borderBottom: `1px solid ${theme.colors.border}`, color: theme.colors.textMuted }}>
                Type
              </div>
              <div style={{ padding: `${theme.spacing.md} 0`, borderBottom: `1px solid ${theme.colors.border}`, fontFamily: theme.fonts.mono }}>
                {currentJob.job_type}
              </div>

              <div style={{ padding: `${theme.spacing.md} 0`, color: theme.colors.textMuted }}>
                ID
              </div>
              <div style={{ padding: `${theme.spacing.md} 0`, fontFamily: theme.fonts.mono, fontSize: '11px', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {currentJob.id.substring(0, 8)}...
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: theme.spacing.md, marginTop: 'auto' }}>
            <Button size="lg" onClick={handleDownload} disabled={downloading} style={{ width: '100%' }}>
              {downloading ? 'Downloading...' : 'Download Result'}
            </Button>
            <Button variant="secondary" onClick={() => onNavigate('home')}>
              Process another
            </Button>
            <button
              onClick={onLogout}
              style={{
                background: 'transparent',
                border: 0,
                padding: theme.spacing.md,
                cursor: 'pointer',
                fontSize: '14px',
                color: '#416180',
              }}
            >
              Sign out
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
};
