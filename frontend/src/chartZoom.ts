// Coordinates are fractions of the untransformed chart viewport, not screen pixels.
export type ChartZoom = {scale: number; x: number; y: number};
export const INITIAL_CHART_ZOOM: ChartZoom = {scale: 1, x: 0, y: 0};
export const MAX_CHART_ZOOM = 6;

const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(max, v));

export function zoomAt(current: ChartZoom, anchorX: number, anchorY: number, multiplier: number): ChartZoom {
  if (!Number.isFinite(multiplier) || multiplier <= 0) return current;
  const scale = clamp(current.scale * multiplier, 1, MAX_CHART_ZOOM);
  if (scale === current.scale) return current;
  if (scale === 1) return INITIAL_CHART_ZOOM;
  const x = clamp(anchorX, 0, 1), y = clamp(anchorY, 0, 1);
  const ratio = scale / current.scale;
  // Keep the chart coordinate beneath the pointer fixed, unless a viewport edge is reached.
  return {
    scale,
    x: clamp(x - (x - current.x) * ratio, 1 - scale, 0),
    y: clamp(y - (y - current.y) * ratio, 1 - scale, 0),
  };
}

export function wheelMultiplier(deltaY: number, deltaMode: number, viewportHeight: number): number {
  const pixels = deltaY * (deltaMode === 1 ? 16 : deltaMode === 2 ? viewportHeight : 1);
  return Math.exp(-clamp(pixels, -240, 240) * 0.0025);
}
