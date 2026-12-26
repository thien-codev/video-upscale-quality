import { FACE_ENHANCE_AVAILABLE } from '../features';
import React, { useRef, useState, useEffect } from 'react';
import { Header, Button, Thumbnail } from '../components';
import { theme } from '../theme';
import { jobsAPI } from '../services/api';
import toast from 'react-hot-toast';

interface UploadedFileData {
  file: File;
  url: string;
  mediaType: string;
}

interface UploadedProps {
  onNavigate: (page: string) => void;
  uploadedFiles: UploadedFileData[];
  selectedFileIndex: number;
  onSelectFile: (index: number) => void;
  onAddMore: (file: File) => void;
  settings: {
    scale: string;
    denoise: number;
    sharpening: number;
    faceEnhance: boolean;
    format: string;
  };
  onSettingsChange: (settings: any) => void;
  onEnhance: () => void;
  isAuthenticated?: boolean;
  onLogout?: () => void;
  notice?: string | null;
  onDismissNotice?: () => void;
  user?: { username: string; email: string } | null;
}

export const Uploaded: React.FC<UploadedProps> = ({
  onNavigate,
  uploadedFiles,
  selectedFileIndex,
  onSelectFile,
  onAddMore,
  settings,
  onSettingsChange,
  onEnhance,
  isAuthenticated = false,
  onLogout,
  notice,
  onDismissNotice,
  user,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [creditsBalance, setCreditsBalance] = useState<number>(0);
  const [estimatedCredits, setEstimatedCredits] = useState<number>(0);
  const [, setIsLoadingCredits] = useState(false);

  // Fetch user's credit balance
  useEffect(() => {
    if (!isAuthenticated) return;

    const fetchCredits = async () => {
      try {
        setIsLoadingCredits(true);
        const data = await jobsAPI.getCreditsWallet();
        setCreditsBalance(data.total_credits);
      } catch (error) {
        console.error('Failed to fetch credits:', error);
      } finally {
        setIsLoadingCredits(false);
      }
    };

    fetchCredits();
  }, [isAuthenticated]);

  // Estimate credits whenever settings change
  useEffect(() => {
    if (!uploadedFiles || uploadedFiles.length === 0) return;

    const selectedFile = uploadedFiles[selectedFileIndex];
    if (!selectedFile) return;

    const estimateCredits = async () => {
      try {
        const fileSizeMB = selectedFile.file.size / (1024 * 1024);
        const scaleNum = parseInt(settings.scale) || 4;

        const data = await jobsAPI.estimateCredits(
          fileSizeMB,
          scaleNum,
          selectedFile.mediaType === 'Video' ? 'video' : 'image',
          settings.denoise,
          settings.sharpening,
          FACE_ENHANCE_AVAILABLE && settings.faceEnhance
        );
        setEstimatedCredits(data.credits_required);
      } catch (error) {
        console.error('Failed to estimate credits:', error);
      }
    };

    estimateCredits();
  }, [uploadedFiles, selectedFileIndex, settings]);

  if (!uploadedFiles || uploadedFiles.length === 0) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
        <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: theme.spacing.xxxl }}>
          <p>No file uploaded</p>
        </div>
      </div>
    );
  }

  const selectedFile = uploadedFiles[selectedFileIndex];
  if (!selectedFile) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
        <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: theme.spacing.xxxl }}>
          <p>No file selected</p>
        </div>
      </div>
    );
  }

  const fileSize = (selectedFile.file.size / (1024 * 1024)).toFixed(2);
  const previewUrl = selectedFile.url;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        input[type="range"] {
          width: 100%;
          height: 6px;
          border-radius: 3px;
          outline: none;
          accent-color: #5980a6;
        }

        @media (max-width: 1280px) {
          .uploaded-layout { grid-template-columns: 220px minmax(0, 1fr) 280px !important; }
        }
        @media (max-width: 1024px) {
          .uploaded-layout { grid-template-columns: 200px minmax(0, 1fr) 240px !important; }
          .uploaded-left-sidebar { padding: 16px 12px !important; }
          .uploaded-right-sidebar { padding: 16px 12px !important; }
        }
        @media (max-width: 768px) {
          .uploaded-layout { grid-template-columns: 1fr !important; }
          .uploaded-left-sidebar {
            border-right: none !important;
            border-bottom: 1px solid #e5e7eb !important;
            padding: 16px 12px !important;
            order: 1;
            max-height: 180px;
          }
          .uploaded-section {
            border: none !important;
            order: 2;
          }
          .uploaded-right-sidebar {
            border-left: none !important;
            border-top: 1px solid #e5e7eb !important;
            padding: 16px 12px !important;
            order: 3;
            max-height: 300px;
            overflow-y: auto;
          }
          .uploaded-buttons-group { flex-direction: column !important; }
          .uploaded-buttons-group button, .uploaded-buttons-group label { width: 100%; }
        }
        @media (max-width: 480px) {
          .uploaded-layout { grid-template-columns: 1fr !important; }
          .uploaded-left-sidebar {
            padding: 12px 8px !important;
            max-height: 150px;
          }
          .uploaded-right-sidebar {
            padding: 12px 8px !important;
            max-height: 250px;
          }
        }
      `}</style>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />

      <div className="uploaded-layout" style={{ display: 'grid', gridTemplateColumns: 'minmax(200px, 260px) minmax(0, 1fr) minmax(240px, 320px)', flex: 1, minHeight: 0, gap: 0 }}>
        {/* Left Sidebar - Files */}
        <aside className="uploaded-left-sidebar" style={{ borderRight: `1px solid ${theme.colors.border}`, padding: `${theme.spacing.xxxl} ${theme.spacing.lg}`, display: 'flex', flexDirection: 'column', gap: theme.spacing.lg, minHeight: 0 }}>
          <div style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '14px', color: theme.colors.textMuted, flexShrink: 0 }}>
            Files · {uploadedFiles.length}
          </div>

          {/* Files List - Scrollable */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: theme.spacing.md, flex: 1, overflow: 'auto', minHeight: 0 }}>
            {uploadedFiles.map((fileData, index) => (
              <div
                key={index}
                onClick={() => onSelectFile(index)}
                style={{
                  border: `1px solid ${selectedFileIndex === index ? theme.colors.primary : theme.colors.border}`,
                  padding: theme.spacing.md,
                  display: 'flex',
                  gap: theme.spacing.md,
                  alignItems: 'center',
                  cursor: 'pointer',
                  backgroundColor: selectedFileIndex === index ? theme.colors.primaryLight : 'transparent',
                  transition: 'all 0.2s',
                  flexShrink: 0,
                }}
              >
                <Thumbnail />
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: '14px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {fileData.file.name}
                  </div>
                  <div style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                    {(fileData.file.size / (1024 * 1024)).toFixed(2)}MB
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Add more button - Fixed at bottom */}
          <Button
            variant="secondary"
            size="sm"
            style={{
              background: 'transparent',
              border: '2px dashed #d1d5db',
              borderRadius: '4px',
              padding: '10px 16px',
              cursor: 'pointer',
              fontFamily: 'Barlow Condensed, sans-serif',
              fontWeight: 600,
              fontSize: '14px',
              color: '#1d1f20',
              transition: 'all 0.2s',
              flexShrink: 0,
            }}
            onClick={() => fileInputRef.current?.click()}
          >
            + Add more
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*,video/*"
            multiple
            data-testid="add-more-input"
            style={{ display: 'none' }}
            onChange={(e) => {
              Array.from(e.target.files || []).forEach((f) => onAddMore(f));
              e.target.value = '';
            }}
          />

          {/* Selected file info - Fixed at bottom */}
          <div style={{ fontSize: '13px', color: theme.colors.textMuted, flexShrink: 0 }}>
            Selected: {selectedFile.mediaType} · {fileSize}MB
          </div>
        </aside>

        {/* Center - Preview */}
        <section className="uploaded-section" style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderBottom: `1px solid ${theme.colors.border}` }}>
            <span style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '14px', color: theme.colors.textMuted }}>Original</span>
          </div>

          <div style={{ flex: 1, background: '#1d2d3d', padding: theme.spacing.xxxl, display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'auto' }}>
            <div style={{ position: 'relative', width: '100%', maxWidth: '820px', aspectRatio: selectedFile.mediaType === 'Video' ? '16/9' : '4/3', overflow: 'hidden', borderRadius: theme.borderRadius }}>
              {selectedFile.mediaType === 'Video' ? (
                <video
                  src={previewUrl}
                  controls
                  style={{
                    width: '100%',
                    height: '100%',
                    objectFit: 'contain',
                  }}
                />
              ) : (
                <img
                  src={previewUrl}
                  alt="Original"
                  draggable={false}
                  style={{
                    width: '100%',
                    height: '100%',
                    objectFit: 'contain',
                  }}
                />
              )}
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.md, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderTop: `1px solid ${theme.colors.border}`, flexWrap: 'wrap', justifyContent: 'space-between', minHeight: '48px' }}>
            <div style={{ fontSize: '14px', color: theme.colors.textLight, minWidth: 'auto' }}>
              <strong style={{ color: theme.colors.text, fontWeight: 600 }}>Ready</strong> · 1 file
            </div>
          </div>
        </section>

        {/* Right Sidebar - Settings */}
        <aside className="uploaded-right-sidebar" style={{ borderLeft: `1px solid ${theme.colors.border}`, padding: `${theme.spacing.md} ${theme.spacing.lg} ${theme.spacing.xxxl}`, display: 'flex', flexDirection: 'column', gap: theme.spacing.lg, overflow: 'auto' }}>
          {/* Media Type - Read Only */}
          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '12px', color: theme.colors.textMuted, marginBottom: theme.spacing.sm, textTransform: 'uppercase' }}>
              Media Type
            </div>
            <div style={{ padding: `${theme.spacing.sm} ${theme.spacing.md}`, border: `1px solid ${theme.colors.border}`, borderRadius: theme.borderRadius, background: theme.colors.background, fontWeight: 600, fontSize: '13px', color: theme.colors.text }}>
              {selectedFile.mediaType}
            </div>
          </div>

          {/* Upscaling Factor */}
          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '12px', color: theme.colors.textMuted, marginBottom: theme.spacing.sm, textTransform: 'uppercase' }}>
              Upscaling Factor
            </div>
            <div className="uploaded-buttons-group" style={{ display: 'flex', gap: theme.spacing.sm }}>
              {(selectedFile.mediaType === 'Video' ? ['2x', '3x', '4x'] : ['2x', '4x', '8x']).map((scale) => (
                <button
                  key={scale}
                  onClick={() => onSettingsChange({ scale })}
                  style={{
                    flex: 1,
                    padding: `${theme.spacing.sm} ${theme.spacing.md}`,
                    border: `1px solid ${theme.colors.border}`,
                    background: settings.scale === scale ? theme.colors.primary : 'transparent',
                    color: settings.scale === scale ? '#f2f2f3' : theme.colors.text,
                    borderRadius: theme.borderRadius,
                    cursor: 'pointer',
                    fontWeight: 600,
                    fontSize: '13px',
                  }}
                >
                  {scale}
                </button>
              ))}
            </div>
          </div>

          {/* Denoising */}
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: theme.spacing.sm }}>
              <strong style={{ fontWeight: 600, fontSize: '14px' }}>Denoising</strong>
              <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                {settings.denoise}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              value={settings.denoise}
              onChange={(e) => onSettingsChange({ denoise: parseInt(e.target.value) })}
              style={{ width: '100%' }}
            />
          </div>

          {/* Sharpening */}
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: theme.spacing.sm }}>
              <strong style={{ fontWeight: 600, fontSize: '14px' }}>Sharpening</strong>
              <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                {settings.sharpening}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              value={settings.sharpening}
              onChange={(e) => onSettingsChange({ sharpening: parseInt(e.target.value) })}
              style={{ width: '100%' }}
            />
          </div>

          {/* Face Enhancement: hidden until a processor implements it (issue #9) */}
          {FACE_ENHANCE_AVAILABLE && (
          <button
            onClick={() => onSettingsChange({ faceEnhance: !settings.faceEnhance })}
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: theme.spacing.md,
              background: 'transparent',
              border: `1px solid ${theme.colors.border}`,
              padding: `${theme.spacing.md} ${theme.spacing.md}`,
              cursor: 'pointer',
              fontSize: '14px',
              textAlign: 'left',
            }}
          >
            <div>
              <strong style={{ fontWeight: 600, display: 'block' }}>Face Enhancement</strong>
              <span style={{ fontSize: '12px', color: theme.colors.textMuted }}>Apply to detected faces</span>
            </div>
            <span style={{ fontFamily: theme.fonts.mono, color: '#416180', marginLeft: 'auto' }}>
              {settings.faceEnhance ? 'On' : 'Off'}
            </span>
          </button>
          )}

          {/* Output Format */}
          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '12px', color: theme.colors.textMuted, marginBottom: theme.spacing.sm, textTransform: 'uppercase' }}>
              Output Format
            </div>
            <div className="uploaded-buttons-group" style={{ display: 'flex', gap: theme.spacing.sm, flexWrap: 'wrap' }}>
              {(selectedFile.mediaType === 'Video' ? ['MP4', 'WebM', 'MOV'] : ['PNG', 'JPG', 'WEBP']).map((format) => (
                <button
                  key={format}
                  onClick={() => onSettingsChange({ format })}
                  style={{
                    flex: 1,
                    minWidth: '70px',
                    padding: `${theme.spacing.sm} ${theme.spacing.md}`,
                    border: `1px solid ${theme.colors.border}`,
                    background: settings.format === format ? theme.colors.primary : 'transparent',
                    color: settings.format === format ? '#f2f2f3' : theme.colors.text,
                    borderRadius: theme.borderRadius,
                    cursor: 'pointer',
                    fontWeight: 600,
                    fontSize: '13px',
                  }}
                >
                  {format}
                </button>
              ))}
            </div>
          </div>

          {/* Credits Display - Show for everyone */}
          <div
            style={{
              borderTop: `1px solid ${theme.colors.border}`,
              paddingTop: theme.spacing.md,
              marginBottom: theme.spacing.md,
            }}
          >
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                marginBottom: theme.spacing.sm,
                fontSize: '13px',
                color: theme.colors.textMuted,
              }}
            >
              <span style={{ fontWeight: 600 }}>This job will cost:</span>
              <span
                style={{
                  fontWeight: 600,
                  fontSize: '14px',
                  color: theme.colors.primary,
                }}
              >
                {estimatedCredits} credits
              </span>
            </div>

            {/* Show balance only if logged in */}
            {isAuthenticated && (
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  marginBottom: theme.spacing.md,
                  fontSize: '13px',
                }}
              >
                <span style={{ color: theme.colors.textMuted }}>Your balance:</span>
                <span
                  style={{
                    fontWeight: 600,
                    color: creditsBalance >= estimatedCredits ? theme.colors.primary : theme.colors.error,
                  }}
                >
                  {creditsBalance.toFixed(1)} credits
                </span>
              </div>
            )}

            {/* Warning if insufficient credits (only show if logged in) */}
            {isAuthenticated && estimatedCredits > creditsBalance && (
              <div
                style={{
                  backgroundColor: '#fff3cd',
                  color: '#856404',
                  padding: `${theme.spacing.sm} ${theme.spacing.md}`,
                  borderRadius: theme.borderRadius,
                  fontSize: '12px',
                  marginBottom: theme.spacing.md,
                  textAlign: 'center',
                }}
              >
                Insufficient credits for this operation
              </div>
            )}
          </div>

          <div style={{ flex: 1 }} />

          {notice && (
            <div
              role="status"
              data-testid="export-notice"
              style={{
                backgroundColor: '#fff3cd',
                color: '#856404',
                padding: `${theme.spacing.sm} ${theme.spacing.md}`,
                borderRadius: theme.borderRadius,
                fontSize: '13px',
                marginBottom: theme.spacing.md,
                display: 'flex',
                gap: theme.spacing.sm,
                alignItems: 'center',
              }}
            >
              <span style={{ flex: 1 }}>
                {notice}{' '}
                <a onClick={() => onNavigate('pricing')} style={{ cursor: 'pointer', textDecoration: 'underline' }}>See plans</a>
              </span>
              <button onClick={onDismissNotice} aria-label="Dismiss" style={{ background: 'transparent', border: 0, cursor: 'pointer', color: 'inherit' }}>×</button>
            </div>
          )}

          {/* Export Button - Prominent CTA */}
          <button
            onClick={() => {
              const scaleNum = parseInt(settings.scale) || 4;

              // Require login for 4x (2K) and 8x (8K) scales
              if (!isAuthenticated && scaleNum >= 4) {
                toast.error('Sign in required for 4K and 8K upscaling', {
                  duration: 4000,
                });
                onNavigate('signin');
                return;
              }

              // Check credits if logged in
              if (isAuthenticated && estimatedCredits > creditsBalance) {
                toast.error('Insufficient credits for this operation');
                return;
              }

              onEnhance();
            }}
            disabled={isAuthenticated && estimatedCredits > creditsBalance}
            style={{
              width: '100%',
              padding: `${theme.spacing.lg} ${theme.spacing.md}`,
              fontSize: '16px',
              fontWeight: 600,
              minHeight: '48px',
              background: isAuthenticated && estimatedCredits > creditsBalance ? theme.colors.disabled : theme.colors.primary,
              color: '#f2f2f3',
              border: 'none',
              borderRadius: theme.borderRadius,
              cursor: isAuthenticated && estimatedCredits > creditsBalance ? 'not-allowed' : 'pointer',
              transition: 'all 0.3s ease',
              flexShrink: 0,
              opacity: isAuthenticated && estimatedCredits > creditsBalance ? 0.6 : 1,
            }}
          >
            {uploadedFiles.length > 1 ? `Export all (${uploadedFiles.length} files)` : 'Export'}
          </button>
        </aside>
      </div>
    </div>
  );
};
