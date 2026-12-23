// Igual que backend/nivel1/tecnicas/tendencia.py: un cierre es máximo si supera a los `ventana` anteriores y no es
// superado por los `ventana` siguientes (mínimo, al revés); se comparan los últimos `cantidad`.
export function pivots(v: number[], ventana: number) {
  const highs: number[] = [], lows: number[] = [];
  for (let i = ventana; i < v.length - ventana; i++) {
    const left = v.slice(i - ventana, i), right = v.slice(i + 1, i + 1 + ventana);
    if (v[i] > Math.max(...left) && v[i] >= Math.max(...right)) highs.push(i);
    if (v[i] < Math.min(...left) && v[i] <= Math.min(...right)) lows.push(i);
  }
  return {highs, lows};
}
// Igual que backend/nivel1/tecnicas/patrones_precio.py (decisiones 117 y 163). Está en su propio archivo para poder
// compararlo con el de Python: tests/test_patrones_grafico.py pasa las mismas curvas por los dos.
export type PatternConfig = {ruptura_pct: number; cierres: number};
export type Pattern = {tipo: string; idx: number[]; signo: number; estado: "FORMANDO" | "RUPTURA" | "CONFIRMADO" | "SUSPENDIDO" | "FALLIDO";
  motivos: string[]; alcanzado: boolean; neck0: [number, number]; neck1: [number, number]; objetivo: number | null};
