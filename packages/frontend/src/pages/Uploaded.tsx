import React, { useRef } from 'react';
import { Header, Button, Thumbnail } from '../components';
import { theme } from '../theme';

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
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!uploadedFiles || uploadedFiles.length === 0) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
        <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={true} onNavigate={onNavigate} />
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
        <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={true} onNavigate={onNavigate} />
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
        @media (max-width: 1024px) {
          .uploaded-layout { grid-template-columns: 1fr !important; }
          .uploaded-left-sidebar { border-right: none !important; border-bottom: 1px solid #e5e7eb !important; padding: 20px 24px !important; }
          .uploaded-section { border: none !important; }
          .uploaded-right-sidebar { border-left: none !important; padding: 20px 24px !important; }
        }
        @media (max-width: 768px) {
          .uploaded-left-sidebar { padding: 16px 12px !important; }
          .uploaded-section { flex: none !important; order: 2; }
          .uploaded-right-sidebar { padding: 16px 12px !important; order: 3; }
          .uploaded-left-sidebar { order: 1; }
          .uploaded-buttons-group { flex-direction: column !important; }
          .uploaded-buttons-group button, .uploaded-buttons-group label { width: 100%; }
        }
      `}</style>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={true} onNavigate={onNavigate} />

      <div className="uploaded-layout" style={{ display: 'grid', gridTemplateColumns: '260px minmax(0, 1fr) 320px', flex: 1, minHeight: 0 }}>
        {/* Left Sidebar - Files */}
        <aside className="uploaded-left-sidebar" style={{ borderRight: `1px solid ${theme.colors.border}`, padding: `${theme.spacing.xxxl} ${theme.spacing.lg}`, display: 'flex', flexDirection: 'column', gap: theme.spacing.lg }}>
          <div style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '14px', color: theme.colors.textMuted }}>
            Files · {uploadedFiles.length}
          </div>

          {/* Files List */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: theme.spacing.md, flex: 1, overflow: 'auto' }}>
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

          {/* Add more button */}
          <Button variant="secondary" size="sm" style={{ borderStyle: 'dashed' }} onClick={() => fileInputRef.current?.click()}>
            + Add more
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*,video/*"
            style={{ display: 'none' }}
            onChange={(e) => {
              if (e.target.files?.length) {
                onAddMore(e.target.files[0]);
              }
            }}
          />

          <div style={{ marginTop: 'auto', fontSize: '13px', color: theme.colors.textMuted }}>
            Selected: {selectedFile.mediaType} · {fileSize}MB
          </div>
        </aside>

        {/* Center - Preview */}
        <section className="uploaded-section" style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderBottom: `1px solid ${theme.colors.border}` }}>
            <span style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '14px', color: theme.colors.textMuted }}>Original</span>
          </div>

          <div style={{ flex: 1, background: '#1d2d3d', padding: theme.spacing.xxxl, display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'auto' }}>
            <div style={{ position: 'relative', width: '100%', maxWidth: '820px', aspectRatio: '4/3', overflow: 'hidden', borderRadius: theme.borderRadius }}>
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
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderTop: `1px solid ${theme.colors.border}`, flexWrap: 'wrap' }}>
            <div style={{ fontSize: '14px', color: theme.colors.textLight }}>
              <strong style={{ color: theme.colors.text, fontWeight: 600 }}>Ready</strong> · 1 file
            </div>
            <div style={{ flex: 1 }} />
            <Button onClick={onEnhance}>Enhance</Button>
          </div>
        </section>

        {/* Right Sidebar - Settings */}
        <aside className="uploaded-right-sidebar" style={{ borderLeft: `1px solid ${theme.colors.border}`, padding: `${theme.spacing.lg}`, display: 'flex', flexDirection: 'column', gap: theme.spacing.lg, overflow: 'auto' }}>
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
              {['2x', '4x', '8x'].map((scale) => (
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

          {/* Face Enhancement */}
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

          {/* Output Format */}
          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '12px', color: theme.colors.textMuted, marginBottom: theme.spacing.sm, textTransform: 'uppercase' }}>
              Output Format
            </div>
            <div className="uploaded-buttons-group" style={{ display: 'flex', gap: theme.spacing.sm }}>
              {['PNG', 'JPG', 'WEBP'].map((format) => (
                <button
                  key={format}
                  onClick={() => onSettingsChange({ format })}
                  style={{
                    flex: 1,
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
        </aside>
      </div>
    </div>
  );
};
