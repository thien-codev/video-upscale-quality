import { describe, it, expect } from 'vitest';
import { pathToHashUrl, parseRoute } from '../routing';
import { EMPTY_FILE_MESSAGE } from '../fileTypes';

describe('path-style deep links', () => {
  it('turns /history into the hash form', () => {
    expect(pathToHashUrl('/history', '', '')).toBe('/#/history');
    expect(parseRoute('#/history').page).toBe('history');
  });
  it('keeps a job id and the query string', () => {
    expect(pathToHashUrl('/results/abc-123', '?x=1', '')).toBe('/?x=1#/results/abc-123');
  });
  it('ignores a trailing slash', () => {
    expect(pathToHashUrl('/pricing/', '', '')).toBe('/#/pricing');
  });
  it('leaves the root, unknown paths and special fragments alone', () => {
    expect(pathToHashUrl('/', '', '')).toBeNull();
    expect(pathToHashUrl('/nothing-here', '', '')).toBeNull();
    expect(pathToHashUrl('/history', '', '#billing=success')).toBeNull();
    expect(pathToHashUrl('/', '', '#reset_token=abc')).toBeNull();
  });
  it('prefers an explicit hash route over the path', () => {
    expect(pathToHashUrl('/history', '', '#/pricing')).toBe('/#/pricing');
  });
});

describe('empty files', () => {
  it('has a plain message', () => {
    expect(EMPTY_FILE_MESSAGE).toMatch(/empty/i);
  });
});
