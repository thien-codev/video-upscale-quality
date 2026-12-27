// The server estimate may report the real output size (capped at 4K). Use it when present.
export interface Estimate {
  credits_required?: number;
  output_width?: number | null;
  output_height?: number | null;
  capped?: boolean;
  [key: string]: unknown;
}

export const hasOutputSize = (e: Estimate | null | undefined): boolean =>
  !!e && typeof e.output_width === 'number' && typeof e.output_height === 'number' && e.output_width > 0 && e.output_height > 0;

export const scaleButtonLabel = (scale: string, e: Estimate | null | undefined, selected: boolean): string =>
  selected && hasOutputSize(e) ? `${scale} · ${e!.output_width}×${e!.output_height}` : scale;

export const CAP_MESSAGE = 'This file is already at or above 4K, so the output is capped at 4K (3840 px on the long side).';

// Show the cap note when the server says so, or when the output size is smaller than the factor asks for
export const capMessage = (
  e: Estimate | null | undefined,
  scale: string,
  source: { w: number; h: number } | null
): string | null => {
  if (!e) return null;
  if (e.capped) return CAP_MESSAGE;
  if (source && hasOutputSize(e)) {
    const n = parseInt(scale) || 1;
    if (e.output_width! < source.w * n - 1 && e.output_height! < source.h * n - 1) return CAP_MESSAGE;
  }
  return null;
};
