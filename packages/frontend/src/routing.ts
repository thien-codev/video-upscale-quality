// Hash routing: refresh and the Back button keep the page.
//   #/            home          #/history       history
//   #/upload      upload page   #/results/<id>  a finished job
//   #/processing/<id>           a running job   #/pricing, #/settings, ...
export type Route = { page: string; jobId: string | null };

const SIMPLE_PAGES = ['home', 'signin', 'pricing', 'examples', 'history', 'admin', 'settings'];

export const parseRoute = (hash: string): Route => {
  const path = hash.replace(/^#/, '').split('?')[0];
  const parts = path.split('/').filter(Boolean);
  const head = parts[0] || '';
  if (!head) return { page: 'home', jobId: null };
  if (head === 'upload') return { page: 'uploaded', jobId: null };
  if (head === 'results' || head === 'processing') {
    return { page: head, jobId: parts[1] ? decodeURIComponent(parts[1]) : null };
  }
  if (SIMPLE_PAGES.includes(head)) return { page: head, jobId: null };
  return { page: 'home', jobId: null };
};

export const buildHash = (page: string, jobId?: string | null): string => {
  if (page === 'home') return '#/';
  if (page === 'uploading' || page === 'uploaded') return '#/upload';
  if ((page === 'results' || page === 'processing') && jobId) return `#/${page}/${encodeURIComponent(jobId)}`;
  if (page === 'results' || page === 'processing') return '#/history';
  return `#/${page}`;
};

export const MISSING_JOB_MESSAGE = 'This job no longer exists or has expired. Results are deleted after 24 hours.';
