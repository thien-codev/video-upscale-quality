import React, { useState, useEffect } from 'react';
import { Header } from '../components';
import { theme } from '../theme';

interface UploadingProps {
  uploadedFile: File | null;
  onUploadComplete: () => void;
  isAuthenticated?: boolean;
  onNavigate: (page: string) => void;
  onSignIn: () => void;
}

export const Uploading: React.FC<UploadingProps> = ({
  uploadedFile,
  onUploadComplete,
  isAuthenticated = false,
  onNavigate,
  onSignIn,
}) => {
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (!uploadedFile) return;

    // Simulate file processing/loading
    const interval = setInterval(() => {
      setProgress((prev) => {
        if (prev >= 90) {
          clearInterval(interval);
          return 90;
        }
        return prev + Math.random() * 30;
      });
    }, 300);

    // Complete after file is processed
    const timer = setTimeout(() => {
      setProgress(100);
      setTimeout(() => {
        onUploadComplete();
      }, 500);
    }, 1500);

    return () => {
      clearInterval(interval);
      clearTimeout(timer);
    };
  }, [uploadedFile, onUploadComplete]);

  if (!uploadedFile) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
        <Header currentPage="Upscaler" onSignIn={onSignIn} isAuthenticated={isAuthenticated} onNavigate={onNavigate} />
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: theme.spacing.xxxl }}>
          <p>No file to upload</p>
        </div>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 768px) {
          .uploading-container { padding: 32px 16px !important; }
          .uploading-label { font-size: 12px !important; margin-bottom: 12px !important; }
          .uploading-heading { font-size: 36px !important; margin: 12px 0 20px !important; }
          .uploading-filename { font-size: 14px !important; }
        }
        @media (max-width: 480px) {
          .uploading-container { padding: 24px 12px !important; }
          .uploading-heading { font-size: 28px !important; }
        }
      `}</style>
      <Header currentPage="Upscaler" onSignIn={onSignIn} isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <div className="uploading-container" style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: theme.spacing.xxxl }}>
        <div style={{ maxWidth: '500px', width: '100%', textAlign: 'center' }}>
          <div className="uploading-label" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
            Uploading
          </div>

          <h2 className="uploading-heading" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '44px', margin: `${theme.spacing.md} 0 ${theme.spacing.xxxl}` }}>
            Preparing your file
          </h2>

          {/* Progress bar */}
          <div style={{ position: 'relative', height: '6px', background: '#e9e9ea', overflow: 'hidden', marginBottom: theme.spacing.lg, borderRadius: '3px' }}>
            <div
              style={{
                position: 'absolute',
                top: 0,
                bottom: 0,
                width: `${progress}%`,
                background: '#5980a6',
                transition: 'width 0.3s ease-out',
              }}
            />
          </div>

          <div style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted, marginBottom: theme.spacing.xxxl }}>
            {Math.round(progress)}%
          </div>

          <p className="uploading-filename" style={{ fontSize: '16px', color: theme.colors.textLight }}>
            {uploadedFile.name}
          </p>
          <p style={{ fontSize: '13px', color: theme.colors.textMuted, marginTop: theme.spacing.md }}>
            {(uploadedFile.size / (1024 * 1024)).toFixed(2)} MB
          </p>
        </div>
      </div>
    </div>
  );
};
