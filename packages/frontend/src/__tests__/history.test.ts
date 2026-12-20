import { describe, it, expect } from 'vitest';
import { formatEta } from '../pages/History';

describe('History ETA formatting', () => {
  it('formats seconds, minutes and hours', () => {
    expect(formatEta(42)).toBe('42s left');
    expect(formatEta(125)).toBe('2m 5s left');
    expect(formatEta(3725)).toBe('1h 2m left');
  });

  it('is empty when there is no estimate', () => {
    expect(formatEta(null)).toBe('');
    expect(formatEta(undefined)).toBe('');
  });
});
