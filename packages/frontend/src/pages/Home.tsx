import React, { useState, useRef } from 'react';
import { Header } from '../components';
import { theme } from '../theme';

interface HomeProps {
  onNavigate: (page: string) => void;
  onUpload: (file: File, addMore?: boolean) => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string } | null;
  onLogout?: () => void;
}

export const Home: React.FC<HomeProps> = ({ onNavigate, onUpload, isAuthenticated = false, user, onLogout }) => {
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileSelect = (file: File) => {
    onUpload(file);
  };

  // Several files at once: the first starts the list, the others are added to it
  const handleFiles = (files: FileList | File[]) => {
    Array.from(files).forEach((f, i) => onUpload(f, i > 0));
  };

  const openPicker = () => fileInputRef.current?.click();


  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 1024px) {
          .home-container { padding: 32px 24px !important; }
          .home-heading { font-size: 48px !important; }
          .home-subheading { font-size: 16px !important; }
          .home-upload-area { height: auto !important; min-height: 250px; }
          .home-upload-title { font-size: 20px !important; }
          .home-upload-buttons { flex-direction: column !important; }
          .home-upload-buttons label { width: 100%; }
          .home-upload-buttons div { width: 100%; }
          .home-info-grid { grid-template-columns: 1fr !important; gap: 24px !important; }
        }
        @media (max-width: 768px) {
          .home-container { padding: 24px 16px !important; }
          .home-heading { font-size: 36px !important; margin-bottom: 16px !important; }
          .home-subheading { font-size: 14px !important; }
          .home-upload-area { min-height: 200px; gap: 16px !important; }
          .home-upload-title { font-size: 18px !important; }
          .home-upload-icon { width: 48px !important; height: 48px !important; font-size: 20px !important; }
          .home-upload-subtitle { margin-top: 8px !important; font-size: 13px !important; }
          .home-info-grid { margin-top: 24px !important; }
        }
        @media (max-width: 480px) {
          .home-container { padding: 16px 12px !important; }
          .home-heading { font-size: 28px !important; margin-bottom: 12px !important; }
          .home-label { font-size: 12px !important; margin-bottom: 12px !important; }
          .home-subheading { font-size: 13px !important; margin-bottom: 24px !important; }
          .home-upload-area { min-height: 180px; padding: 20px !important; }
          .home-upload-title { font-size: 16px !important; }
          .home-upload-icon { width: 40px !important; height: 40px !important; font-size: 18px !important; }
          .home-upload-buttons div { padding: 10px 16px !important; font-size: 14px !important; }
        }
      `}</style>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />

      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: `${theme.spacing.xxxl} ${theme.spacing.xxxl}` }} className="home-container">
        <div style={{ maxWidth: '1120px', width: '100%', boxSizing: 'border-box' }}>
          <div className="home-label" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
            Image and video upscaling
          </div>

          <h1 className="home-heading" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '64px', lineHeight: 1.02, letterSpacing: '-.015em', margin: `0 0 ${theme.spacing.lg}`, maxWidth: '820px' }}>
            Upscale Images & Videos with AI
          </h1>

          <p className="home-subheading" style={{ fontSize: '19px', maxWidth: '640px', margin: `0 0 ${theme.spacing.xxxl}`, color: theme.colors.textLight }}>
            Transform low-resolution media into stunning high-quality images and videos with powerful AI enhancement.
          </p>

          {/* Upload Area */}
          <div
            className="home-upload-area"
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              if (e.dataTransfer.files?.length) handleFiles(e.dataTransfer.files);
            }}
            onClick={openPicker}
            onKeyDown={(e) => {
              if (e.target !== e.currentTarget) return;
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                openPicker();
              }
            }}
            role="button"
            tabIndex={0}
            aria-label="Upload images or videos: drop files here or press Enter to choose files"
            data-testid="home-dropzone"
            style={{
              position: 'relative',
              border: `1.5px dashed ${theme.colors.borderDark}`,
              height: '300px',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              gap: theme.spacing.lg,
              padding: theme.spacing.xxxl,
              textAlign: 'center',
              boxSizing: 'border-box',
              cursor: 'pointer',
              backgroundColor: dragActive ? theme.colors.primaryLight : 'transparent',
              transition: 'all 0.2s',
              borderRadius: theme.borderRadius,
            }}
          >
            <div className="home-upload-icon" style={{ width: '64px', height: '64px', border: `1px solid ${theme.colors.border}`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '28px', fontWeight: 300, color: theme.colors.primary }}>
              +
            </div>

            <div>
              <div className="home-upload-title" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '28px' }}>
                Drop images or videos here
              </div>
              <div className="home-upload-subtitle" style={{ color: theme.colors.textMuted, marginTop: theme.spacing.sm }}>
                or choose files from your device
              </div>
            </div>

            <input
              ref={fileInputRef}
              type="file"
              accept="image/*,video/*"
              multiple
              data-testid="home-file-input"
              style={{ display: 'none' }}
              onClick={(e) => e.stopPropagation()}
              onChange={(e) => {
                if (e.target.files?.length) handleFiles(e.target.files);
                e.target.value = '';
              }}
            />

            <div className="home-upload-buttons" onClick={(e) => e.stopPropagation()} style={{ display: 'flex', gap: theme.spacing.md }}>
              <label style={{ cursor: 'pointer' }}>
                <div style={{ background: theme.colors.primary, color: '#f2f2f3', border: 'none', padding: '13px 24px', borderRadius: theme.borderRadius, fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '17px', cursor: 'pointer', display: 'inline-block' }}>
                  Upload Image
                </div>
                <input
                  type="file"
                  accept="image/*"
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    if (e.target.files?.length) {
                      handleFileSelect(e.target.files[0]);
                    }
                  }}
                />
              </label>

              <label style={{ cursor: 'pointer' }}>
                <div style={{ background: 'transparent', color: '#1d1f20', border: `1px solid ${theme.colors.border}`, padding: '13px 24px', borderRadius: theme.borderRadius, fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '17px', cursor: 'pointer', display: 'inline-block' }}>
                  Upload Video
                </div>
                <input
                  type="file"
                  accept="video/*"
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    if (e.target.files?.length) {
                      handleFileSelect(e.target.files[0]);
                    }
                  }}
                />
              </label>
            </div>
          </div>

          {/* Info Grid */}
          <div className="home-info-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: theme.spacing.xxxl, marginTop: theme.spacing.xxxl, fontSize: '14px', color: theme.colors.textLight }}>
            <div>
              <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, color: theme.colors.text, marginBottom: theme.spacing.sm }}>
                Formats
              </div>
              <div>JPG, PNG, WebP, BMP, MP4, MOV, MKV, WebM</div>
            </div>
            <div>
              <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, color: theme.colors.text, marginBottom: theme.spacing.sm }}>
                Limits
              </div>
              <div>Max 5GB per file, up to 8K resolution</div>
            </div>
            <div>
              <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, color: theme.colors.text, marginBottom: theme.spacing.sm }}>
                Privacy
              </div>
              <div>Files deleted after 24 hours automatically</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