// `seguidos`: cierres consecutivos que también confirman (solo en días); `volumen` y `barrasVolumen`: para la ruptura.
export function pricePattern(v: number[], ventana: number, tolerancia: number, rupturaPct: number, seguidos: number | null,
  volumen: (number | null | undefined)[], barrasVolumen: number): Pattern | null {
  const {highs, lows} = pivots(v, ventana);
  const pts = [...highs.map((i) => [i, 1]), ...lows.map((i) => [i, -1])].sort((a, b) => a[0] - b[0]);
  const seq: number[][] = [];
  for (const [i, t] of pts) {
    const last = seq[seq.length - 1];
    if (last && last[1] === t) { if (t * v[i] > t * v[last[0]]) last[0] = i; continue; }
    seq.push([i, t]);
  }
  const near = (a: number, b: number) => Math.abs(a - b) <= ((a + b) / 2) * tolerancia / 100;
  const found: {tipo: string; idx: number[]; signo: number; k: number}[] = [];
  for (let k = 0; k < seq.length; k++) {
    if (k + 4 < seq.length) {
      const idx = seq.slice(k, k + 5).map((p) => p[0]), sg = seq[k][1];
      const [s1, , cab, , s2] = idx.map((i) => v[i]);
      if (sg * cab > sg * s1 && sg * cab > sg * s2 && near(s1, s2)) found.push({tipo: sg === 1 ? "Hombro-cabeza-hombro" : "Hombro-cabeza-hombro invertido", idx, signo: sg, k});
    }
    if (k + 2 < seq.length) {
      const idx = seq.slice(k, k + 3).map((p) => p[0]), sg = seq[k][1];
      const [a, m, b] = idx.map((i) => v[i]);
      if (near(a, b) && sg * m < Math.min(sg * a, sg * b)) found.push({tipo: sg === 1 ? "Doble techo" : "Doble piso", idx, signo: sg, k});
    }
  }
  const hch = found.filter((f) => f.tipo.startsWith("Hombro")).map((f) => new Set(f.idx));
  const list = found.filter((f) => f.tipo.startsWith("Hombro") || !hch.some((g) => f.idx.every((i) => g.has(i))))
    .sort((a, b) => a.idx[a.idx.length - 1] - b.idx[b.idx.length - 1] || a.idx.length - b.idx.length);
  let current: Pattern | null = null, other: Pattern | null = null;
  const end = v.length - 1;
  for (const f of list) {
    const sg = f.signo, ext = f.idx.filter((_, j) => j % 2 === 0).map((i) => v[i]);
    const top = sg === 1 ? Math.max(...ext) : Math.min(...ext), first = f.idx[f.idx.length - 1] + 1;
    if (v.slice(first).some((c) => sg * c > sg * top * (1 + sg * tolerancia / 100))) continue;
    const necks = f.idx.filter((_, j) => j % 2 === 1).map((i) => [i, v[i]] as [number, number]);
    const n0 = necks[0], n1 = necks[necks.length - 1];
    const at = (i: number) => n1[0] === n0[0] ? n1[1] : n0[1] + (n1[1] - n0[1]) * (i - n0[0]) / (n1[0] - n0[0]);
    const shoulders = f.tipo.startsWith("Hombro"), peak = shoulders ? f.idx[2] : f.idx[0];
    const height = shoulders ? Math.abs(v[peak] - at(peak)) : Math.abs(ext.reduce((t, c) => t + c, 0) / ext.length - n0[1]);
    if (height <= at(peak) * tolerancia / 100) continue;
    let estado: Pattern["estado"] = "FORMANDO", ruptura = -1, confirmacion = -1, objetivo = 0, cuenta = 0, alcanzado = false;
    for (let j = first; j <= end; j++) {
      const n = at(j), lado = sg * (n - v[j]), decisivo = Math.abs(lado) >= n * rupturaPct / 100;
      if (estado === "FORMANDO" || estado === "RUPTURA") {
        if (lado <= 0) { estado = "FORMANDO"; ruptura = -1; cuenta = 0; continue; }
        if (ruptura < 0) ruptura = j;
        cuenta++;
        estado = "RUPTURA";
        if (decisivo || (seguidos && cuenta >= seguidos)) { estado = "CONFIRMADO"; confirmacion = j; cuenta = 0; objetivo = at(ruptura) - sg * height; }
      } else if (lado < 0) {
        cuenta++;
        if (decisivo || (seguidos && cuenta >= seguidos)) { estado = "FALLIDO"; break; }
        estado = "SUSPENDIDO";
      } else if (lado > 0) { estado = "CONFIRMADO"; cuenta = 0; }
      if (confirmacion >= 0 && sg * v[j] <= sg * objetivo) { estado = "CONFIRMADO"; alcanzado = true; break; }
    }
    const motivos: string[] = estado === "FORMANDO" ? ["todavía no cruzó el cuello"] : estado === "RUPTURA" ? ["cruzó el cuello, pero no de forma decisiva"]
      : estado === "SUSPENDIDO" ? ["el precio volvió a pasar el cuello"] : estado === "FALLIDO" ? ["el precio recuperó el cuello"] : [];
    if (f.k >= 3) {
      const [pico, valle, picoPrevio, vallePrevio] = [0, 1, 2, 3].map((n) => v[seq[f.k - n][0]]);
      if (!(sg * pico > sg * picoPrevio && sg * valle > sg * vallePrevio)) motivos.push("no había una tendencia previa que revertir");
    }
    if (sg === -1 && confirmacion >= 0) {
      const previas = volumen.slice(Math.max(0, ruptura - barrasVolumen), ruptura), tramo = volumen.slice(ruptura, confirmacion + 1);
      const total = previas.reduce<number>((t, q) => t + (q ?? 0), 0);
      const hay = previas.length >= barrasVolumen && tramo.length > 0 && [...previas, ...tramo].every((q) => q != null) && total > 0;
      if (hay && !(Math.max(...tramo.map((q) => q ?? 0)) > total / barrasVolumen)) motivos.push("la ruptura no vino con más volumen");
    }
    const p: Pattern = {tipo: f.tipo, idx: f.idx, signo: sg, estado, motivos, alcanzado, neck0: n0, neck1: [end, at(end)], objetivo: motivos.length ? null : objetivo};
    if (!motivos.length && !alcanzado) current = p;
    if (estado !== "FALLIDO") other = p;
  }
  return current ?? other;
}
