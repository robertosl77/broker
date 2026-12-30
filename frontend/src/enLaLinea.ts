// decisión 274: las compras y las ventas se dibujan sobre la línea del precio
export type Spot = [number, number];  // [posición en barras, precio]

/** Dónde poner sobre la línea algo que pasó en `i`. Con `price`, el lugar entre `i` e `i + width` en que la línea está más cerca de ese
    precio (el primero, si hay varios). `pieces`: los tramos dibujados. undefined si ahí no hay línea. */
export function onLine(pieces: Spot[][], i: number, price?: number, width = 0): Spot | undefined {
  let best: Spot | undefined;
  const offer = (s: Spot) => {
    if (!best || price === undefined || Math.abs(s[1] - price) < Math.abs(best[1] - price)) best = s;
  };
  for (const piece of pieces) piece.forEach((b, k) => {
    const a = piece[Math.max(0, k - 1)], from = Math.max(a[0], i), to = Math.min(b[0], i + width);
    if (from > to) return;
    const steep = a[0] === b[0], along = (t: number): Spot => [t, a[1] + ((b[1] - a[1]) * (t - a[0])) / (b[0] - a[0])];
    const start = steep ? a : along(from), end = steep ? b : along(to);
    offer(start);
    if (price !== undefined && (start[1] - price) * (end[1] - price) < 0) offer([start[0] + ((end[0] - start[0]) * (price - start[1])) / (end[1] - start[1]), price]);
    offer(end);
  });
  return best;
}
