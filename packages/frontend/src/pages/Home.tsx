import React, { useState, useRef } from 'react';
import { Header, Button } from '../components';
import { theme } from '../theme';

interface HomeProps {
  onNavigate: (page: string) => void;
  onUpload: (file: File) => void;
  isAuthenticated?: boolean;
}

export const Home: React.FC<HomeProps> = ({ onNavigate, onUpload, isAuthenticated = false }) => {
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileSelect = (file: File) => {
    console.log('File selected:', file.name, file.type);
    onUpload(file);
  };

  const triggerFileInput = () => {
    console.log('triggerFileInput called');
    console.log('fileInputRef.current:', fileInputRef.current);
    console.log('document.getElementById(file-input):', document.getElementById('file-input'));

    const input = fileInputRef.current || document.getElementById('file-input') as HTMLInputElement;
    if (input) {
      console.log('Input found, calling click()');
      input.click();
    } else {
      console.log('Input NOT found!');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: `${theme.spacing.xxxl} ${theme.spacing.xxxl}` }}>
        <div style={{ maxWidth: '1120px', width: '100%', boxSizing: 'border-box' }}>
          <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
            Image and video upscaling
          </div>

          <h1 style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '64px', lineHeight: 1.02, letterSpacing: '-.015em', margin: `0 0 ${theme.spacing.lg}`, maxWidth: '820px' }}>
            Upscale Images & Videos with AI
          </h1>

          <p style={{ fontSize: '19px', maxWidth: '640px', margin: `0 0 ${theme.spacing.xxxl}`, color: theme.colors.textLight }}>
            Transform low-resolution media into stunning high-quality images and videos with powerful AI enhancement.
          </p>

          {/* Upload Area */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              if (e.dataTransfer.files?.length) {
                onUpload(e.dataTransfer.files[0]);
              }
            }}
            onClick={() => fileInputRef.current?.click()}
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
            <div style={{ width: '64px', height: '64px', border: `1px solid ${theme.colors.border}`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '28px', fontWeight: 300, color: theme.colors.primary }}>
              +
            </div>

            <div>
              <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '28px' }}>
                Drop images or videos here
              </div>
              <div style={{ color: theme.colors.textMuted, marginTop: theme.spacing.sm }}>
                or choose files from your device
              </div>
            </div>

            <div style={{ display: 'flex', gap: theme.spacing.md }}>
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
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: theme.spacing.xxxl, marginTop: theme.spacing.xxxl, fontSize: '14px', color: theme.colors.textLight }}>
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
