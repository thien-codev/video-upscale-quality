// One Idempotency-Key per Export submission. A retry of the same submission (same files and
// settings, e.g. after a dropped connection) reuses the key so the server never creates two jobs.
export const newKey = (): string => {
  const c = (globalThis as any).crypto;
  if (c?.randomUUID) return c.randomUUID();
  return `k-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
};

export const createSubmissionKeys = () => {
  let current: { fingerprint: string; key: string } | null = null;
  return {
    // Same fingerprint -> same key; a different submission gets a new one
    keyFor(fingerprint: string): string {
      if (!current || current.fingerprint !== fingerprint) current = { fingerprint, key: newKey() };
      return current.key;
    },
    reset() {
      current = null;
    },
  };
};

export const fingerprintOf = (files: { name: string; size: number; lastModified?: number }[], settings: object): string =>
  JSON.stringify([files.map((f) => [f.name, f.size, f.lastModified ?? 0]), settings]);
