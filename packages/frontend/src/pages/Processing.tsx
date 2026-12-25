import React, { useState, useEffect } from 'react';
import toast from 'react-hot-toast';
import { formatEta } from './History';
import { Header, Button, ProgressBar } from '../components';
import { theme } from '../theme';
import { Job, jobsAPI } from '../services/api';

interface ProcessingProps {
  onNavigate: (page: string) => void;
  currentJob: Job | null;
  onJobUpdate?: (job: Job) => void;
  user?: { username: string; email: string } | null;
}

export const Processing: React.FC<ProcessingProps> = ({ onNavigate, currentJob, onJobUpdate, user }) => {
  const [progress, setProgress] = useState(currentJob?.progress_percentage || 0);
  const [elapsed, setElapsed] = useState(0);
  const [job, setJob] = useState(currentJob);

  useEffect(() => {
    if (!currentJob) return;

    setProgress(currentJob.progress_percentage);
    setJob(currentJob);
    if (currentJob.status === 'failed') return; // terminal: nothing left to poll, the error is shown below

    // Poll for job updates every 1 second
    const pollInterval = setInterval(async () => {
      try {
        const updatedJob = await jobsAPI.getJob(currentJob.id);
        setJob(updatedJob);
        setProgress(updatedJob.progress_percentage || 0);

        // Notify parent of job update
        if (onJobUpdate) {
          onJobUpdate(updatedJob);
        }

        // Auto-navigate to results when complete
        if (updatedJob.status === 'completed') {
          setTimeout(() => onNavigate('results'), 500);
        } else if (updatedJob.status === 'cancelled') {
          setTimeout(() => onNavigate('history'), 500);
        }
      } catch (error) {
        console.error('Failed to poll job status:', error);
      }
    }, 1000);

    const timer = setInterval(() => {
      setElapsed((e) => e + 1);
    }, 1000);

    return () => {
      clearInterval(pollInterval);
      clearInterval(timer);
    };
  }, [currentJob, onJobUpdate, onNavigate]);

  const steps = ['Queued', 'Analyzing input', 'Denoising', 'Upscaling', 'Face enhancement', 'Encoding output'];
  const currentStep = Math.floor((progress || 0) / 15);

  if (!currentJob) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
        <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={true} user={user} onNavigate={onNavigate} />
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: theme.spacing.xxxl, textAlign: 'center' }}>
          <p style={{ fontSize: '18px', marginBottom: theme.spacing.lg }}>No job in progress.</p>
          <Button onClick={() => onNavigate('home')}>Go back home</Button>
        </div>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 1024px) {
          .processing-main { padding: 48px 24px !important; }
          .processing-heading { font-size: 36px !important; }
        }
        @media (max-width: 768px) {
          .processing-main { padding: 32px 16px !important; }
          .processing-label { font-size: 12px !important; }
          .processing-heading { font-size: 28px !important; margin: 12px 0 20px !important; }
          .processing-info { font-size: 11px !important; margin-top: 12px !important; margin-bottom: 20px !important; }
          .processing-step { padding: 12px 0 !important; gap: 12px !important; font-size: 14px !important; }
        }
        @media (max-width: 480px) {
          .processing-main { padding: 24px 12px !important; }
          .processing-heading { font-size: 24px !important; }
          .processing-step { padding: 10px 0 !important; }
        }
      `}</style>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={true} user={user} onNavigate={onNavigate} />

      <main className="processing-main" style={{ maxWidth: '760px', width: '100%', margin: '0 auto', padding: `64px ${theme.spacing.xxxl}`, boxSizing: 'border-box' }}>
        <div className="processing-label" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180' }}>
          Processing · {job?.input_filename || currentJob?.input_filename}
        </div>

        <h2 className="processing-heading" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '44px', margin: `${theme.spacing.md} 0 ${theme.spacing.xxxl}` }}>
          Enhancing your file
        </h2>

        <ProgressBar percentage={progress} />

        <div className="processing-info" style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted, marginTop: theme.spacing.md, marginBottom: `${theme.spacing.xxxl} * 1.75` }}>
          Progress: {Math.round(progress)}% · Elapsed: {elapsed}s
          {job?.estimated_remaining_seconds != null && (job?.status === 'processing') && (
            <span data-testid="eta"> · About {formatEta(job.estimated_remaining_seconds)}</span>
          )}
          {' '}· Status: {job?.status || currentJob?.status}
        </div>
        {job && ['pending', 'queued', 'processing'].includes(job.status) && (
          <button
            data-testid="cancel-job"
            onClick={async () => {
              try {
                await jobsAPI.cancelJob(job.id);
                toast.success('Job cancelled. Your credits were refunded.');
                onNavigate('history');
              } catch (e) {
                toast.error(e instanceof Error ? e.message : 'Cancel failed');
              }
            }}
            style={{ background: 'transparent', border: `1px solid ${theme.colors.border}`, padding: '8px 16px', cursor: 'pointer', marginBottom: theme.spacing.xl }}
          >
            Cancel job
          </button>
        )}

        {/* Steps */}
        <div style={{ borderTop: `1px solid ${theme.colors.border}` }}>
          {steps.map((step, index) => (
            <div
              key={step}
              className="processing-step"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: theme.spacing.lg,
                padding: `${theme.spacing.lg} 0`,
                borderBottom: `1px solid ${theme.colors.border}`,
                color: index < currentStep ? theme.colors.text : theme.colors.textLight,
                opacity: index > currentStep ? 0.5 : 1,
              }}
            >
              <span
                style={{
                  width: '12px',
                  height: '12px',
                  border: `1px solid ${theme.colors.primary}`,
                  borderRadius: '2px',
                  background: index < currentStep ? theme.colors.primary : 'transparent',
                }}
              />
              <span style={{ flex: 1 }}>{step}</span>
              <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px' }}>
                {index < currentStep ? 'Done' : index === currentStep ? 'Processing...' : 'Waiting'}
              </span>
            </div>
          ))}
        </div>

        {/* Error state if failed */}
        {currentJob.status === 'failed' && (
          <div style={{ marginTop: theme.spacing.xxxl, border: `1px solid ${theme.colors.error}`, padding: `${theme.spacing.lg} ${theme.spacing.md}`, fontSize: '14px', color: theme.colors.error }}>
            <strong style={{ fontWeight: 600 }}>Error</strong> · {(job ?? currentJob).error_message || 'Unknown error'}
            <div style={{ marginTop: theme.spacing.md }}>
              <Button variant="secondary" size="sm" onClick={() => onNavigate('uploaded')}>
                Retry
              </Button>
            </div>
          </div>
        )}

        {/* Actions */}
        <div style={{ display: 'flex', gap: theme.spacing.md, marginTop: `${theme.spacing.xxxl} * 1.75` }}>
          <Button variant="secondary" onClick={() => onNavigate('home')}>
            Cancel
          </Button>
        </div>
      </main>
    </div>
  );
};
