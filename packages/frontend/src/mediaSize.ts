// Read the pixel size of an image or video from its object URL (null if the browser cannot decode it)
export const readMediaSize = (url: string, mediaType: string): Promise<{ w: number; h: number } | null> =>
  new Promise((resolve) => {
    if (mediaType === 'Video') {
      const v = document.createElement('video');
      v.preload = 'metadata';
      v.onloadedmetadata = () => resolve(v.videoWidth ? { w: v.videoWidth, h: v.videoHeight } : null);
      v.onerror = () => resolve(null);
      v.src = url;
    } else {
      const img = new Image();
      img.onload = () => resolve(img.naturalWidth ? { w: img.naturalWidth, h: img.naturalHeight } : null);
      img.onerror = () => resolve(null);
      img.src = url;
    }
  });
