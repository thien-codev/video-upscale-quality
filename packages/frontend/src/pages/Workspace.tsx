import React, { useState, useEffect } from 'react';
import { Header, Button, SegmentControl, Thumbnail, Chip } from '../components';
import { theme } from '../theme';

interface WorkspaceProps {
  onNavigate: (page: string) => void;
  uploadedFile: File | null;
  settings: {
    scale: string;
    denoise: number;
    sharpening: number;
    faceEnhance: boolean;
    format: string;
    mediaType: string;
  };
  onSettingsChange: (settings: any) => void;
  onEnhance: () => void;
}

export const Workspace: React.FC<WorkspaceProps> = ({
  onNavigate,
  uploadedFile,
  settings,
  onSettingsChange,
  onEnhance,
}) => {
  const [viewMode, setViewMode] = useState('Slider');
  const [zoom, setZoom] = useState(100);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [sliderPosition, setSliderPosition] = useState(50);
  const [isDraggingSlider, setIsDraggingSlider] = useState(false);
  const [originalImageUrl, setOriginalImageUrl] = useState<string>('');
  const [panX, setPanX] = useState(0);
  const [panY, setPanY] = useState(0);
  const [isDraggingPan, setIsDraggingPan] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });
  const previewRef = React.useRef<HTMLDivElement>(null);
  const imageRef = React.useRef<HTMLImageElement>(null);
  const [imageBounds, setImageBounds] = useState({ top: 0, height: 0, left: 0, width: 0 });

  const updateImageBounds = React.useCallback(() => {
    const img = imageRef.current;
    const container = previewRef.current;
    if (!img || !container) return;

    try {
      // Get base visible image size (without zoom)
      const naturalWidth = img.naturalWidth;
      const naturalHeight = img.naturalHeight;
      const displayedWidth = img.width;
      const displayedHeight = img.height;

      if (naturalWidth === 0 || naturalHeight === 0) return;

      const imgAspect = naturalHeight / naturalWidth;
      const containerAspect = displayedHeight / displayedWidth;

      let baseVisibleWidth, baseVisibleHeight, baseOffsetLeft, baseOffsetTop;

      if (imgAspect > containerAspect) {
        // Portrait: image taller than container
        baseVisibleHeight = displayedHeight;
        baseVisibleWidth = baseVisibleHeight / imgAspect;
        baseOffsetLeft = (displayedWidth - baseVisibleWidth) / 2;
        baseOffsetTop = 0;
      } else {
        // Landscape: image wider or equal
        baseVisibleWidth = displayedWidth;
        baseVisibleHeight = baseVisibleWidth * imgAspect;
        baseOffsetTop = (displayedHeight - baseVisibleHeight) / 2;
        baseOffsetLeft = 0;
      }

      // Get container size to clamp bounds
      const containerRect = container.getBoundingClientRect();

      // Apply zoom scaling to get actual visible bounds
      const zoomScale = zoom / 100;
      let visibleWidth = baseVisibleWidth * zoomScale;
      let visibleHeight = baseVisibleHeight * zoomScale;

      // Clamp to container size - slider should not go beyond visible frame
      visibleWidth = Math.min(visibleWidth, containerRect.width);
      visibleHeight = Math.min(visibleHeight, containerRect.height);

      // Apply pan offset
      let offsetLeft = baseOffsetLeft + panX;
      let offsetTop = baseOffsetTop + panY;

      // Clamp offsets so bounds stay within container
      offsetLeft = Math.max(-baseVisibleWidth * (zoomScale - 1), Math.min(containerRect.width - visibleWidth, offsetLeft));
      offsetTop = Math.max(-baseVisibleHeight * (zoomScale - 1), Math.min(containerRect.height - visibleHeight, offsetTop));

      console.log('=== BOUNDS DEBUG ===');
      console.log('isFullscreen:', isFullscreen);
      console.log('img.width:', displayedWidth, 'img.height:', displayedHeight);
      console.log('containerRect.width:', containerRect.width, 'containerRect.height:', containerRect.height);
      console.log('baseVisible.width:', baseVisibleWidth, 'baseVisible.height:', baseVisibleHeight);
      console.log('FINAL - width:', visibleWidth, 'height:', visibleHeight, 'left:', offsetLeft, 'top:', offsetTop);

      setImageBounds({
        top: offsetTop,
        height: visibleHeight,
        left: offsetLeft,
        width: visibleWidth,
      });
    } catch (e) {
      console.error('Error:', e);
    }
  }, [zoom, panX, panY]);

  React.useEffect(() => {
    // Recalculate bounds when fullscreen changes (container size changes)
    // Also reset dragging state to avoid frozen slider
    setIsDraggingSlider(false);
    setIsDraggingPan(false);

    // Use timeout to ensure DOM is fully laid out
    const timer = setTimeout(() => {
      console.log('Fullscreen changed, recalculating bounds');
      updateImageBounds();
    }, 50);
    return () => clearTimeout(timer);
  }, [isFullscreen, updateImageBounds]);

  React.useEffect(() => {
    updateImageBounds();
    const timer = setTimeout(updateImageBounds, 100);
    window.addEventListener('resize', updateImageBounds);

    return () => {
      clearTimeout(timer);
      window.removeEventListener('resize', updateImageBounds);
    };
  }, [updateImageBounds]);

  React.useEffect(() => {
    updateImageBounds();
  }, [zoom, panX, panY, updateImageBounds]);

  useEffect(() => {
    if (uploadedFile) {
      const url = URL.createObjectURL(uploadedFile);
      setOriginalImageUrl(url);
      return () => URL.revokeObjectURL(url);
    }
  }, [uploadedFile]);

  if (!uploadedFile) {
    return (
      <div style={{ padding: theme.spacing.xxxl, textAlign: 'center' }}>
        <p>No file selected. <a onClick={() => onNavigate('home')} style={{cursor: 'pointer'}}>Go back to upload</a></p>
      </div>
    );
  }

  const fileSize = (uploadedFile.size / (1024 * 1024)).toFixed(2);

  const handleZoom = (direction: 'in' | 'out' | 'fit') => {
    if (direction === 'in') setZoom(Math.min(zoom + 25, 300));
    else if (direction === 'out') setZoom(Math.max(zoom - 25, 100));
    else {
      setZoom(100);
      setPanX(0);
      setPanY(0);
    }
  };

  const updateSliderPosition = (clientX: number) => {
    const container = previewRef.current;
    if (!container || imageBounds.width <= 0) {
      console.log('Early return - container:', !!container, 'imageBounds.width:', imageBounds.width);
      return;
    }

    const containerRect = container.getBoundingClientRect();

    // Image boundaries in container coordinates
    const imageLeftInContainer = imageBounds.left;
    const imageRightInContainer = imageBounds.left + imageBounds.width;

    // Clamp clientX to image boundaries
    const clampedX = Math.max(
      containerRect.left + imageLeftInContainer,
      Math.min(clientX, containerRect.left + imageRightInContainer)
    );

    // Calculate position as percentage of CONTAINER width
    const positionInContainer = clampedX - containerRect.left;
    const percentage = (positionInContainer / containerRect.width) * 100;

    console.log('Slider Position %:', percentage);

    setSliderPosition(Math.max(0, Math.min(100, percentage)));
  };

  const handleSliderMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDraggingSlider(true);
  };

  React.useEffect(() => {
    if (!isDraggingSlider) return;

    const handleMouseMove = (e: MouseEvent) => {
      updateSliderPosition(e.clientX);
    };

    const handleMouseUp = () => {
      setIsDraggingSlider(false);
    };

    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', handleMouseUp);

    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isDraggingSlider]);

  const handleSliderClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (zoom > 100) return;
    updateSliderPosition(e.clientX);
  };

  const handleAddFiles = () => {
    document.getElementById('add-file-input')?.click();
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (zoom <= 100 || viewMode !== 'Slider') return;
    e.preventDefault();
    e.stopPropagation();

    const container = previewRef.current;
    if (!container) return;

    const rect = container.getBoundingClientRect();
    const cursorX = e.clientX - rect.left - rect.width / 2;
    const cursorY = e.clientY - rect.top - rect.height / 2;

    const zoomStep = 10;
    const oldZoom = zoom;
    const newZoom = Math.max(100, Math.min(300, zoom + (e.deltaY > 0 ? -zoomStep : zoomStep)));
    const zoomRatio = newZoom / oldZoom;

    setZoom(newZoom);
    setPanX((prevPanX) => prevPanX * zoomRatio - cursorX * (zoomRatio - 1));
    setPanY((prevPanY) => prevPanY * zoomRatio - cursorY * (zoomRatio - 1));
  };

  const handlePanMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (viewMode !== 'Slider') return;
    if (zoom <= 100) {
      handleSliderClick(e);
      return;
    }
    setIsDraggingPan(true);
    setDragStart({ x: e.clientX - panX, y: e.clientY - panY });
  };

  React.useEffect(() => {
    if (!isDraggingPan) return;

    const handlePanMouseMove = (e: MouseEvent) => {
      const container = previewRef.current;
      if (!container) return;

      const newPanX = e.clientX - dragStart.x;
      const newPanY = e.clientY - dragStart.y;

      const maxPan = (zoom - 100) * 2;
      setPanX(Math.max(-maxPan, Math.min(maxPan, newPanX)));
      setPanY(Math.max(-maxPan, Math.min(maxPan, newPanY)));
    };

    const handlePanMouseUp = () => {
      setIsDraggingPan(false);
    };

    document.addEventListener('mousemove', handlePanMouseMove);
    document.addEventListener('mouseup', handlePanMouseUp);

    return () => {
      document.removeEventListener('mousemove', handlePanMouseMove);
      document.removeEventListener('mouseup', handlePanMouseUp);
    };
  }, [isDraggingPan, dragStart, zoom]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="Upscaler" onSignIn={() => onNavigate('signin')} isAuthenticated={true} onNavigate={onNavigate} style={{ display: isFullscreen ? 'none' : 'flex' }} />

      <div style={{ display: isFullscreen ? 'none' : 'grid', gridTemplateColumns: '260px minmax(0, 1fr) 320px', flex: 1, minHeight: 0 }}>
        {/* Left Sidebar - Files */}
        <aside style={{ borderRight: `1px solid ${theme.colors.border}`, padding: `${theme.spacing.xxxl} ${theme.spacing.lg}`, display: 'flex', flexDirection: 'column', gap: theme.spacing.lg }}>
          <div style={{ fontFamily: theme.fonts.barlowCondensed, fontSize: '14px', color: theme.colors.textMuted }}>
            Files · 1
          </div>

          <div style={{ border: `1px solid ${theme.colors.primary}`, padding: theme.spacing.md, display: 'flex', gap: theme.spacing.md, alignItems: 'center' }}>
            <Thumbnail />
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 600, fontSize: '14px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {uploadedFile.name}
              </div>
              <div style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                {fileSize}MB
              </div>
            </div>
          </div>

          <Button variant="secondary" size="sm" style={{ borderStyle: 'dashed' }} onClick={handleAddFiles}>
            + Add files
          </Button>
          <input
            id="add-file-input"
            type="file"
            accept="image/*,video/*"
            multiple
            style={{ display: 'none' }}
            onChange={(e) => {
              // In a real app, this would add more files to process
              console.log('Added files:', e.target.files);
            }}
          />

          <div style={{ marginTop: 'auto', fontSize: '13px', color: theme.colors.textMuted }}>
            Original: {uploadedFile.type} · {fileSize}MB
          </div>
        </aside>

        {/* Center - Preview */}
        <section style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderBottom: `1px solid ${theme.colors.border}` }}>
            <SegmentControl options={['Slider', 'Side by side']} value={viewMode} onChange={setViewMode} />
            <div style={{ flex: 1 }} />
            {viewMode === 'Slider' && (
              <>
                <Chip onClick={() => handleZoom('out')}>Zoom −</Chip>
                <Chip onClick={() => handleZoom('fit')}>Fit</Chip>
                <Chip onClick={() => handleZoom('in')}>Zoom +</Chip>
                <Chip onClick={() => setIsFullscreen(!isFullscreen)}>{isFullscreen ? 'Exit' : 'Full'} screen</Chip>
                <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted, marginLeft: theme.spacing.md }}>
                  {zoom}%
                </span>
              </>
            )}
          </div>

          <div
            style={{ flex: 1, background: '#1d2d3d', padding: theme.spacing.xxxl, display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'auto' }}
            onWheel={handleWheel}
          >
            {viewMode === 'Slider' ? (
              <div
                ref={previewRef}
                data-preview-container
                style={{
                  position: 'relative',
                  width: '100%',
                  maxWidth: '820px',
                  aspectRatio: '4/3',
                  overflow: 'hidden',
                  borderRadius: theme.borderRadius,
                  background: '#1d2d3d',
                  cursor: isDraggingPan ? 'grabbing' : (zoom > 100 ? 'grab' : 'pointer'),
                  userSelect: 'none',
                }}
                onClick={handleSliderClick}
                onMouseDown={handlePanMouseDown}
                onWheel={handleWheel}
              >
                {/* Frame viewport - fixed size, only images move inside */}
                <div
                  style={{
                    position: 'relative',
                    width: '100%',
                    height: '100%',
                    overflow: 'hidden',
                    border: `2px solid rgba(100, 150, 200, 0.3)`,
                  }}
                >
                {/* Visual frame indicator showing slider bounds */}
                <div
                  style={{
                    position: 'absolute',
                    top: `${imageBounds.top}px`,
                    left: `${imageBounds.left}px`,
                    width: `${imageBounds.width}px`,
                    height: `${imageBounds.height}px`,
                    border: `1px dashed rgba(100, 200, 100, 0.5)`,
                    pointerEvents: 'none',
                    zIndex: 5,
                  }}
                />
                  {/* Transform wrapper - moves with zoom/pan */}
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      transform: `translate(${panX}px, ${panY}px) scale(${zoom / 100})`,
                      transformOrigin: 'center',
                      transition: isDraggingPan ? 'none' : 'transform 0.15s ease-out',
                      willChange: isDraggingPan ? 'transform' : 'auto',
                    }}
                  >
                    {/* Original image */}
                    <img
                      ref={imageRef}
                      src={originalImageUrl}
                      alt="Original"
                      draggable={false}
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: '100%',
                        height: '100%',
                        objectFit: 'contain',
                        userSelect: 'none',
                        WebkitUserDrag: 'none',
                      }}
                      onLoad={updateImageBounds}
                    />

                    {/* Enhanced image with clip */}
                    <img
                      src={originalImageUrl}
                      alt="Enhanced"
                      draggable={false}
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: '100%',
                        height: '100%',
                        objectFit: 'contain',
                        clipPath: `inset(0 0 0 ${sliderPosition}%)`,
                        userSelect: 'none',
                        WebkitUserDrag: 'none',
                      }}
                    />
                  </div>
                </div>

                {/* Slider handle - constrained to image height */}
                <div
                  style={{
                    position: 'absolute',
                    top: `${imageBounds.top}px`,
                    height: `${imageBounds.height}px`,
                    left: `${sliderPosition}%`,
                    width: '2px',
                    background: '#f2f2f3',
                    cursor: isDraggingSlider ? 'grabbing' : 'grab',
                    transition: isDraggingSlider ? 'none' : 'left 0.1s ease-out',
                    pointerEvents: 'auto',
                    zIndex: 10,
                  }}
                  onMouseDown={handleSliderMouseDown}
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
                      userSelect: 'none',
                      cursor: 'inherit',
                    }}
                  >
                    ⇆
                  </div>
                </div>

                {/* Labels - stay fixed */}
                <span style={{ position: 'absolute', top: '12px', left: '12px', background: 'rgba(29,31,32,0.7)', color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px', pointerEvents: 'none', zIndex: 5 }}>
                  Original
                </span>

                <span style={{ position: 'absolute', top: '12px', right: '12px', background: theme.colors.primary, color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px', pointerEvents: 'none', zIndex: 5 }}>
                  Enhanced
                </span>
              </div>
            ) : (
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr 1fr',
                  gap: theme.spacing.lg,
                  width: '100%',
                  maxWidth: '900px',
                }}
              >
                <div style={{ aspectRatio: '4/3', display: 'flex', alignItems: 'center', justifyContent: 'center', borderRadius: theme.borderRadius, position: 'relative', overflow: 'hidden', background: '#1d2d3d' }}>
                  <img
                    src={originalImageUrl}
                    alt="Original"
                    style={{
                      width: '100%',
                      height: '100%',
                      objectFit: 'contain',
                    }}
                  />
                  <span style={{ position: 'absolute', top: '12px', left: '12px', background: 'rgba(29,31,32,0.7)', color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '11px' }}>
                    Original
                  </span>
                </div>
                <div style={{ aspectRatio: '4/3', display: 'flex', alignItems: 'center', justifyContent: 'center', borderRadius: theme.borderRadius, position: 'relative', overflow: 'hidden', background: '#1d2d3d' }}>
                  <img
                    src={originalImageUrl}
                    alt="Enhanced"
                    style={{
                      width: '100%',
                      height: '100%',
                      objectFit: 'contain',
                    }}
                  />
                  <span style={{ position: 'absolute', top: '12px', left: '12px', background: theme.colors.primary, color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '11px' }}>
                    Enhanced
                  </span>
                </div>
              </div>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.lg, padding: `${theme.spacing.md} ${theme.spacing.lg}`, borderTop: `1px solid ${theme.colors.border}`, flexWrap: 'wrap' }}>
            <div style={{ fontSize: '14px', color: theme.colors.textLight }}>
              <strong style={{ color: theme.colors.text, fontWeight: 600 }}>Ready to enhance</strong> · {uploadedFile.name}
            </div>
            <div style={{ flex: 1 }} />
            <Button size="lg" onClick={onEnhance}>
              Enhance
            </Button>
          </div>
        </section>

        {/* Right Sidebar - Settings */}
        <aside style={{ borderLeft: `1px solid ${theme.colors.border}`, padding: theme.spacing.lg, display: 'flex', flexDirection: 'column', gap: `${theme.spacing.xxxl} * 1.5`, overflow: 'auto' }}>
          <SegmentControl
            options={['Image', 'Video']}
            value={settings.mediaType}
            onChange={(val) => onSettingsChange({ mediaType: val })}
            size="lg"
          />

          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '15px', marginBottom: theme.spacing.lg }}>
              Upscaling factor
            </div>
            <SegmentControl
              options={['2x', '4x', '8x']}
              value={settings.scale}
              onChange={(val) => onSettingsChange({ scale: val })}
            />
          </div>

          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: theme.spacing.md }}>
              <strong style={{ fontWeight: 600 }}>Denoising</strong>
              <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                {settings.denoise}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              value={settings.denoise}
              onChange={(e) => onSettingsChange({ denoise: Number(e.target.value) })}
              style={{ accentColor: theme.colors.primary, width: '100%' }}
            />
          </div>

          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: theme.spacing.md }}>
              <strong style={{ fontWeight: 600 }}>Sharpening</strong>
              <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                {settings.sharpening}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              value={settings.sharpening}
              onChange={(e) => onSettingsChange({ sharpening: Number(e.target.value) })}
              style={{ accentColor: theme.colors.primary, width: '100%' }}
            />
          </div>

          <button
            onClick={() => onSettingsChange({ faceEnhance: !settings.faceEnhance })}
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: theme.spacing.md,
              background: 'transparent',
              border: `1px solid ${theme.colors.border}`,
              padding: theme.spacing.md,
              cursor: 'pointer',
              fontSize: '14px',
              textAlign: 'left',
              borderRadius: theme.borderRadius,
            }}
          >
            <span>
              <strong style={{ fontWeight: 600 }}>Face enhancement</strong>
              <br />
              <span style={{ fontSize: '12px', color: theme.colors.textMuted }}>
                Applies the face model to detected faces
              </span>
            </span>
            <span style={{ fontFamily: theme.fonts.mono, color: '#416180' }}>
              {settings.faceEnhance ? 'On' : 'Off'}
            </span>
          </button>

          <div>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '15px', marginBottom: theme.spacing.lg }}>
              Output format
            </div>
            <SegmentControl
              options={['PNG', 'JPG', 'WEBP']}
              value={settings.format}
              onChange={(val) => onSettingsChange({ format: val })}
            />
          </div>
        </aside>
      </div>

      {/* Fullscreen overlay */}
      {isFullscreen && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: '#1d2d3d',
            zIndex: 1000,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            overflow: 'hidden',
          }}
          onWheel={handleWheel}
        >
          {/* Close button */}
          <button
            onClick={() => setIsFullscreen(false)}
            style={{
              position: 'absolute',
              top: theme.spacing.lg,
              right: theme.spacing.lg,
              zIndex: 1001,
              background: 'rgba(29,31,32,0.7)',
              color: '#f2f2f3',
              border: 'none',
              padding: theme.spacing.md,
              borderRadius: theme.borderRadius,
              cursor: 'pointer',
              fontSize: '16px',
              fontWeight: 600,
            }}
          >
            × Exit
          </button>

          {/* Fullscreen preview */}
          <div
            ref={previewRef}
            data-preview-container
            style={{
              position: 'relative',
              width: '90%',
              height: '90%',
              maxWidth: '1400px',
              maxHeight: '90vh',
              overflow: 'hidden',
              borderRadius: theme.borderRadius,
              background: '#1d2d3d',
              cursor: isDraggingPan ? 'grabbing' : (zoom > 100 ? 'grab' : 'pointer'),
              userSelect: 'none',
            }}
            onClick={handleSliderClick}
            onMouseDown={handlePanMouseDown}
          >
            {/* Frame viewport - fixed size, only images move inside */}
            <div
              style={{
                position: 'relative',
                width: '100%',
                height: '100%',
                overflow: 'hidden',
                border: `2px solid rgba(100, 150, 200, 0.3)`,
              }}
            >
            {/* Visual frame indicator showing slider bounds */}
            <div
              style={{
                position: 'absolute',
                top: `${imageBounds.top}px`,
                left: `${imageBounds.left}px`,
                width: `${imageBounds.width}px`,
                height: `${imageBounds.height}px`,
                border: `1px dashed rgba(100, 200, 100, 0.5)`,
                pointerEvents: 'none',
                zIndex: 5,
              }}
            />
              {/* Transform wrapper - moves with zoom/pan */}
              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  transform: `translate(${panX}px, ${panY}px) scale(${zoom / 100})`,
                  transformOrigin: 'center',
                  transition: isDraggingPan ? 'none' : 'transform 0.15s ease-out',
                  willChange: isDraggingPan ? 'transform' : 'auto',
                }}
              >
                {/* Original image */}
                <img
                  src={originalImageUrl}
                  alt="Original"
                  draggable={false}
                  style={{
                    position: 'absolute',
                    inset: 0,
                    width: '100%',
                    height: '100%',
                    objectFit: 'contain',
                    userSelect: 'none',
                    WebkitUserDrag: 'none',
                  }}
                />

                {/* Enhanced image with clip */}
                <img
                  src={originalImageUrl}
                  alt="Enhanced"
                  draggable={false}
                  style={{
                    position: 'absolute',
                    inset: 0,
                    width: '100%',
                    height: '100%',
                    objectFit: 'contain',
                    clipPath: `inset(0 0 0 ${sliderPosition}%)`,
                    userSelect: 'none',
                    WebkitUserDrag: 'none',
                  }}
                />
              </div>
            </div>

            {/* Slider handle - constrained to image height */}
            <div
              style={{
                position: 'absolute',
                top: `${imageBounds.top}px`,
                height: `${imageBounds.height}px`,
                left: `${sliderPosition}%`,
                width: '2px',
                background: '#f2f2f3',
                cursor: isDraggingSlider ? 'grabbing' : 'grab',
                transition: isDraggingSlider ? 'none' : 'left 0.1s ease-out',
                pointerEvents: 'auto',
                zIndex: 10,
              }}
              onMouseDown={handleSliderMouseDown}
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
                  userSelect: 'none',
                  cursor: 'inherit',
                }}
              >
                ⇆
              </div>
            </div>

            {/* Labels - stay fixed */}
            <span style={{ position: 'absolute', top: '12px', left: '12px', background: 'rgba(29,31,32,0.7)', color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px', pointerEvents: 'none', zIndex: 5 }}>
              Original
            </span>

            <span style={{ position: 'absolute', top: '12px', right: '12px', background: theme.colors.primary, color: '#f2f2f3', padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '12px', pointerEvents: 'none', zIndex: 5 }}>
              Enhanced
            </span>
          </div>
        </div>
      )}
    </div>
  );
};
