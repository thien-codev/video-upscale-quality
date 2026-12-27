export const IMAGE_SCALES = ['2x', '4x', '8x'];
export const VIDEO_SCALES = ['2x', '3x', '4x'];

export const scalesFor = (mediaType: string): string[] => (mediaType === 'Video' ? VIDEO_SCALES : IMAGE_SCALES);

// Keep the chosen scale valid when the selected file changes between image and video:
// use it if offered, otherwise the nearest offered scale (the lower one on a tie)
export const normalizeScale = (scale: string, mediaType: string): string => {
  const options = scalesFor(mediaType);
  if (options.includes(scale)) return scale;
  const n = parseInt(scale) || 4;
  return options.reduce((best, o) => {
    const d = Math.abs(parseInt(o) - n);
    const bd = Math.abs(parseInt(best) - n);
    return d < bd ? o : best;
  }, options[0]);
};

export const defaultFormat = (mediaType: string): string => (mediaType === 'Video' ? 'MP4' : 'PNG');
