export function clipProgress(progress: number, start = 0, end = 1): number {
  if (!Number.isFinite(progress) || end <= start) return 0;
  return Math.max(0, Math.min(1, (progress - start) / (end - start)));
}

export function frameIndex(progress: number, count: number): number {
  return Math.round(clipProgress(progress) * Math.max(0, count - 1));
}
