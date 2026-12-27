// Job status polling that survives a bad network: a failed or slow poll never ends the job
// from the user's point of view. It backs off, reports "offline", and resumes. Only a definite
// terminal status from the server is passed to onTerminal.
export const TERMINAL = ['completed', 'failed', 'cancelled'];

export interface PollOptions<J extends { status: string }> {
  fetchJob: () => Promise<J>;
  onUpdate: (job: J) => void;
  onTerminal: (job: J) => void;
  onOffline?: (offline: boolean) => void;
  // true when the error means the job does not exist (stop polling, no retry)
  isGone?: (error: unknown) => boolean;
  onGone?: () => void;
  baseMs?: number;
  maxMs?: number;
  timeoutMs?: number; // a request slower than this counts as a failed poll
}

export const nextDelay = (failures: number, baseMs: number, maxMs: number): number =>
  failures <= 0 ? baseMs : Math.min(maxMs, baseMs * 2 ** failures);

export function startPolling<J extends { status: string }>(opts: PollOptions<J>): () => void {
  const { baseMs = 1000, maxMs = 15000, timeoutMs = 15000 } = opts;
  let stopped = false;
  let failures = 0;
  let timer: ReturnType<typeof setTimeout> | null = null;

  const withTimeout = (p: Promise<J>) =>
    new Promise<J>((resolve, reject) => {
      const t = setTimeout(() => reject(new Error('timeout')), timeoutMs);
      p.then(
        (v) => { clearTimeout(t); resolve(v); },
        (e) => { clearTimeout(t); reject(e); }
      );
    });

  const tick = async () => {
    if (stopped) return;
    try {
      const job = await withTimeout(opts.fetchJob());
      if (stopped) return;
      if (failures > 0) opts.onOffline?.(false);
      failures = 0;
      opts.onUpdate(job);
      if (TERMINAL.includes(job.status)) {
        stopped = true;
        opts.onTerminal(job);
        return;
      }
    } catch (error) {
      if (stopped) return;
      if (opts.isGone?.(error)) {
        stopped = true;
        opts.onGone?.();
        return;
      }
      failures += 1;
      opts.onOffline?.(true);
    }
    if (!stopped) timer = setTimeout(tick, nextDelay(failures, baseMs, maxMs));
  };

  timer = setTimeout(tick, 0);
  return () => {
    stopped = true;
    if (timer) clearTimeout(timer);
  };
}
