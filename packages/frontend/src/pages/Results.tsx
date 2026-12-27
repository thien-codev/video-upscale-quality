import React, { useState, useEffect } from 'react';
import { Header, Button, SegmentControl } from '../components';
import { theme } from '../theme';
import toast from 'react-hot-toast';
import { Job, jobsAPI } from '../services/api';
import { downloadFilename } from '../download';

interface ResultsProps {
  onNavigate: (page: string) => void;
  currentJob: Job | null;
  originalImageUrl: string | null;
  onLogout: () => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string } | null;
}

export const Results: React.FC<ResultsProps> = ({ onNavigate, currentJob, originalImageUrl, onLogout, isAuthenticated = true, user }) => {
  const [viewMode, setViewMode] = useState('Slider');
  const [downloading, setDownloading] = useState(false);
  const [sliderPosition, setSliderPosition] = useState(50);
  const [resultImageUrl, setResultImageUrl] = useState<string | null>(null);
  const sliderContainerRef = React.useRef<HTMLDivElement>(null);
  const imageRef = React.useRef<HTMLImageElement | HTMLVideoElement>(null);
  const [originalSize, setOriginalSize] = useState<{ w: number; h: number } | null>(null);
  const [resultSize, setResultSize] = useState<{ w: number; h: number } | null>(null);
  const isVideo = currentJob?.input_file_type === 'video';
  const [imageBounds, setImageBounds] = useState({ top: 0, height: 0, left: 0, width: 0 });

  const updateImageBounds = React.useCallback(() => {
    const media = imageRef.current;
    const container = sliderContainerRef.current;
    if (!media || !container) return;

    const containerRect = container.getBoundingClientRect();
    const naturalWidth = media instanceof HTMLVideoElement ? media.videoWidth : media.naturalWidth;
    const naturalHeight = media instanceof HTMLVideoElement ? media.videoHeight : media.naturalHeight;
    if (!naturalWidth || !naturalHeight || !containerRect.width || !containerRect.height) return;

    // The media is drawn with object-fit: contain, so compute the box it really occupies.
    const fit = Math.min(containerRect.width / naturalWidth, containerRect.height / naturalHeight);
    const visibleWidth = naturalWidth * fit;
    const visibleHeight = naturalHeight * fit;

    setImageBounds({
      top: (containerRect.height - visibleHeight) / 2,
      height: visibleHeight,
      left: (containerRect.width - visibleWidth) / 2,
      width: visibleWidth,
    });
  }, []);

  const [resultError, setResultError] = useState<string | null>(null);

  useEffect(() => {
    if (!currentJob?.id) return;
    // Load the result from the download endpoint as a blob URL; revoke it when the job changes or the page closes
    let cancelled = false;
    let url: string | null = null;
    setResultImageUrl(null);
    setResultSize(null);
    setResultError(null);
    jobsAPI.downloadJob(currentJob.id).then((blob) => {
      if (cancelled) return;
      url = URL.createObjectURL(blob);
      setResultImageUrl(url);
    }).catch((error) => {
      if (!cancelled) setResultError(error instanceof Error ? error.message : 'Could not load the result');
    });
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [currentJob?.id]);

  useEffect(() => {
    if (!imageRef.current) return;
    updateImageBounds();
    window.addEventListener('resize', updateImageBounds);
    return () => window.removeEventListener('resize', updateImageBounds);
  }, [resultImageUrl, originalSize, viewMode, updateImageBounds]);

  if (!currentJob) {
    return (
      <div style={{ padding: theme.spacing.xxxl, textAlign: 'center' }}>
        <p>No job completed. <a onClick={() => onNavigate('home')} style={{cursor: 'pointer'}}>Go back home</a></p>
      </div>
    );
  }

  // Videos are shown with <video> (muted, looping) so the preview works for both media types.
  const renderMedia = (
    src: string,
    alt: string,
    style: React.CSSProperties,
    opts: { ref?: React.Ref<HTMLImageElement | HTMLVideoElement>; onSize?: (size: { w: number; h: number }) => void } = {}
  ) =>
    isVideo ? (
      <video
        ref={opts.ref as React.Ref<HTMLVideoElement>}
        src={src}
        aria-label={alt}
        data-testid={`results-video-${alt.toLowerCase()}`}
        muted
        loop
        autoPlay
        playsInline
        onLoadedMetadata={(e) => {
          opts.onSize?.({ w: e.currentTarget.videoWidth, h: e.currentTarget.videoHeight });
          updateImageBounds();
        }}
        style={style}
      />
    ) : (
      <img
        ref={opts.ref as React.Ref<HTMLImageElement>}
        src={src}
        alt={alt}
        draggable={false}
        onLoad={(e) => {
          opts.onSize?.({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight });
          updateImageBounds();
        }}
        style={style}
      />
    );

  const scaleLabel = String(currentJob.config?.scale ?? '').replace(/x$/, '');
  const dimensionsLabel =
    originalSize && resultSize
      ? `${originalSize.w}×${originalSize.h} → ${resultSize.w}×${resultSize.h}${scaleLabel ? ` · ${scaleLabel}x` : ''}`
      : resultSize && !originalImageUrl
        ? `${resultSize.w}×${resultSize.h}`
        : resultError
          ? ''
          : 'Loading dimensions…';

  const handleDownload = async () => {
    setDownloading(true);
    try {
      const { blob, contentDisposition } = await jobsAPI.downloadJobFile(currentJob.id);

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      // The server's name (Content-Disposition) wins; otherwise the job's name with the right extension
      a.download = downloadFilename(contentDisposition, currentJob);

      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    } catch (error) {
      toast.error('Download failed: ' + (error instanceof Error ? error.message : 'Unknown error'));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 1024px) {
          .results-layout { grid-template-columns: 1fr !important; }
          .results-section { order: 1; }
          .results-sidebar { border-left: none !important; border-top: 1px solid #e5e7eb !important; padding: 20px 24px !important; order: 2; }
          .results-preview { max-width: none !important; }
          .results-side-by-side { grid-template-columns: 1fr !important; }
        }
        @media (max-width: 768px) {
          .results-toolbar { flex-direction: column !important; align-items: stretch !important; gap: 12px !important; }
          .results-toolbar > * { width: 100%; }
          .results-toolbar > div:nth-child(2) { flex: 0 !important; }
          .results-metadata { grid-template-columns: 1fr !important; }
          .results-sidebar { padding: 16px 12px !important; }
          .results-preview-wrapper { padding: 16px 12px !important; }
          .results-labels { gap: 8px !important; }
          .results-side-by-side { gap: 12px !important; }
        }
        @media (max-width: 480px) {
          .results-toolbar { padding: 12px !important; }
          .results-preview-wrapper { padding: 12px !important; }
          .results-toolbar span { font-size: 10px !important; }
          .results-labels { font-size: 11px !important; padding: 6px 8px !important; }
          .results-metadata { font-size: 12px !important; }
          .results-metadata div { padding: 8px 0 !important; }
        }
      `}</style>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />

      <div className="results-layout" style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 340px', flex: 1, minHeight: 0 }}>
        {/* Center - Preview */}
        <section className="results-section" style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
          <div className="results-toolbar" style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderBottom: `1px solid ${theme.colors.border}` }}>
            <SegmentControl options={['Slider', 'Side by side']} value={viewMode} onChange={setViewMode} />
            <div style={{ flex: 1 }} />
            <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
              {dimensionsLabel}
            </span>
          </div>

          <div className="results-preview-wrapper" style={{ flex: 1, background: '#1d2d3d', padding: theme.spacing.xxxl, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            {viewMode === 'Slider' ? (
              <div
                ref={sliderContainerRef}
                className="results-preview"
                style={{ position: 'relative', width: '100%', maxWidth: '820px', aspectRatio: isVideo ? '16/9' : '4/3', overflow: 'hidden', borderRadius: theme.borderRadius }}
              >
                {/* Frame border - blue */}
                <div
                  style={{
                    position: 'absolute',
                    top: `${imageBounds.top}px`,
                    left: `${imageBounds.left}px`,
                    width: `${imageBounds.width}px`,
                    height: `${imageBounds.height}px`,
                    border: '2px solid rgba(100, 150, 200, 0.3)',
                    pointerEvents: 'none',
                  }}
                />

                {/* Original image */}
                {originalImageUrl && (
                  renderMedia(originalImageUrl, 'Original', {
                    position: 'absolute',
                    inset: 0,
                    width: '100%',
                    height: '100%',
                    objectFit: 'contain',
                    userSelect: 'none',
                  }, { ref: imageRef, onSize: setOriginalSize })
                )}

                {/* Result image with clip */}
                {resultImageUrl ? (
                  renderMedia(resultImageUrl, 'Enhanced', {
                    position: 'absolute',
                    inset: 0,
                    width: '100%',
                    height: '100%',
                    objectFit: 'contain',
                    clipPath: originalImageUrl ? `inset(0 0 0 ${sliderPosition}%)` : undefined,
                    userSelect: 'none',
                  }, { ref: originalImageUrl ? undefined : imageRef, onSize: setResultSize })
                ) : (
                  <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#1d2d3d', color: '#f2f2f3' }}>
                    {resultError ? `Could not load the result: ${resultError}` : resultImageUrl === null ? 'Loading result…' : 'No output file path'}
                  </div>
                )}

                {/* Slider handle: only when there is an original to compare with */}
                {originalImageUrl && (
                <div
                  style={{
                    position: 'absolute',
                    top: `${imageBounds.top}px`,
                    height: `${imageBounds.height}px`,
                    left: `${imageBounds.left + (imageBounds.width * sliderPosition) / 100}px`,
                    width: '2px',
                    background: '#f2f2f3',
                    cursor: 'grab',
                  }}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    e.stopPropagation();

                    const startX = e.clientX;
                    const startPos = sliderPosition;

                    const handleMouseMove = (moveEvent: MouseEvent) => {
                      const delta = moveEvent.clientX - startX;
                      const newPos = startPos + (delta / imageBounds.width) * 100;
                      setSliderPosition(Math.max(0, Math.min(100, newPos)));
                    };

                    const handleMouseUp = () => {
                      document.removeEventListener('mousemove', handleMouseMove);
                      document.removeEventListener('mouseup', handleMouseUp);
                    };

                    document.addEventListener('mousemove', handleMouseMove);
                    document.addEventListener('mouseup', handleMouseUp);
                  }}
                >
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
                )}

                {originalImageUrl && (
                  <span className="results-labels" style={{ position: 'absolute', top: '12px', left: '12px', background: 'rgba(29,31,32,0.7)', color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px' }}>
                    Original
                  </span>
                )}

                <span className="results-labels" style={{ position: 'absolute', top: '12px', right: '12px', background: theme.colors.primary, color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px' }}>
                  Enhanced
                </span>
              </div>
            ) : (
              <div className="results-side-by-side" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: theme.spacing.lg, width: '100%', maxWidth: '1200px' }}>
                {originalImageUrl && (
                  <div style={{ position: 'relative', aspectRatio: isVideo ? '16/9' : '4/3', overflow: 'hidden', borderRadius: theme.borderRadius }}>
                    {renderMedia(originalImageUrl, 'Original', { width: '100%', height: '100%', objectFit: 'contain' }, { onSize: setOriginalSize })}
                    <span style={{ position: 'absolute', top: '12px', left: '12px', background: 'rgba(29,31,32,0.7)', color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px' }}>
                      Original
                    </span>
                  </div>
                )}

                {resultImageUrl ? (
                  <div style={{ position: 'relative', aspectRatio: isVideo ? '16/9' : '4/3', overflow: 'hidden', borderRadius: theme.borderRadius }}>
                    {renderMedia(resultImageUrl, 'Enhanced', { width: '100%', height: '100%', objectFit: 'contain' }, { onSize: setResultSize })}
                    <span style={{ position: 'absolute', top: '12px', left: '12px', background: theme.colors.primary, color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px' }}>
                      Enhanced
                    </span>
                  </div>
                ) : (
                  <div style={{ position: 'relative', aspectRatio: isVideo ? '16/9' : '4/3', overflow: 'hidden', borderRadius: theme.borderRadius, background: '#1d2d3d', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <div style={{ color: '#f2f2f3' }}>No output file</div>
                  </div>
                )}
              </div>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderTop: `1px solid ${theme.colors.border}`, flexWrap: 'wrap' }}>
            <div style={{ fontSize: '14px', color: theme.colors.textLight }}>
              <strong style={{ color: theme.colors.text, fontWeight: 600 }}>Done</strong> · {currentJob.input_filename} processed
            </div>
            <div style={{ flex: 1 }} />
          </div>
        </section>

        {/* Right Sidebar - Metadata */}
        <aside className="results-sidebar" style={{ borderLeft: `1px solid ${theme.colors.border}`, padding: theme.spacing.xxxl, display: 'flex', flexDirection: 'column', gap: `calc(${theme.spacing.xxxl} * 1.25)` }}>
          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, marginBottom: theme.spacing.md }}>
              Job Info
            </div>
            <div className="results-metadata" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', borderTop: `1px solid ${theme.colors.border}`, fontSize: '14px' }}>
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
                <span style={{ background: currentJob.status === 'completed' ? '#c3fad3' : '#ffe8e8', color: currentJob.status === 'completed' ? '#2f8559' : '#c92a2a', padding: '2px 6px', borderRadius: '3px' }}>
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
            {/* Same look as the Export button on the upload page */}
            <button
              onClick={handleDownload}
              disabled={downloading}
              style={{
                width: '100%',
                padding: `${theme.spacing.lg} ${theme.spacing.md}`,
                fontSize: '16px',
                fontWeight: 600,
                minHeight: '48px',
                background: downloading ? theme.colors.disabled : theme.colors.primary,
                color: '#f2f2f3',
                border: 'none',
                borderRadius: theme.borderRadius,
                cursor: downloading ? 'not-allowed' : 'pointer',
                transition: 'all 0.3s ease',
                flexShrink: 0,
                opacity: downloading ? 0.6 : 1,
              }}
            >
              {downloading ? 'Downloading...' : 'Download'}
            </button>
            <Button variant="secondary" onClick={() => onNavigate('home')}>
              Process another
            </Button>
          </div>
        </aside>
      </div>
    </div>
  );
};
