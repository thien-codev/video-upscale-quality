// Pick the download file name: Content-Disposition (RFC 6266 / 5987) first, then the job's name.
export const filenameFromContentDisposition = (header: string | null | undefined): string | null => {
  if (!header) return null;
  const star = /filename\*\s*=\s*([^;]+)/i.exec(header);
  if (star) {
    let v = star[1].trim();
    const m = /^([^']*)'[^']*'(.*)$/.exec(v);
    let charset = 'utf-8';
    if (m) {
      charset = m[1] || 'utf-8';
      v = m[2];
    }
    v = v.replace(/^"|"$/g, '');
    try {
      if (/^utf-?8$/i.test(charset)) return sanitize(decodeURIComponent(v));
      return sanitize(decodeURIComponent(v));
    } catch {
      // fall through to plain filename
    }
  }
  const plain = /filename\s*=\s*("((?:[^"\\]|\\.)*)"|[^;]+)/i.exec(header);
  if (plain) {
    const v = plain[2] !== undefined ? plain[2].replace(/\\(.)/g, '$1') : plain[1].trim();
    return sanitize(v);
  }
  return null;
};

const sanitize = (name: string): string | null => {
  const clean = name.replace(/[\\/\x00-\x1f]/g, '_').trim();
  return clean && clean !== '.' && clean !== '..' ? clean : null;
};

const lastDot = (name: string) => name.lastIndexOf('.');

// Fallback: <input name without its last extension>_upscaled.<output format or input extension>
export const fallbackFilename = (job: { input_filename: string; output_filename?: string | null; config?: { output_format?: string } }): string => {
  if (job.output_filename) return job.output_filename;
  const input = job.input_filename || 'result';
  const dot = lastDot(input);
  const base = dot > 0 ? input.slice(0, dot) : input;
  const ext = job.config?.output_format || (dot > 0 ? input.slice(dot + 1) : 'jpg');
  return `${base}_upscaled.${String(ext).toLowerCase()}`;
};

export const downloadFilename = (
  header: string | null | undefined,
  job: { input_filename: string; output_filename?: string | null; config?: { output_format?: string } }
): string => filenameFromContentDisposition(header) || fallbackFilename(job);
