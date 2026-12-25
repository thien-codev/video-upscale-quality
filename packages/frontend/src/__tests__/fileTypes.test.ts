import { describe, it, expect } from 'vitest';
import { classifyFile } from '../fileTypes';

describe('classifyFile', () => {
  it('accepts the video and image formats the backend allows', () => {
    expect(classifyFile({ name: 'clip.MP4' })).toBe('Video');
    expect(classifyFile({ name: 'a.b.mkv' })).toBe('Video');
    expect(classifyFile({ name: 'photo.jpeg' })).toBe('Image');
    expect(classifyFile({ name: 'x.webp' })).toBe('Image');
  });

  it('rejects other files', () => {
    expect(classifyFile({ name: 'notes.txt' })).toBeNull();
    expect(classifyFile({ name: 'tool.exe' })).toBeNull();
    expect(classifyFile({ name: 'noextension' })).toBeNull();
  });
});
