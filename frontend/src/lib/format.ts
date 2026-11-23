/** Small display helpers. Every figure shown to the user is formatted here, in one place. */

const MB = 1024 * 1024;

/** 0.25 -> "25%", 0.075 -> "7.5%". Weights are role importance, not probabilities. */
export function formatWeight(weight: number): string {
  return `${Number((weight * 100).toFixed(1))}%`;
}

export function formatBytes(bytes: number): string {
  return bytes >= MB ? `${(bytes / MB).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function hostnameOf(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
}

export function clampPercent(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.min(100, Math.max(0, Math.round(value)));
}
