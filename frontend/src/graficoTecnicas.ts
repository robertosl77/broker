// decisión 228: al llegar un corte nuevo, el gráfico conserva las técnicas que ya mostraba hasta tener las nuevas
type Points = [number, number][];
export type TechniqueGraph = {
  techniques: {id: string; module: string; frames: string[]; params: Record<string, unknown>}[];
  overlays: {id: string; label: string; points: Points; hold?: number}[];
  oscillators: {id: string; label: string; series: {label: string; points: Points}[]; thresholds: number[]}[];
  missing: string[]; savedConfig: boolean; stamp: string;
};
/** `scope`: cuenta, rueda, día, empresa y autor. Es lo que tiene que coincidir para que una curva siga siendo válida. */
export type TechniqueResult = {scope: string; strategy: string; seq: number; data?: TechniqueGraph; error?: boolean};

/** Una respuesta vieja nunca pisa a una más nueva; una falla conserva lo último que se vio del mismo gráfico. */
export function acceptResult(old: TechniqueResult | undefined, next: TechniqueResult): TechniqueResult {
  if (old && old.seq > next.seq) return old;
  return next.error && old?.scope === next.scope ? {...next, data: old.data} : next;
}

/** Otra empresa o día con el mismo autor: se guarda el lugar de cada técnica, sin dibujar curvas ajenas.
    `hold` solo da el ancho del renglón mientras carga; ese valor no se muestra. */
export function visibleResult(result: TechniqueResult | undefined, scope: string, strategy: string): {data?: TechniqueGraph; error?: boolean} | undefined {
  if (!result) return undefined;
  if (result.scope === scope) return result;
  if (result.strategy !== strategy || !result.data) return undefined;
  const {data} = result;
  return {data: {...data, missing: [],
    overlays: data.overlays.map((o) => ({...o, points: [], hold: o.points.at(-1)?.[1] ?? o.hold})),
    oscillators: data.oscillators.map((o) => ({...o, series: o.series.map((s) => ({...s, points: []}))}))}};
}
