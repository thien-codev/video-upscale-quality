// Formats the backend accepts (allowed_image_formats / allowed_video_formats in config.py).
export const IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'bmp'];
export const VIDEO_EXTENSIONS = ['mp4', 'mov', 'mkv', 'webm'];

export const UNSUPPORTED_FILE_MESSAGE =
  'Unsupported file. Use a video (MP4, MOV, MKV, WebM) or an image (JPG, PNG, WebP, BMP).';

export const EMPTY_FILE_MESSAGE = 'This file is empty (0 bytes). Choose a different file.';

// The extension decides (browsers report an empty MIME type for some containers, e.g. .mkv).
export const classifyFile = (file: { name: string }): 'Video' | 'Image' | null => {
  const dot = file.name.lastIndexOf('.');
  const ext = dot >= 0 ? file.name.slice(dot + 1).toLowerCase() : '';
  if (VIDEO_EXTENSIONS.includes(ext)) return 'Video';
  if (IMAGE_EXTENSIONS.includes(ext)) return 'Image';
  return null;
};
