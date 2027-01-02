import {CompanyGraph, CompanyGraphSources, GraphIcon} from "./CompanyGraph";
import { createContext, useContext, useId, useState, useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { DayCalendar } from "./DayCalendar";
import { AuditCut, RunAudit } from "./AuditPanel";
import { INITIAL_CHART_ZOOM, MAX_CHART_ZOOM, zoomAt, wheelMultiplier } from "./chartZoom";
import { acceptResult, visibleResult, type TechniqueGraph, type TechniqueResult } from "./graficoTecnicas";
import { pivots, pricePattern, type Pattern, type PatternConfig } from "./patrones";
import { onLine } from "./enLaLinea";
import { newsExport } from "./newsExport";

// decisión 250: desde qué precio se gana vendiendo todo lo que hay, con las comisiones; y desde cuál se llega a la ganancia mínima (252)
type Gain = {gainFrom?: number | null; targetFrom?: number | null; minGain?: number};
type Asset = Gain & {
  symbol: string;
  name: string;
  kind: string;
  lots: ({ id: string; cost: number; qty?: number; pair?: number | null; day?: string; price?: number; iol?: boolean } & Gain)[];
  realized?: number;
  openResult?: number;
  prices: number[];
  last?: number;  // decisión 261: el último precio visto, si el corte no cae en una barra de 5 minutos
  curve?: [number, number][];  // decisión 139: el precio dentro de cada barra, [posición en barras, precio]; en Simulación, inventado (174)
  missing?: number[];  // barras sin precio de IOL
  filled?: {bars: number[]; curve: [number, number][]};  // decisión 237: de esas, las que se conocieron después por Yahoo
  stale?: boolean;  // sin precio al momento del corte: no se analiza
  preopen?: boolean;
  waiting?: string;  // decisión 241: todavía sin precios de hoy; el que se ve es el último de ese día
  ended?: boolean;  // decisión 195: ese día no hay precios después de esta hora
  volume: number[];
  annual_volume?: (number | null)[];
  average: (number | null)[];
  annual: number[];
  weekly?: Periods;  // decisión 180
  monthly?: Periods;  // decisión 181
  changes: (number | null)[];
};
// cierre de cada semana o de cada mes y su tendencia, ya calculada por el nivel 1; highs y lows son posiciones en closes
type Periods = {days: string[]; closes: number[]; reason: string | null;
  trend: {kind: "alcista" | "bajista" | "lateral"; broken: boolean; support: number; resistance: number; highs: number[]; lows: number[]} | null};
type Order = {
  symbol: string;
  day?: string;  // día simulado en que se envió (decisión 131)
  at: string;
  kind: string;
  side: string;
  lot: string;
  fill: string | null;
  fills?: {bar:number; at:string; price:number; qty:number}[];  // ejecuciones simuladas, también parciales (decisión 104)
  rising?: boolean;  // la compra espera a que el precio suba hasta ahí (Elder, decisión 191)
  target: number | null;  // null: compra inmediata todavía sin ejecutar (no tiene precio objetivo)
  reason: string;
  net: number | null;
  expectedNet?: number | null;  // decisión 245: lo que dejaría una venta que todavía espera, ya con las comisiones
  state?: string;
  author?: string | null;  // decisión 269: el autor que la decidió
  switched?: boolean;  // se canceló por cambiar de estrategia
  cancelled?: string;  // hora y motivo: la canceló el nivel 4 porque el precio subió de más (decisión 298)
  qty?: number;
  filled?: number;
  pair?: number | null;
  iol?: {qty: number; price?: number; at?: string};  // decisión 150: la hiciste a mano en IOL
  replaces?: string | null;  // hora de la orden que esta reemplaza (decisión 106)
};
const elderOscilador: Record<string,string> = {estocastico:"Estocástico lento",elder_ray:"Elder-Ray",williams_r:"Williams %R",indice_fuerza:"Índice de fuerza"};
type Decision = {
  elder_comparacion?: {seleccionada: string | null; referencia: string; motivo:string};
  salida?: number | null;
  propuesta?: {accion: string; modalidad: string | null; precio: number | null; cantidad: number | null; motivo: string | null} | null;
  calculos?: {neto_esperado?: number | null; costo_compra?: number | null; costo_venta_previsto?: number | null; costo_venta?: number | null; delta_minimo?: number | null};
  symbol: string;
  intencion: string;
  estado: string;
  accion: string | null;
  motivo: string | null;
  limite: number | null;
  cantidad: number | null;
  veto: string | null;
  orden: number | null;
  estimado?: number | null;  // valor estimado por el nivel 2 para la intención (decisión 83)
  direccion?: string | null;
  momento?: string | null;  // cuándo estima el nivel 2 que se alcanza el valor
  incertidumbre?: string | null;
  fundamentos?: string[] | null;
  noticias?: {hechos: number; cobertura: string; version: number | null} | null;  // decisión 100
  tendencia?: {estado: string; titulo: string | null; fecha: string | null; sin_comprobar: boolean} | null;  // decisión 187
  stamp?: string;
  autor?: string;
};
type CutSummary = { resultado: string; evaluadas: number; por_tipo: Record<string, number>; ordenes_enviadas: number; omitidos?: string[] };
// Decisión 121: recorrido que previó el nivel 2 para la hora siguiente, y cómo le fue contra la realidad
// Decisión 153: la calcula el nivel 2 con las reglas de cada autor; «linea» es el recorrido entero, con su mínimo y su máximo
type ProjectionPoint = {hora: string; precio: number};
type ExtremeError = {minimo_pct: number | null; maximo_pct: number | null};
type Projection = {autor?: string; linea?: ProjectionPoint[]; minimo?: ProjectionPoint | null; maximo?: ProjectionPoint | null; falta?: string | null; referencia?: boolean;
  stamp: string; symbol: string; intencion: string; interprete?: string | null; direccion?: string | null;
  puntos: ProjectionPoint[]; motivos: string[];
  // decisión 183: «rango» es un mínimo y un máximo hasta el cierre, sin decir cuál llega primero; «anterior», lo que daba el cálculo de antes
  rango?: boolean; anterior?: {minimo: ProjectionPoint | null; maximo: ProjectionPoint | null};
  extremos?: (ExtremeError & {real_minimo: number; real_maximo: number; barras: number; completa: boolean; anterior?: ExtremeError}) | null;
  evaluacion: {evaluados: number; total: number; hasta: string; completa: boolean; error_medio_pct: number; direccion_acertada: boolean | null} | null;
};
const pct = (n: number) => n.toLocaleString("es-AR", {maximumFractionDigits: 2}) + " %";
const bothErrors = (e: ExtremeError) => (e.minimo_pct == null ? "sin dato" : pct(e.minimo_pct)) + " en el mínimo y " + (e.maximo_pct == null ? "sin dato" : pct(e.maximo_pct)) + " en el máximo";
const projectionText = (p?: Projection) => !p ? "" : p.rango ? (!p.extremos ? "Se compara con la realidad a medida que pase el día."
    : (p.extremos.completa ? "Hasta el cierre" : "Hasta ahora") + " se alejó " + bothErrors(p.extremos) + "."
      + (p.extremos.anterior ? " Con el cálculo anterior: " + bothErrors(p.extremos.anterior) + "." : "")) : !p.evaluacion ? "Se compara con la realidad a medida que pase la hora."
  : (p.evaluacion.completa ? "Error medio " : "Hasta las " + p.evaluacion.hasta + ", error medio ") + pct(p.evaluacion.error_medio_pct)
    + (p.evaluacion.direccion_acertada == null ? "" : p.evaluacion.direccion_acertada ? " · acertó la dirección" : " · no acertó la dirección");
// el acierto de cada autor, con sus proyecciones ya cumplidas
const projectionScore = (ps: Projection[]) => {
  const done = ps.filter((p) => !p.referencia && p.evaluacion?.completa).map((p) => p.evaluacion!);
  return done.length ? {evaluadas: done.length, error_medio_pct: done.reduce((n, e) => n + e.error_medio_pct, 0) / done.length,
    direccion_pct: Math.round(100 * done.filter((e) => e.direccion_acertada).length / done.length)} : undefined;
};
// decisión 183: lo mismo para un mínimo y un máximo hasta el cierre. Cuentan los cortes con una hora cumplida, o todos al cerrar
const rangeScore = (ps: Projection[]) => {
  const done = ps.filter((p) => !p.referencia && p.rango && p.extremos && (p.extremos.completa || p.extremos.barras >= 12)).map((p) => p.extremos!);
  const mean = (es: (ExtremeError | undefined)[], k: keyof ExtremeError) => {
    const xs = es.map((e) => e?.[k]).filter((x): x is number => x != null);
    return xs.length ? xs.reduce((n, x) => n + x, 0) / xs.length : null;
  };
  const both = (es: (ExtremeError | undefined)[]): ExtremeError => ({minimo_pct: mean(es, "minimo_pct"), maximo_pct: mean(es, "maximo_pct")});
  return done.length ? {evaluadas: done.length, cerrada: done.every((e) => e.completa), ahora: both(done), antes: both(done.map((e) => e.anterior))} : undefined;
};
type Cut = {
  assets: Asset[];
  orders: Order[];
  alerts: string[];
  iaAlert?: {kind: "cuota" | "motor"; text: string; stamp: string};
  available: number;
  cash: number;
  fees: number;
  reserved: number;
  realized: number;
  openResult: number;
  decisions?: Decision[];
  dayDecisions?: Decision[];
  dayCuts?: {stamp: string; strategy: string}[];
  dayProjections?: Projection[];
  cutSummary?: CutSummary;
  source?: string;
  initial?: number;
  strategy?: string;
  holdings?: Holding[];
};
// Decisión 135: lo que la cuenta tiene de verdad en IOL y qué haría Broker con eso (nunca lo opera)
type Holding = IolPosition & {cost: number; opinion: {estado: string; accion: string | null; motivo: string | null; limite: number | null; cantidad: number | null} | null};
type IolPosition = Gain & {symbol: string; name: string; kind: string; qty: number; price?: number | null; state: string; detail?: string; lots: (Gain & {id: string; cantidad: number; costo: number; abierto: string; precio?: number; origen: string})[]};
type IolState = {connected: boolean; user: string; paused: boolean; status: string; detail: string; syncedAt: number | null; positions: IolPosition[]; cash: number | null; cash_t1: number | null; cash_at?: number | null; value: number | null; operations: IolOperation[] | null; aside: Record<string, number> | null; notice: string | null};
type IolOperation = {id: string; stamp: string; symbol: string; side: "Compra" | "Venta"; qty: number | null; done: boolean; price: number | null; state: string; currency: string};
type RealState = {connected: boolean; open?: boolean; paused: boolean; runId: string | null; stamps: string[]; preparing?: string | null; strategy: string; phase: "idle" | "running" | "ok" | "warning" | "error"; text: string};
type Medida = {estrategia: string; cortes?: number; compras: number; ventas: number; realizado: number; abierto: number; total: number; del_dia: number; comisiones: number; proyecciones: number; error_pct: number | null; error_sin_cambio_pct: number | null; direccion_pct: number | null; calidad_compra: number | null; calidad_venta: number | null;
  error_minimo_pct?: number | null; error_maximo_pct?: number | null; anterior_minimo_pct?: number | null; anterior_maximo_pct?: number | null};
type Review = {day: string | null; live: Medida | null; comparison: {dia: string; ruedas: string[]; estrategias: Medida[]; faltantes: Record<string, number>} | null};
// Estado de una orden: el simulador informa el estado exacto; el escenario escrito a mano solo la hora de ejecución.
const hasTarget = (o: Order): o is Order & {target:number} => o.target !== null && o.target !== undefined;
const isPending = (o: Order) => (o.state ? o.state === "PENDIENTE" || o.state === "PARCIAL" : !o.fill);
// decisión 147: en Real Broker propone y no envía nada. Lo suyo se dice en condicional; operaciones y tenencias son solo las de IOL
const Proposals = createContext(false);
const orderState = (o: Order, proposal = false) =>
  proposal ? (o.iol ? (o.side === "Compra" ? "La compraste en IOL" : "La vendiste en IOL") : o.state === "PARCIAL" ? "Se habría hecho en parte" : o.state === "VENCIDA" ? "No ejecutada" : o.state === "CANCELADA" ? "Retirada" : o.fill ? "Se habría hecho" : "Espera el precio") :
  o.state === "PARCIAL" ? "Parcial " + o.filled + " de " + o.qty
  : o.state === "VENCIDA" ? "Vencida"
  : o.state === "CANCELADA" ? "Cancelada" + (o.filled ? " (" + o.filled + " de " + o.qty + ")" : "")
  : o.fill ? "Ejecutada" : "Pendiente";
// decisión 245: lo que deja una venta con las comisiones de comprar y de vender descontadas; `sure` si ya se hizo entera
const saleResult = (o: Order) => {
  const n = o.side !== "Venta" ? null : isPending(o) ? o.expectedNet : o.net;
  return n == null ? null : {net: n, sure: !isPending(o), text: (isPending(o) ? "≈ " : "") + (n < 0 ? "−" : "+") + money(Math.round(Math.abs(n) / 100) * 100)};
};
const orderKey = (o: Order) => (o.day || "") + o.at + o.side + o.lot + o.symbol;
// Una decisión del nivel 3 en palabras, con su símbolo y color para el gráfico.
// decisión 122: velocidades del reloj simulado (factor y cómo se lee)
const VELOCIDADES: [number, string][] = [[1, "x1 · tiempo real"], [60, "1 s = 1 min"], [300, "1 s = 5 min"], [600, "x10 · 1 s = 10 min"], [900, "x15 · 1 s = 15 min"]];
// decisión 131: la simulación sigue día tras día; «2026-12-22» se lee «22/12» y, en el reloj, «mar 22/12»
const shortDay = (day: string) => day.slice(8, 10) + "/" + day.slice(5, 7);
const longDay = (day: string) => shortDay(day) + "/" + day.slice(0, 4);
const monthYear = (day: string) => ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][Number(day.slice(5, 7)) - 1] + " " + day.slice(0, 4);
const weekDay = (day: string) => ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"][new Date(day + "T12:00:00Z").getUTCDay()] + " " + shortDay(day);
const velocidad = (n: number) => (VELOCIDADES.find(([f]) => f === n)?.[1] ?? "1 s = " + n / 60 + " min");  // una rueda anterior conserva la suya
// decisión 157: la hora inicial va de la apertura a la última media hora de la rueda
const HORA_MINIMA = 630, HORA_MAXIMA = 1050;
const enHora = (m: number) => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
const mediaHora = (hora: string, sentido: 1 | -1) => {
  const m = hora ? Number(hora.slice(0, 2)) * 60 + Number(hora.slice(3)) : HORA_MINIMA;
  return enHora(Math.max(HORA_MINIMA, Math.min(HORA_MAXIMA, sentido > 0 ? Math.floor(m / 30) * 30 + 30 : Math.ceil(m / 30) * 30 - 30)));
};
const ETIQUETA_OPCION: Record<string, string> = {mecanico: "mecánico", ollama: "Ollama", ollama_express: "Ollama express", gemini: "Gemini", ema:"EMA", macd:"MACD", estocastico:"Estocástico lento", elder_ray:"Elder-Ray", williams_r:"Williams %R", indice_fuerza:"Índice de Fuerza"};  // decisiones 120 y 155

function decisionLabel(d: Decision) {
  if (d.estado === "INTERRUMPIDA") return { glyph: "!", tone: "neg", text: "Corte interrumpido" };
  if (d.estado === "NO_EVALUABLE") return { glyph: "?", tone: "muted", text: "No evaluable" };
  if (d.accion === "COMPRAR") return { glyph: "C", tone: "buy", text: "Compra enviada" + (d.limite ? " a " + money(d.limite) : "") };
  if (d.accion === "VENDER") return { glyph: "V", tone: "sell", text: "Venta enviada" + (d.limite ? " a " + money(d.limite) : "") };
  // decisión 106: revisión de una orden pendiente
  if (d.accion === "MODIFICAR") return { glyph: d.intencion === "VENTA" ? "V" : "C", tone: d.intencion === "VENTA" ? "sell" : "buy", text: "Orden cambiada" + (d.limite ? " a " + money(d.limite) : "") };
  if (d.accion === "CANCELAR") return { glyph: "E", tone: "wait", text: "Orden cancelada" };
  if (d.accion === "MANTENER") return { glyph: "E", tone: "wait", text: "Orden mantenida" };
  return { glyph: "E", tone: "wait", text: "Esperar" + (d.veto ? " (" + d.veto.toLowerCase().replace(/_/g, " ") + ")" : "") };
}
const DECISION_RANK = ["!", "C", "V", "E", "?"];
// decisión 267: la marca resume su tramo. Una espera no tapa una operación, y si hubo compras y ventas van los dos íconos
type Side = "Compra" | "Venta";
const sideOf = (d: Decision): Side => d.intencion === "VENTA" ? "Venta" : "Compra";
const isOperation = (d: Decision) => ["C", "V"].includes(decisionLabel(d).glyph);
function cutGlyphs(ds: Decision[]) {
  const labels = ds.map(decisionLabel).sort((a, b) => DECISION_RANK.indexOf(a.glyph) - DECISION_RANK.indexOf(b.glyph));
  const main = ["!", "C", "V"].flatMap((g) => labels.find((l) => l.glyph === g) || []);
  return main.length ? main : labels.slice(0, 1);
}
declare const __BROKER_BUILD__: {commit:string; dirty:boolean; builtAt:string};
type CodeInfo = {commit:string; branch?:string; date?:string|null; dirty:boolean};
type ServerVersion = {running:CodeInfo&{startedAt:number}; disk:CodeInfo; restartNeeded:boolean};
type AgendaStep = {key: string; label: string; planned: string; actual: string | null; status: "ok" | "warning" | "error" | "pending" | "running"; detail: string; next: string | null; note?: string; action?: boolean};
type NewsGraphTarget = {symbol:string; name:string; version:number; modes:Partial<Record<"real"|"simulation",boolean>>; match:string; identityVerified:boolean};
type NewsQuality = {temporalNodes:number; factsWithoutEventDate:number; sourcesWithPublication:number; redirectSources:number; isolatedNodes:string[]; isolatedOriginalNodes?:string[]; isolatedWithoutImpacts:string[]; danglingReferences:number};
type NewsIdentity = {state:"matched"|"ambiguous"|"unresolved"; id?:string; name?:string; aliases?:{name:string; source:string; url?:string}[]; symbols?:string[]; candidates?:string[]; unverifiedSymbols?:string[]};
type EventMatch = {nodes:string[]; method:string; reason:string; score?:number; sharedWords?:string[]};
type EventGroup = {algorithm:string; state:"candidate"; members:string[]; articles:string[]; claims:string[]; matches:EventMatch[]; publicationDates:string[]; eventDateEvidence?:{node:string;date:string}[]; referencedEntities:string[]; sourceUrls:number; independentSourcesVerified:boolean; availableAt:number|null};
type EventConsolidation = {algorithm:string; candidateEvents:number; articles:number; linkedArticles:number; unlinkedArticles:number; legacyClaims:number; linkedClaims:number; review:EventMatch[]; groups:string[]};
type NewsGraph = {eventConsolidation?:EventConsolidation; identityReview?:{nodes:string[]; labels:string[]; reason:string}[];freeCoverage?:{companies:number;archivedOnly:number;available:number;shown:number;byCompany:{symbol:string;shown:number;archived:boolean}[]};generatedAt:number; model:string; provider?:string; nodes:{id:string; label:string; kind:string; detail:string; topic?:string; companyGraph?:NewsGraphTarget; companyIdentity?:NewsIdentity; newsRole?:"article"|"legacy_claim"; eventGroupId?:string; eventGroup?:EventGroup; aliases?:string[]; publishedAt?:string; otherDetails?:string[]; sources:number[]; eventDate?:string|null; validFrom?:string|null; validTo?:string|null; confirmation?:string|null; incorporatedAt?:number}[]; edges:{from:string; to:string; label:string; derived?:string; sources:number[]; validFrom?:string|null; validTo?:string|null; confirmation?:string|null}[]; sources:{title:string;url:string;publishedAt?:string|null;publishedAtBasis?:string|null;otherPublishedAt?:string[];origin?:string;feed?:string;ai?:string;linkCheck?:string;redirect?:boolean}[]; evidence:{text:string;sources:number[]}[]};
type NewsProgress = {completed:number; total:number; stage:string};
type ResearchFlow = {planned:number; completed:number; remaining:number; percent:number|null; failed?:number; pending?:number; running?:number; lastSuccessfulAt?:number|null; latestCoveredEnd?:number|null; missing:{scopeKind:string;scopeKey:string;start:number;end:number;status:string}[]};
type ResearchScope = ResearchFlow & {scopeKind:string; scopeKey:string; flow:string};
type StartupGap = {scopeKind:string; scopeKey:string; start:number; end:number};
type NewsStartup = {limitedSources?:boolean; status:string; sessionDay:string; authorized:boolean; requiresConfirmation:boolean; decision:string|null; manualPaused:boolean; newsGateOpen:boolean; missing:StartupGap[]; policy?:"preguntar"|"esperar"|"operar"};
type NewsSchedule = {manual?:boolean;clock:"simulation"|"real";clockAt:number;incrementalMinutes:number; minMinutes:number; maxMinutes:number; agenda:boolean; agendaWindow:string; nextExecution:number|null; reason:string|null};
type AcquisitionPart = {key:string;status:string;detail?:string;returned?:number};
type AcquisitionSource = {key:string;label:string;configured:boolean;status:string;scope:string[];searchedScope:string[];stored:number;oldest:number|null;newest:number|null;lastAttempt:number|null;requestedFrom:number|null;requestedTo:number|null;finishedAt:number|null;parts:AcquisitionPart[];detail:string;limitation:string;manual:boolean;retryAt:number|null};
type Acquisition = {sources:AcquisitionSource[];stored:number;oldest:number|null;newest:number|null;lookbackDays:number;retentionDays:number;manual:boolean;companies:number};
type NewsState = {acquisition?:Acquisition;quality?:NewsQuality|null;activity?:{status:string;detail:string};schedule?:NewsSchedule; startup?:NewsStartup; research?:{flows:Record<string,ResearchFlow>; scopes?:ResearchScope[]};progress?:NewsProgress|null; canManage:boolean;configured:boolean; otherDay?:string; graph:NewsGraph|null; status:string; detail:string};
type DataAlert = {source:string; text:string};
type Status = {
  maPeriods?: number[];
  trend?: {ventana: number; cantidad: number};
  levels?: {tolerancia_pct: number; toques: number};
  patterns?: PatternSettings;
  chartHidden?: string[];
  cutMinutes?: number;
  visualCutMinutes?: number;
  mode:"simulation"|"real";
  realEpoch:number;
  realAgenda:AgendaStep[];
  real:RealState;
  simStrategy:string;
  dataAlerts?: DataAlert[];
  news:NewsState;
  simulation: {runId: string; virtualEpoch: number; speed?: number; curve?: number; stopped?: boolean; oneDay?: boolean; thenRandom?: boolean; dayDone?: boolean; replay?: string|null; noMoreDays?: boolean; randomFrom?: string|null; realResult?: number|null; waitAt?: number|null} | null;
  agenda: AgendaStep[];
  accountContext: string;
  email: string;
  stamps: string[];
  revision: number;
  paused: boolean;
  online: boolean;
  working?: boolean;
  inWindow: boolean;
  events: { at: number; id: number; source: string; text: string }[];
};
type Google = {
  accounts: {
    id: {
      initialize: (o: {
        client_id: string;
        callback: (c: { credential: string }) => void;
      }) => void;
      renderButton: (el: HTMLElement, o: object) => void;
    };
  };
};
declare global {
  interface Window {
    google?: Google;
  }
}
const money = (n: number) =>
  "$ " + (n / 100).toLocaleString("es-AR", { maximumFractionDigits: 2 });
const percent = (n: number | null) =>
  n === null ? "—" : (n > 0 ? "+" : "") + n.toFixed(2).replace(".", ",") + " %";
const human = (s: string) =>
  s.slice(0, 10).split("-").reverse().join("/") + " · " + s.slice(11) + " ART";
class ApiFailure extends Error {
  constructor(readonly status: number, message: string) {super(message);}
}
async function api<T>(path: string, body?: object, context?: string): Promise<T> {
  const timeout = path==="auth/google" ? 25000 : path==="status" || path==="auth/config" ? 15000 : undefined;
  const controller = timeout ? new AbortController() : undefined;
  const timer = timeout ? window.setTimeout(()=>controller?.abort(),timeout) : undefined;
  try {
    const r = await fetch("/api/" + path, {
      cache: "no-store",
      signal: controller?.signal,
      headers: {
        ...(context ? {"X-Broker-Account": context} : {}),
        ...(body ? {"Content-Type": "application/json", "X-Broker": "panel"} : {}),
      },
      ...(body ? {method: "POST", body: JSON.stringify(body)} : {}),
    });
    if (!r.ok) {
      // Solo estas rutas devuelven mensajes de diagnóstico controlados del servidor.
      if (path.startsWith("iol/") || path.startsWith("companies") || path.startsWith("calibration/") || path === "simulation/days" || path.startsWith("simulation/audit?")) {
        const data = await r.json().catch(() => null);
        throw Error(typeof data?.detail === "string" ? data.detail : "No se pudo completar. Volvé a intentar.");
      }
      if (path === "auth/google" || path === "status" || path === "auth/config") {
        const data = await r.json().catch(() => null);
        throw new ApiFailure(r.status, path==="auth/google" && r.status===403
          ? "Esta cuenta no tiene acceso a Broker. Probá con otra."
          : typeof data?.detail==="string" && data.detail!=="Unauthorized" ? data.detail
          : path==="status" && r.status===401 ? "La sesión venció o no está disponible."
          : path==="auth/google" ? "No se pudo validar el acceso." : "No se pudo comprobar la sesión de Broker.");
      }
      if (path === "news/models" || path === "news/connections") {
        const data = await r.json().catch(() => null);
        if (typeof data?.detail === "string") throw Error(data.detail);
        if (r.status === 401 || r.status === 403) throw Error("No tenés autorización para configurar la IA.");
        if (r.status === 409) throw Error("La sesión cambió. Volvé a abrir la configuración.");
      }
      throw Error(String(r.status));
    }
    return await r.json();
  } catch(e) {
    if (controller?.signal.aborted) throw Error(path==="auth/google"
      ? "El servidor no terminó de validar el acceso. Volvé a intentar."
      : "El servidor no respondió a tiempo. Volvé a intentar.");
    throw e;
  } finally {
    if (timer!==undefined) window.clearTimeout(timer);
  }
}
const Brand = () => (
  <div className="brand">
    <span className="logo" />
    Broker
  </div>
);
type AuthConfig = { clientId: string };
let googleLoading: Promise<void> | undefined;
function loadGoogle(): Promise<void> {
  if (window.google) return Promise.resolve();
  if (!googleLoading) googleLoading = new Promise<void>((resolve,reject) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    const fail=()=>{window.clearTimeout(timer);script.remove();googleLoading=undefined;reject(Error("Google no disponible"));};
    const timer=window.setTimeout(fail,15000);
    script.onload=()=>{window.clearTimeout(timer);window.google?resolve():fail();};
    script.onerror=fail;
    document.head.appendChild(script);
  });
  return googleLoading;
}
function Login({ authenticate, retrySession }: {
  authenticate: (credential:string, checking:()=>void)=>Promise<void>;
  retrySession: ()=>Promise<void>;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [config, setConfig] = useState<AuthConfig>();
  const [message, msg] = useState("Ingresá con tu cuenta de Google.");
  const [busy,setBusy] = useState(false);
  const entering=useRef(false);
  const [retry,setRetry] = useState(0);
  const [loadFailed,setLoadFailed] = useState(false);
  useEffect(() => {
    let live = true;
    setLoadFailed(false);
    api<AuthConfig>("auth/config").then(c => {
      if (!live) return;
      setConfig(c);
      msg(c.clientId?"Ingresá con tu cuenta de Google.":"Acceso no configurado. Contactá al administrador de Broker.");
    }).catch(() => {if(live){msg("No se pudo consultar el servidor de Broker.");setLoadFailed(true);}});
    return () => { live = false; };
  }, [retry]);
  useEffect(() => {
    if (!config?.clientId) return;
    let live = true;
    loadGoogle().then(() => {
      if (!live || !ref.current || !window.google) return;
      const google = window.google.accounts.id;
      ref.current.replaceChildren();
      google.initialize({
        client_id: config.clientId,
        callback: async c => {
          if (!live || entering.current) return;
          entering.current = true;
          setBusy(true);
          msg("Validando acceso con Google…");
          try {
            await authenticate(c.credential, ()=>{if(live)msg("Comprobando la sesión de Broker…");});
          } catch(e) {
            if (live) msg(e instanceof TypeError ? "Sin conexión con el servidor. Volvé a intentar." : e instanceof Error ? e.message : "No se pudo validar el acceso. Volvé a intentar.");
          } finally {
            entering.current = false;
            if(live)setBusy(false);
          }
        }
      });
      google.renderButton(ref.current,{theme:"outline",size:"large",text:"signin_with",locale:"es"});
    }).catch(() => {if(live){msg("No se pudo conectar con Google. Volvé a intentar.");setLoadFailed(true);}});
    return () => { live=false; };
  },[config?.clientId,retry]);
  async function check(){
    if(entering.current)return;
    entering.current=true;
    setBusy(true);
    msg("Comprobando la sesión de Broker…");
    try { await retrySession(); }
    catch(e){msg(e instanceof Error?e.message:"No se pudo comprobar la sesión.");}
    finally{entering.current=false;setBusy(false);}
  }
  return <div className="wrap"><div className="login panel">
    <Brand/><h2>Ingresá a tu panel</h2>
    <div ref={ref}/><p role="status">{message}</p>
    {loadFailed?<button type="button" disabled={busy} onClick={()=>{setConfig(undefined);setRetry(n=>n+1);}}>Reintentar conexión</button>:
      !!config?.clientId&&!busy&&<button type="button" onClick={()=>void check()}>Comprobar sesión</button>}
  </div></div>;
}
// decisión 104: qué significa cada ícono de operación, en un solo lugar para todas las empresas
function IconLegend({proposals = false}: {proposals?: boolean}) {
  const ej = (side:string, kind:string, state:string, fill:string|null): Order => ({symbol:"", at:"", side, kind, lot:"", fill, target:null, reason:"", net:null, state, pair:1});
  return <details className="icon-legend">
    <summary title="Qué significa cada ícono">ⓘ Íconos</summary>
    <div className="icon-legend-body" role="note">
      <div><Marker o={ej("Compra","Inmediata","EJECUTADA","x")}/> Compra inmediata (redonda)</div>
      <div><Marker o={ej("Compra","Programada","EJECUTADA","x")}/> Compra programada (cuadrada)</div>
      <div><Marker o={ej("Venta","Programada","EJECUTADA","x")}/> Venta (azul); el número es el lote</div>
      <div><Marker o={ej("Compra","Programada","PENDIENTE",null)}/> {proposals ? "Propuesta que espera el precio (borde); si el precio llega, se rellena" : "Enviada, todavía sin ejecutar (borde); al ejecutarse se rellena"}</div>
      <div><Marker o={ej("Compra","Programada","VENCIDA",null)}/> {proposals ? "Propuesta que no se dio (tachada)" : "Vencida o cancelada sin ejecutar (tachada)"}</div>
      <div><svg width="34" height="16" className="fill-link buy"><polyline fill="none" points="4,1 4,12 26,12"/><circle cx="28" cy="12" r="3.5"/></svg> Línea en ángulo: de la marca (corte en que se envió) al punto donde se ejecutó, a su precio y su hora; si IOL la ejecutó en partes, un punto por parte</div>
      <div><b style={{color:"var(--blue)"}}>+$</b> Lo que deja cada venta, con las comisiones de comprar y de vender ya descontadas (rojo si pierde). Con «≈», todavía no se vendió: es lo que dejaría</div>
      <div><span className="legend-glyph">C V E ? !</span> Arriba de cada corte: compra, venta, esperar, no evaluable, interrumpido. «E» solo si no hubo operaciones; si hubo compras y ventas, van las dos. Tocá una para ver el detalle abajo</div>
    </div>
  </details>;
}
function Marker({ o }: { o: Order }) {
  const proposal = useContext(Proposals);
  return (
    <span
      style={
        {
          "--c": o.side === "Compra" ? "var(--teal)" : "var(--blue)",
        } as React.CSSProperties
      }
      className={"mark " + (o.kind === "Programada" ? "scheduled " : "") + (isPending(o) ? "pending" : o.fill ? "" : "expired")}
      title={o.side + " " + o.kind.toLowerCase() + " · " + orderState(o, proposal).toLowerCase()}
    >
      {o.side[0]}{o.pair ?? ""}
    </span>
  );
}
// el cuello prolongado hasta la barra `i`
function neckNow(p: Pattern, i: number): [number, number] {
  const [i0, v0] = p.neck0, [i1, v1] = p.neck1;
  return [i, i1 === i0 ? v1 : v0 + (v1 - v0) * (i - i0) / (i1 - i0)];
}
const patternState = (p: Pattern) => p.objetivo !== null ? "confirmado" : ({FORMANDO: "formándose", RUPTURA: "sin confirmar", CONFIRMADO: "sin objetivo", SUSPENDIDO: "en duda", FALLIDO: "fallido"} as const)[p.estado] + ": " + p.motivos.join("; ");
type CutMark = { stamp: string; i: number; members: string[] };
const TREND = {ventana: 5, cantidad: 2};
const PATTERNS = {ruptura_pct: 1, cierres: 2, dias: 20, barras: 20};
const LEVELS = {tolerancia_pct: 1, toques: 2};  // valores iniciales; los vigentes llegan en el estado
type PatternSettings = PatternConfig & {dias: number; barras: number};  // dias y barras: con cuántas se compara el volumen
type TrendLine = {edge: "soporte" | "resistencia"; from: [number, number]; end: number; points: [number, number][]};
// Igual que backend/nivel1/tecnicas/soporte_resistencia.py (decisión 115): soporte más cercano debajo del último
// precio y resistencia más cercana arriba, agrupando máximos y mínimos a menos de `tolerancia` % entre sí.
function priceLevels(v: number[], ventana: number, tolerancia: number, toques: number) {
  const {highs, lows} = pivots(v, ventana);
  const prices = [...highs, ...lows].map((i) => v[i]).sort((a, b) => a - b);
  const groups: number[][] = [];
  for (const p of prices) {
    const g = groups[groups.length - 1];
    if (g) { const mean = g.reduce((t, q) => t + q, 0) / g.length; if (Math.abs(p - mean) <= mean * tolerancia / 100) { g.push(p); continue; } }
    groups.push([p]);
  }
  const levels = groups.filter((g) => g.length >= toques).map((g) => ({value: g.reduce((t, q) => t + q, 0) / g.length, touches: g.length}));
  const last = v[v.length - 1];
  const below = levels.filter((l) => l.value < last), above = levels.filter((l) => l.value > last);
  return {support: below[below.length - 1] ?? null, resistance: above[0] ?? null};
}
function trendLines(v: number[], ventana: number, cantidad: number): {kind: "alcista" | "bajista" | "lateral"; lines: TrendLine[]} | null {
  const {highs, lows} = pivots(v, ventana);
  if (highs.length < cantidad || lows.length < cantidad) return null;
  const h = highs.slice(-cantidad), l = lows.slice(-cantidad);
  const dir = (idx: number[]) => idx.every((k, j) => j === 0 || v[k] > v[idx[j - 1]]) ? 1 : idx.every((k, j) => j === 0 || v[k] < v[idx[j - 1]]) ? -1 : 0;
  const dh = dir(h), dl = dir(l);
  const kind = dh === 1 && dl === 1 ? "alcista" : dh === -1 && dl === -1 ? "bajista" : "lateral";
  const line = (idx: number[], edge: TrendLine["edge"]): TrendLine => {
    const i0 = idx[0], i1 = idx[idx.length - 1], slope = i1 === i0 ? 0 : (v[i1] - v[i0]) / (i1 - i0);
    return {edge, from: [i0, v[i0]], end: v[i1] + slope * (v.length - 1 - i1), points: idx.map((k) => [k, v[k]] as [number, number])};
  };
  const lines = kind === "alcista" ? [line(l, "soporte")] : kind === "bajista" ? [line(h, "resistencia")] : [line(l, "soporte"), line(h, "resistencia")];
  return {kind, lines};
}
// decisión 180: en Semanal y en Mensual la tendencia no se vuelve a calcular acá, es la del nivel 1
function periodLines({closes: v, trend: t}: Periods): ReturnType<typeof trendLines> {
  if (!t) return null;
  const line = (idx: number[], edge: TrendLine["edge"], end: number): TrendLine => ({edge, from: [idx[0], v[idx[0]]], end, points: idx.map((k) => [k, v[k]] as [number, number])});
  const low = line(t.lows, "soporte", t.support), high = line(t.highs, "resistencia", t.resistance);
  return {kind: t.kind, lines: t.kind === "alcista" ? [low] : t.kind === "bajista" ? [high] : [low, high]};
}
const stampMinutes = (stamp: string) => Number(stamp.slice(11, 13)) * 60 + Number(stamp.slice(14, 16));
type Tag = {key: string; text: string; short: string; price: number; from: number; plain?: boolean; title?: string};
/** Separa alturas para que los nombres no se pisen: conserva el orden y no se sale de los bordes. */
function spread(ys: number[], gap: number, min: number, max: number) {
  const order = ys.map((_, i) => i).sort((a, b) => ys[a] - ys[b]), out = [...ys];
  order.forEach((i, k) => { out[i] = Math.max(out[i], k ? out[order[k - 1]] + gap : min); });
  order.reverse().forEach((i, k) => { out[i] = Math.min(out[i], k ? out[order[k - 1]] - gap : max); });
  return out;
}
// decisión 158: signo de pregunta con su explicación. Se abre al apoyar el mouse, con el teclado o al tocarlo, y no mueve nada
function Help({about, children}: {about: string; children: ReactNode}) {
  const id = useId();
  return <span className="help"><button type="button" aria-label={"Qué es: " + about} aria-describedby={id} onKeyDown={(e) => { if (e.key === "Escape") e.currentTarget.blur(); }}>?</button>
    <span className="help-text" role="tooltip" id={id}>{children}</span></span>;
}
const DAY_SHARE = 0.65;  // decisión 174: parte del alto que ocupa, como mínimo, lo que se movió el día
// el tercero (el stop de Elder) no puede ser verde: ese es el color del precio
const TECH_COLORS = ["#8963d2", "#d97706", "var(--tech-3)", "#bc5379", "#476ec5", "#94751c"];
// decisión 262: el precio desde el último corte hasta ahora. Solo para el dibujo: los autores deciden en su corte
function usePriceNow(context: string, enabled: boolean, symbol: string, stamp: string): [number, number][] {
  const key = symbol + stamp, [got, setGot] = useState<{key: string; curve: [number, number][]}>();
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    const load = () => {
      if (document.hidden) return;
      api<{curve: [number, number][]}>("iol/now?" + new URLSearchParams({symbol, after: stamp}), undefined, context)
        .then((x) => { if (live) setGot({key, curve: x.curve}); }).catch(() => undefined);
    };
    load();
    const timer = window.setInterval(load, 5000);
    return () => { live = false; window.clearInterval(timer); };
  }, [context, enabled, symbol, stamp]);
  return enabled && got?.key === key ? got.curve : [];
}
function useTechniqueGraph(context:string, run:string, day:string, stamp:string, symbol:string, strategy:string, enabled:boolean) {
  const scope = [context,run,day,symbol,strategy].join("|");
  const [result,setResult] = useState<TechniqueResult>();
  const seq = useRef(0), current = useRef(scope);
  current.current = scope;
  useEffect(()=>{
    if(!enabled || !day || !stamp) return;
    const timer=setTimeout(()=>{
      const own={scope,strategy,seq:++seq.current};
      // con la simulación rápida llega otro corte antes que la respuesta: sirve igual mientras sea del mismo gráfico
      const save=(rest:Pick<TechniqueResult,"data"|"error">)=>{if(current.current===scope)setResult(old=>acceptResult(old,{...own,...rest}));};
      const q=new URLSearchParams({day,stamp,symbol,strategy,...(run?{runId:run}:{})});
      api<TechniqueGraph>("iol/chart-techniques?"+q,undefined,context).then(data=>save({data}),()=>save({error:true}));
    },150);
    return ()=>clearTimeout(timer);
  },[scope,stamp,enabled]);
  return enabled ? visibleResult(result,scope,strategy) : undefined;
}
// `x` y `width` son los del gráfico de precios: la misma hora cae en la misma vertical, también con zoom
function OscillatorGraph({item,x,width}: {item:TechniqueGraph["oscillators"][number];x:(i:number)=>number;width:number}) {
  const all=item.series.flatMap(s=>s.points.map(p=>p[1])).concat(item.thresholds);
  const lo=Math.min(...all),hi=Math.max(...all);
  const y=(n:number)=>72-60*(n-lo)/Math.max(1e-9,hi-lo);
  return <div className="n1-oscillator"><div className="row"><b>{item.label}</b><small className="sub">Al corte · valor del Nivel 1</small></div>
    <svg viewBox={"0 0 "+width+" 86"} role="img" aria-label={item.label}>
      {item.thresholds.map((v,i)=><g key={i}><line x1={10} x2={width-10} y1={y(v)} y2={y(v)} stroke="currentColor" opacity=".35" strokeDasharray="4 3"/><text x="14" y={Math.max(9,y(v)-3)} fontSize="9" fill="currentColor">{v}</text></g>)}
      {item.series.map((line,i)=><g key={line.label}><polyline points={line.points.map(([j,v])=>x(j)+","+y(v)).join(" ")} stroke={TECH_COLORS[i%TECH_COLORS.length]} strokeWidth="1.7" fill="none"/>{line.points.length===1&&<circle cx={x(line.points[0][0])} cy={y(line.points[0][1])} r="3" fill={TECH_COLORS[i%TECH_COLORS.length]}/>}</g>)}
    </svg>
    <div className="labels">{item.series.map((line,i)=><span key={line.label} style={{color:TECH_COLORS[i%TECH_COLORS.length]}}>━ {line.label}: {line.points.at(-1)?.[1].toLocaleString("es-AR",{maximumFractionDigits:2}) ?? "…"}</span>)}</div>
  </div>;
}
function Chart({
  a,
  orders,
  picked,
  pick,
  cuts = [],
  cutStamp,
  cutSide,
  onCut,
  decisions = [],
  projections = [],
  summary,
  highlight,
  trendCfg = TREND,
  levelCfg = LEVELS,
  patternCfg = PATTERNS,
  chartHidden = [],
  context,
  day,
  experts,
  author,
  priceAt,
  fresh,
  isReal,
  range,
  graph, graphError, graphEnabled=true,
  owned,
}: {
  a: Asset;
  orders: Order[];
  picked?: Order;
  pick: (o: Order) => void;
  cuts?: CutMark[];
  cutStamp?: string;
  cutSide?: Side;
  onCut?: (stamp: string, side?: Side) => void;
  decisions?: Decision[];
  projections?: Projection[];
  author: string;  // la estrategia que se mira
  priceAt?: string;  // hora del último corte
  fresh?: boolean;  // decisión 262: el precio que se muestra es posterior al del corte
  isReal: boolean;
  summary?: {evaluadas: number; error_medio_pct: number; direccion_pct: number};
  range?: ReturnType<typeof rangeScore>;
  highlight?: (o: Order) => boolean;
  trendCfg?: {ventana: number; cantidad: number};
  levelCfg?: {tolerancia_pct: number; toques: number};
  patternCfg?: PatternSettings;
  chartHidden?: string[];
  context?: string;
  day?: string;
  experts?: ReactNode;
  graph?: TechniqueGraph; graphError?: boolean; graphEnabled?:boolean;
  owned?: IolPosition;  // decisión 244: lo que tenés de verdad de esta empresa, con cualquier estrategia
}) {
  const [span, setSpan] = useState<"dia" | "semanas" | "meses" | "anio">("dia"),
    // decisión 116: de entrada se ve todo; lo que el usuario apaga se guarda en su cuenta y se recuerda
    [hidden, setHidden] = useState<string[]>(chartHidden),
    [w, width] = useState(400);
  const [hiddenTech,setHiddenTech] = useState<string[]>([]);
  const techOn = (id:string)=>!hiddenTech.includes(id);
  const toggleTech = (id:string)=>setHiddenTech(old=>old.includes(id)?old.filter(x=>x!==id):[...old,id]);
  const proposal = useContext(Proposals);  // decisión 147: en Real, lo de Broker va en condicional
  const supposed = a.lots.filter((l) => !l.iol);  // lo que compraste a mano se ve como tuyo, no como propuesta (decisión 150)
  const supposedResult = supposed.length === a.lots.length ? a.openResult ?? 0 : supposed.reduce((n, l) => n + ((a.prices.at(-1) || 0) - l.cost) * (l.qty ?? 1), 0);
  const shown = (k: string) => !hidden.includes(k);
  const toggle = (k: string) => {
    const next = shown(k) ? [...hidden, k] : hidden.filter((h) => h !== k);
    setHidden(next);
    if (context) void api("settings", {key: "grafico.ocultos", value: next}, context).catch(() => undefined);
  };
  // sin historia diaria no hay semanas ni meses que mostrar: queda el día
  const month = span === "meses", chosen = month ? a.monthly : span === "semanas" ? a.weekly : undefined, periods = chosen?.closes.length ? chosen : undefined, year = span === "anio", wide = year || !!periods;
  // en Semanal y en Mensual, Broker solo mira la tendencia: lo demás no se dibuja
  const frame = periods ? (month ? "1M" : "1W") : year ? "1D" : "5min";
  const uses = (module:string, f:string) => !!graph?.techniques.some(t=>t.module===module && t.frames.includes(f));
  const hasTrend=uses("tendencia",frame), hasLevels=!periods&&uses("soporte_resistencia",frame),
    hasPattern=!periods&&uses("patrones_precio",frame), hasAverages=!periods&&uses("medias_moviles","1D"),
    hasVolume=uses("confirmacion_volumen","5min");
  const paramsFor=(module:string,f:string)=>graph?.techniques.find(t=>t.module===module&&t.frames.includes(f))?.params || {};
  const trendP={...trendCfg,...paramsFor("tendencia",frame)}, levelP={...levelCfg,ventana:trendP.ventana,...paramsFor("soporte_resistencia",frame)},
    patternP={...patternCfg,ventana:trendP.ventana,tolerancia_pct:levelP.tolerancia_pct,...paramsFor("patrones_precio",frame)};
  const effectiveMA=graph?.techniques.filter(t=>t.module==="medias_moviles"&&t.frames.includes("1D")).flatMap(t=>Array.isArray(t.params.periodos)?t.params.periodos.filter((p):p is number=>typeof p==="number"):[]) || [];
  const trend = hasTrend && shown("tendencia"), levelsOn = hasLevels && shown("niveles"), patternOn = hasPattern && shown("patrones"), averages = hasAverages && shown("medias"),
    showOrders = shown("operaciones"), showFills = shown("ejecuciones"), volume = hasVolume && shown("volumen"),
    projOn = shown("proyeccion");
  const ref = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(INITIAL_CHART_ZOOM);
  useLayoutEffect(() => {
    setZoom(INITIAL_CHART_ZOOM);
  }, [a.symbol, day, span]);
  useEffect(() => {
    const chart = ref.current!;
    // Listener no pasivo: solo Ctrl + rueda dentro del gráfico reemplaza el zoom del navegador.
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const rect = chart.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = (event.clientX - rect.left) / rect.width;
      const y = (event.clientY - rect.top) / rect.height;
      const factor = wheelMultiplier(event.deltaY, event.deltaMode, rect.height);
      setZoom(previous => zoomAt(previous, x, y, factor));
    };
    chart.addEventListener("wheel", onWheel, {passive: false});
    return () => chart.removeEventListener("wheel", onWheel);
  }, []);
  // Medir el ancho antes de pintar: así el gráfico no aparece angosto y después se estira (salto de pantalla).
  useLayoutEffect(() => {
    width(Math.max(200, ref.current!.getBoundingClientRect().width));
    const r = new ResizeObserver(([e]) =>
      width(Math.max(200, e.contentRect.width)),
    );
    r.observe(ref.current!);
    return () => r.disconnect();
  }, []);
  const v = periods ? periods.closes : year ? a.annual : a.prices;
  // decisión 154: lo que falta de la rueda ocupa siempre la misma franja, a la derecha, y la proyección se acomoda ahí hasta donde
  // termina. Así la curva usa el resto del ancho y no se mueve al cambiar de corte o de autor. Cerca del cierre la franja se achica.
  const waiting = !wide && !!a.waiting;  // decisión 241: el día preparado, con sus horas y sin precios
  // decisión 261: con precios reales el dibujo llega hasta el último precio, aunque la barra de 5 minutos no haya terminado
  const byMinute = !wide && !!a.curve?.length, now = byMinute ? Math.max(v.length - 1, a.curve![a.curve!.length - 1][0]) : v.length - 1;
  const ahead = !wide && projOn && !a.preopen ? Math.max(0, 90 - now) : 0, share = Math.min(w < 560 ? 0.22 : 0.11, ahead / 90);
  const proj = !wide && projOn ? (cutStamp ? projections.find((p) => p.stamp === cutStamp.slice(11)) : projections.at(-1)) : undefined;
  const projAt = (p: ProjectionPoint) => ({i: (Number(p.hora.slice(0, 2)) * 60 + Number(p.hora.slice(3, 5)) - 630) / 5, precio: p.precio});
  const projEnds = ([["Mín.", proj?.minimo], ["Máx.", proj?.maximo]] as const).flatMap(([name, p]) => p ? [{name, hora: p.hora, ...projAt(p)}] : []);
  const projLine = (proj?.linea || []).map(projAt);
  const last = ahead ? Math.min(90, Math.max(now + 12, ...projLine.map((p) => p.i), ...projEnds.map((p) => p.i))) : now;
  const projPts = projLine
    // la escala de horas cambia en el último precio: el tramo que lo cruza se parte ahí
    .flatMap((p, k, all) => {
      const from = all[k - 1];
      return from && from.i < now && p.i > now ? [{i: now, precio: from.precio + ((p.precio - from.precio) * (now - from.i)) / (p.i - from.i)}, p] : [p];
    })
    .filter((p) => p.i >= 0 && p.i <= last)
    // el corte puede caer fuera de la grilla (10:59 al iniciar): la línea arranca donde se dibuja el corte
    .map((p, k) => (k === 0 ? {...p, i: Math.min(p.i, now)} : p));
  // decisión 183: sin orden entre el mínimo y el máximo, sale una línea hacia cada uno
  const projPaths = proj?.rango ? (projPts.length ? projEnds.map((p) => [projPts[0], p]) : []) : projPts.length > 1 ? [projPts] : [];
  const targets: number[] = [...projPts, ...projEnds].map((p) => p.precio).concat(!wide ? graph?.overlays.filter(l=>techOn(l.id)).flatMap(l=>l.points.map(p=>p[1]))||[] : []).concat(waiting ? [v[0] * .99, v[0] * 1.01] : []);
  const showVolume = !wide && volume;
  // decisión 128: cada cosa en su franja, para que nada se tape: hora del corte, decisiones, precio, volumen y horas;
  // los nombres de las líneas van en una columna propia, entre el gráfico y la escala de precios
  // decisión 246: esa columna solo ocupa lugar si algo puede ir ahí: técnicas de este autor o compras de otro día. No depende de lo que
  // se apaga abajo ni de si hoy hay un nivel, para que el ancho no salte. Mientras cargan las técnicas vale lo último que se vio
  const technical = graph ? hasLevels || hasPattern || hasAverages : localStorage.getItem("broker.columnaNombres") !== "no";
  // decisión 250: desde dónde se gana con lo que hay en cartera. En Real, solo lo de IOL: lo que supone Broker no es plata del titular
  const gain: Gain = wide || isReal && owned?.state !== "OK" ? {} : isReal ? owned! : a, gainFrom = gain.gainFrom ?? null, targetFrom = gain.targetFrom ?? null;
  const named = technical || !wide && (gainFrom !== null || owned?.state === "OK" && owned.lots.length > 0 || a.lots.some((l) => l.price && l.day && day && l.day < day));
  useEffect(() => { if (graph && !wide) localStorage.setItem("broker.columnaNombres", technical ? "si" : "no"); }, [graph, wide, technical]);
  const floor = showVolume ? 312 : 372, top = wide ? 24 : 66, narrow = w < 560, tagWidth = periods || !named ? 0 : narrow ? 46 : 142;
  // decisión 142: un tramo sin precios queda en blanco; ni la curva ni las líneas lo unen o lo inventan
  const barOf = (i: number) => Math.max(0, Math.ceil(i - 0.21)), real = !wide && !!a.curve?.length;
  const blank = new Set(wide ? [] : a.missing || []);
  if (real && !a.curve!.some(([i]) => barOf(i) === 0)) blank.add(0);
  const known = v.map((_, i) => i).filter((i) => !blank.has(i));
  if (!known.length) known.push(v.length - 1);
  const curve = (real ? a.curve! : v.map((p, i) => [i, p] as [number, number])).filter(([i]) => !blank.has(barOf(i)));
  // decisión 237: lo recuperado de Yahoo se dibuja, pero no entra en patrones, niveles ni volumen: Broker no lo conocía al decidir
  const filled = wide ? undefined : a.filled, gaps = new Set([...blank].filter((i) => !filled?.bars.includes(i)));
  const drawn = filled ? [...curve, ...filled.curve].sort(([p], [q]) => p - q) : curve;
  const pieces: [number, number][][] = [];
  drawn.forEach((p, k) => {
    const from = k ? barOf(drawn[k - 1][0]) : 0, cut = !k || [...gaps].some((b) => b > from && b < barOf(p[0]));
    if (cut) pieces.push([p]); else pieces[pieces.length - 1].push(p);
  });
  const vals = known.map((i) => v[i]), seen = drawn.map(([, p]) => p);
  const lo = Math.min(...vals, ...seen, ...targets),
    hi = Math.max(...vals, ...seen, ...targets);
  const plot = w - 126 - tagWidth, x = (i: number) => 22 + plot * (i > now && last > now ? 1 - share + (share * (i - now)) / (last - now) : (i * (1 - share)) / (waiting ? 90 : Math.max(1, now))),
    // decisión 174: el día ocupa la mayor parte del alto y lo previsto, si queda lejos, se acomoda en lo que sobra arriba y abajo. Con
    // un día casi quieto se toma un 1 % alrededor del precio, para no agrandar un movimiento mínimo
    dayLo = Math.min(...vals, ...seen), dayHi = Math.max(...vals, ...seen), slack = Math.max(0, dayHi * 0.01 - (dayHi - dayLo)) / 2,
    midLo = Math.max(lo, dayLo - slack), midHi = Math.min(hi, dayHi + slack), split = !wide && midHi > midLo && midHi - midLo < DAY_SHARE * (hi - lo),
    spare = (floor - top) * (1 - DAY_SHARE), outside = midLo - lo + hi - midHi || 1, below = split ? (spare * (midLo - lo)) / outside : 0, above = split ? spare - below : 0,
    y = (n: number) => !split ? floor - ((floor - top) * (n - lo)) / Math.max(1, hi - lo)
      : n < midLo ? floor - (below * (n - lo)) / (midLo - lo)
      : n > midHi ? top + (above * (hi - n)) / (hi - midHi)
      : floor - below - ((floor - below - top - above) * (n - midLo)) / (midHi - midLo);
  // compra debajo y venta arriba del precio: en un mismo corte pueden enviarse las dos y no deben taparse
  // decisión 104: la marca va sobre la curva, en el corte en que se envió; solo se separa si en ese mismo corte
  // hay una compra y una venta (para que no se tapen)
  const lift = (o: Order) => orders.some((p) => p !== o && p.side !== o.side && at(p) === at(o)) ? (o.side === "Compra" ? 12 : -12) : 0;
  // barra de la orden: un corte fuera de la grilla (por ejemplo 10:58, la hora de inicio) cae en la barra en curso
  const at = (o: Order) =>
    byMinute ? minuteAt(o.at) : Math.max(0, Math.min(v.length - 1, Math.floor((Number(o.at.slice(0, 2)) * 60 + Number(o.at.slice(3)) - 630) / 5)));
  const minuteAt = (clock: string) => Math.max(0, Math.min(now, (Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3, 5)) - 630) / 5));
  const fillAt = (f: {bar: number; at: string}) => byMinute ? minuteAt(f.at) : f.bar;
  // el precio de la curva en ese lugar; entre dos barras, el último que se vio
  const priceOn = (i: number) => Number.isInteger(i) && i < v.length ? v[i] : [...drawn].reverse().find(([k]) => k <= i)?.[1] ?? v[Math.min(v.length - 1, Math.floor(i))];
  // decisión 274: el minuto de las 11:35 termina a las 11:36, y hasta ahí se busca dónde la línea llegó al precio en que se hizo
  const spotAt = (i: number, price?: number) => onLine(pieces, i, price, byMinute && price !== undefined ? 0.2 : 0) ?? [i, priceOn(i)];
  const fillSpot = (f: {bar: number; at: string; price: number}) => { const [i, p] = spotAt(fillAt(f), f.price); return {x: x(i), y: y(p)}; };
  const markSpot = (o: Order) => { const [i, p] = spotAt(at(o), (o.fills || []).find((f) => fillAt(f) === at(o))?.price); return {x: x(i), y: y(p) + lift(o)}; };
  const points = (p: (number | null)[]) =>
    p.map((n, i) => (n === null ? "" : x(i) + "," + y(n))).join(" ");
  const lines = pieces.map((s) => ({points: s.map(([i, p]) => x(i) + "," + y(p)).join(" "), from: x(s[0][0]), to: x(s[s.length - 1][0])}));
  const ticks = waiting ? [0, 30, 60, 90] : [...(now > 1 ? [0, Math.floor(now / 2)] : [0]), ...(now && (last === now || x(last) - x(now) > 40) ? [now] : []), ...(last > now ? [last] : [])];
  // Línea de tendencia (decisión 114): misma regla que la técnica «tendencia» del nivel 1 (Murphy), sobre los
  // precios que se ven. Alcista: une los últimos mínimos; bajista: los últimos máximos; lateral: los dos bordes.
  // Se calculan sobre los precios que hay y se ubican en su hora.
  const place = ([i, p]: [number, number]): [number, number] => [known[i], p];
  const rawFit = periods ? periodLines(periods) : trendLines(vals, trendP.ventana, trendP.cantidad);
  // decisión 164: en Anual el patrón se arma con días cerrados, como la técnica; el cuello llega hasta el precio de hoy
  const patVals = year ? vals.slice(0, -1) : vals, patVol = year ? a.annual_volume ?? [] : known.map((i) => a.volume[i]);
  const rawPat = pricePattern(patVals, patternP.ventana, patternP.tolerancia_pct, patternP.ruptura_pct, year ? patternP.cierres : null,
    patVol, year ? patternP.dias : patternP.barras);
  const fit = rawFit && {...rawFit, lines: rawFit.lines.map((l) => ({...l, from: place(l.from), points: l.points.map(place)}))};
  const sr = priceLevels(vals, levelP.ventana, levelP.tolerancia_pct, levelP.toques);
  const pat = rawPat && {...rawPat, idx: rawPat.idx.map((i) => known[i]), neck0: place(rawPat.neck0), neck1: place(neckNow(rawPat, vals.length - 1)), confirmado: rawPat.objetivo !== null};
  // Medias móviles del nivel 1: sobre cierres diarios, con los periodos de la estrategia vigente (Murphy 0.1.0: 20 y 50)
  const closes = a.annual.slice(0, -1);
  const movingAverages = effectiveMA.map((p) => ({
    p,
    now: closes.length >= p ? closes.slice(-p).reduce((t, c) => t + c, 0) / p : null,
    series: a.annual.map((_, i) => (i >= p ? a.annual.slice(i - p, i).reduce((t, c) => t + c, 0) / p : null)),
  }));
  // Fuera de la escala que se ve, el nombre queda en el borde con una flecha, sin estirar el gráfico.
  const inside = (n: number) => Math.min(hi, Math.max(lo, n));
  const arrow = (n: number) => (n > hi ? " ↑" : n < lo ? " ↓" : "");
  // en pantallas angostas los cortes quedan muy juntos: la decisión se ve como un punto de su color
  // si no entran en una fila, van en dos (decisión 154)
  const cutGap = (Math.min(1, now / 2) * (x(2) - x(0)) || 0) * 0.42, twoRows = cutGap < 6 && cutGap * 2 >= 6;
  const glyphR = Math.min(7.5, Math.max(2.5, twoRows ? cutGap * 2 : cutGap));
  const end = x(now), tagX = w - 84 - tagWidth;
  // decisión 245: la ganancia de cada venta va arriba de su marca, o del punto donde se ejecutó si está dibujado. Si no hay lugar, sube
  // otro renglón (o baja, si llegó arriba)
  const ownFills = (o: Order) => showFills && o.kind === "Programada" ? (o.fills || []).filter((f) => f.bar <= now && fillAt(f) !== at(o)) : [];
  const marks = wide || !showOrders ? [] : orders.map(markSpot);
  const sales: {o: Order; r: NonNullable<ReturnType<typeof saleResult>>; x: number; y: number; half: number; label: string}[] = [];
  if (!wide && showOrders && shown("ganancias")) orders.forEach((o) => {
    const r = saleResult(o);
    if (!r) return;
    const f = ownFills(o).at(-1), {x: px, y: py} = f ? fillSpot(f) : markSpot(o);
    const label = "V" + (o.pair ?? "") + " " + r.text, half = label.length * 3.3 + 3, cx = Math.min(Math.max(px, half + 2), tagX - 8 - half);
    const free = (ty: number) => ty > top + 4 && ty < floor - 4
      && !sales.some((s) => Math.abs(s.x - cx) < s.half + half && Math.abs(s.y - ty) < 14)
      && !marks.some((m) => Math.abs(m.x - cx) < half + 11 && Math.abs(m.y - ty + 4) < 16);
    const rows = [0, 1, 2, 3, 4, 5, 6, 7, 8];
    const ty = [...rows.map((k) => py - 17 - 14 * k), ...rows.map((k) => py + 25 + 14 * k)].find(free) ?? py - 17;
    sales.push({o, r, x: cx, y: ty, half, label});
  });
  const tags: Tag[] = [];
  if (levelsOn && sr.resistance) tags.push({key: "resistencia", text: "Resistencia", short: "Resist.", price: sr.resistance.value, from: end});
  if (levelsOn && sr.support) tags.push({key: "soporte", text: "Soporte", short: "Soporte", price: sr.support.value, from: end});
  if (patternOn && pat) {
    tags.push({key: "patron", text: pat.tipo.replace("Hombro-cabeza-hombro", "HCH") + (pat.confirmado ? "" : pat.estado === "FORMANDO" ? " (en curso)" : pat.estado === "RUPTURA" ? " (sin confirmar)" : " (en duda)"), short: "Patrón", price: pat.neck1[1], from: x(pat.neck1[0]), plain: true,
      title: pat.tipo + " " + patternState(pat)});
    if (pat.objetivo !== null) tags.push({key: "patron", text: pat.alcanzado ? "Obj. alcanzado" : "Objetivo", short: "Objet.", price: pat.objetivo, from: end,
      title: "Objetivo de " + pat.tipo.toLowerCase() + (pat.alcanzado ? " (ya alcanzado)" : "")});
  }
  if (averages) movingAverages.forEach((m, k) => m.now !== null && tags.push({key: "ma" + k, text: "MM" + m.p, short: "MM" + m.p, price: m.now, from: end,
    title: "Media móvil de " + m.p + " días"}));
  // decisión 131: a cuánto se compró lo que viene de otro día y sigue sin vender
  // decisión 244: en Real, a cuánto compraste lo que tenés en IOL. No depende de la estrategia ni de lo que propuso Broker
  const bought = !wide && owned?.state === "OK" ? owned.lots : [];
  // decisión 250: la franja dice desde qué precio se gana; con varias compras, el detalle lo da por cada una
  const gainLots = isReal ? bought.map((l) => ({name: l.abierto ? "la del " + shortDay(l.abierto.slice(0, 10)) + " a " + money(l.precio ?? l.costo / l.cantidad) : "lo de antes", ...l}))
    : a.lots.map((l) => ({name: "C" + (l.pair ?? ""), ...l}));
  const each = (k: "gainFrom" | "targetFrom") => gainLots.length > 1 ? ". Cada compra por separado: " + gainLots.map((l) => l.name + ", desde " + money(l[k] ?? 0)).join("; ") : "";
  const gainTitle = gainFrom === null ? "" : "Si vendés todo lo que tenés a " + money(gainFrom) + " o más, ganás plata, ya descontadas las comisiones de comprar y de vender" + each("gainFrom");
  const least = money(gain.minGain ?? 0), targetTitle = targetFrom === null ? "" : "Si vendés todo lo que tenés a " + money(targetFrom) + " o más, te quedan " + least
    + " o más en total, ya descontadas las comisiones. Es la ganancia mínima que pusiste en Parámetros: Broker la espera en cada venta, sea de una acción o de varias" + each("targetFrom");
  const gainOn = gainFrom !== null && shown("franja"), targetOn = targetFrom !== null && shown("franja_minima");
  // decisión 252: la clara va desde donde se gana hasta donde empieza la otra; la más intensa, desde la ganancia mínima hacia arriba
  const bandY = (n: number) => n > hi ? top - 2 : n < lo ? floor : y(n), targetY = targetOn ? bandY(targetFrom) : top - 2;
  if (targetOn) tags.push({key: "franja", text: "+" + least + " desde", short: "+" + least, price: targetFrom, from: tagX - 16, title: targetTitle});
  if (gainOn) tags.push({key: "franja", text: "Ganás desde", short: "Ganás", price: gainFrom, from: tagX - 16, title: gainTitle});
  if (shown("compras")) [...bought.reduce((all, l) => {
    const price = l.precio ?? Math.round(l.costo / l.cantidad), on = l.abierto.slice(0, 10), k = on + price, old = all.get(k);
    return all.set(k, {on, price, qty: (old?.qty || 0) + l.cantidad});
  }, new Map<string, {on: string; price: number; qty: number}>()).values()].forEach((b) => tags.push({key: "compra", text: "Compra" + (b.on ? " " + shortDay(b.on) : ""), short: "Compra", price: b.price, from: end,
    title: b.on ? "Compraste " + b.qty + " en IOL el " + shortDay(b.on) + " y todavía no vendiste" : "Tenés " + b.qty + " de antes, al precio promedio que informa IOL"}));
  // lo que cumplió una propuesta ya figura arriba con el precio de IOL
  if (!wide && showOrders) a.lots.filter((l) => l.price && l.day && day && l.day < day && !(bought.length && l.iol)).forEach((l) => tags.push({key: "compra", text: "C" + (l.pair ?? "") + " del " + shortDay(l.day!), short: "C" + (l.pair ?? ""), price: l.price!, from: end,
    title: (proposal ? "Propuesta de Broker, no es de tu cuenta: la habría comprado el " : "Comprada el ") + shortDay(l.day!) + " y todavía sin vender"}));
  const tagYs = spread(tags.map((t) => y(inside(t.price))), 15, top - 4, floor);
  // el precio de hoy, también con el gráfico anual a la vista
  const price = a.last ?? a.prices.at(-1) ?? v[v.length - 1], unit = (a.kind === "CEDEAR" ? "un CEDEAR de " : "una acción de ") + a.name;
  const reference = cutStamp ? projections.find((p) => p.stamp === cutStamp.slice(11)) : projections.at(-1), silent = !!reference && !reference.minimo && !reference.maximo;
  const scale = <div className="tabs end">
    <button className={!wide ? "on" : ""} onClick={() => setSpan("dia")}>Intradiaria</button>
    <button className={periods && !month ? "on" : ""} disabled={!a.weekly?.closes.length} title="Un punto por semana: el último cierre" onClick={() => setSpan("semanas")}>Semanal</button>
    <button className={periods && month ? "on" : ""} disabled={!a.monthly?.closes.length} title="Un punto por mes: el último cierre" onClick={() => setSpan("meses")}>Mensual</button>
    <button className={year ? "on" : ""} onClick={() => setSpan("anio")}>Anual</button>
  </div>;
  return (
    <>
      <div className="asset-head">
        <div className="asset-title">
          <h2 title={a.kind}>{a.name} ({a.symbol})</h2>
          <div className="asset-price"><b>{money(price)}</b>
            <Help about="este precio">{a.waiting ? <>Último precio conocido de {unit}, del <b>{weekDay(a.waiting)}</b>. Hoy todavía no hay precios.</> : a.preopen ? <>Precio de referencia de {unit}, antes de que abra la rueda.</> : fresh ? <>Es el último precio de {unit} en IOL, sin comisiones. Se actualiza solo, sin esperar al próximo corte.</> : <>Es lo que vale {unit} según el último corte de Broker{priceAt && <>, el de las <b>{priceAt}</b></>}. {isReal ? "Es el precio de IOL" : "Es un precio simulado"}, sin comisiones, y cambia en cada corte.</>}</Help>
          </div>
        </div>
        <div className="asset-tools">{priceAt && <span className="sub" title="Hora del último corte que analizó Broker">Corte de las {priceAt}</span>}<IconLegend proposals={isReal}/>{scale}</div>
      </div>
      {/* Siempre presente, con su lugar reservado, para que cambiar de empresa o de autor no mueva la pantalla */}
      <div className="asset-card">
        {experts && <div className="asset-line">
          <span className="asset-label">Resultado estimado por estrategia <Help about="el resultado estimado por estrategia">
            Lo que cada estrategia habría ganado o perdido <b>en {a.name} durante la jornada seleccionada</b>, solo en esta empresa. Suma lo vendido, ya con comisiones, y lo que quedaría sin vender, al último precio.
            <span>El punto verde marca la estrategia que usa Broker. Tocá otra para ver qué habría hecho.</span></Help></span>
          <div className="tabs" role="group" aria-label="Ver la jornada según cada estrategia">{experts}</div>
        </div>}
        <div className="asset-line facts">
          {range ? <span className="fact">Proyecciones de {author} <b>{range.evaluadas}</b> <i/> Error del mínimo <b>{range.ahora.minimo_pct == null ? "—" : pct(range.ahora.minimo_pct)}</b> <i/> Error del máximo <b>{range.ahora.maximo_pct == null ? "—" : pct(range.ahora.maximo_pct)}</b>
            <Help about="las proyecciones y el error del mínimo y del máximo">
              En cada corte, {author} estima el precio más bajo y el más alto de {a.name} desde ahí hasta el cierre. No dice cuál llega primero.
              <span><b>Proyecciones {range.evaluadas}:</b> las que ya se pudieron comparar hoy.</span>
              <span><b>Error:</b> en promedio, lo que se alejó del mínimo y del máximo reales. Cuanto más bajo, mejor.{range.cerrada ? "" : " Cambia hasta que cierre la rueda."}</span>
              {(range.antes.minimo_pct != null || range.antes.maximo_pct != null) && <span><b>Con el cálculo anterior:</b> {bothErrors(range.antes)}.</span>}</Help></span>
          : summary ? <span className="fact">Proyecciones de {author} <b>{summary.evaluadas}</b> <i/> Error medio <b>{pct(summary.error_medio_pct)}</b> <i/> Dirección <b>{summary.direccion_pct} %</b>
            <Help about="las proyecciones, el error medio y la dirección">
              En cada corte, {author} estima a qué precio va a estar {a.name} durante la hora siguiente. Cuando pasa esa hora, Broker lo compara con lo que ocurrió.
              <span><b>Proyecciones {summary.evaluadas}:</b> las que ya se pudieron comparar hoy.</span>
              <span><b>Error medio {pct(summary.error_medio_pct)}:</b> en promedio, lo que se alejó del precio real. Cuanto más bajo, mejor.</span>
              <span><b>Dirección {summary.direccion_pct} %:</b> de cada 100 veces, las que acertó si el precio subía o bajaba. Cerca de 50 es como adivinar.</span></Help></span>
            : <span className="fact">{silent ? author + " no proyecta precios" : "Todavía no hay proyecciones de " + author + " para comparar"}</span>}
          {proj && projEnds.length === 1 && <span className="fact" title={proj.falta || undefined}>{proj.minimo ? "Sin máximo previsto" : "Sin mínimo previsto"}</span>}
          {supposed.length > 0 && <span className="fact" title={proposal ? "Lo que darían las compras propuestas si se hubieran hecho. No es de tu cuenta" : "Lo que ganarías o perderías si vendieras ahora lo que tenés, antes de los gastos de la venta"}>
            {proposal ? "Habría comprado" : "Tenés"} {supposed.length} {supposed.length === 1 ? "lote" : "lotes"} <b className={supposedResult < 0 ? "neg" : "pos"}>{money(supposedResult)}</b></span>}
          {(a.realized ?? 0) !== 0 && <span className="fact" title={proposal ? "Lo que habrían dejado las ventas propuestas, con todos los gastos descontados. No es de tu cuenta" : "Ganancia o pérdida de las ventas ya hechas en esta simulación, con todos los gastos descontados"}>
            {proposal ? "Sus ventas habrían dejado" : "Ventas"} <b className={(a.realized ?? 0) < 0 ? "neg" : "pos"}>{money(a.realized ?? 0)}</b></span>}
        </div>
      </div>
      <div className="chart-zoom-tools" role="group" aria-label="Zoom del gráfico">
        <small>Ctrl + rueda para ampliar</small>
        <div className="chart-zoom-buttons">
          <button type="button" aria-label="Reducir gráfico" disabled={zoom.scale === 1} onClick={() => setZoom(z => zoomAt(z, .5, .5, 1 / 1.25))}>−</button>
          <button type="button" aria-label="Restablecer zoom del gráfico" title="Volver al 100 %" onClick={() => setZoom(INITIAL_CHART_ZOOM)} disabled={zoom.scale === 1}>{Math.round(zoom.scale * 100)} %</button>
          <button type="button" aria-label="Ampliar gráfico" disabled={zoom.scale === MAX_CHART_ZOOM} onClick={() => setZoom(z => zoomAt(z, .5, .5, 1.25))}>+</button>
        </div>
      </div>
      <div className={"chart" + (zoom.scale > 1 ? " zoomed" : "")} ref={ref}>
        <div className="chart-content" style={zoom.scale === 1 ? undefined : {transform: `translate(${zoom.x * 100}%, ${zoom.y * 100}%) scale(${zoom.scale})`}}>
        <svg
          className="plot"
          viewBox={"0 0 " + w + " 404"}
          role="img"
          aria-label={"Precios en pesos de " + a.name}
        >
          <defs>
            <linearGradient id="area" x2="0" y2="1">
              <stop stopColor="var(--teal)" stopOpacity=".21" />
              <stop offset="1" stopColor="var(--teal)" stopOpacity="0" />
            </linearGradient>
            {/* decisión 160: las líneas que se prolongan se cortan en los bordes del área de precios (2 px de aire para el trazo) */}
            <clipPath id="price-area"><rect x={10} y={top - 2} width={Math.max(0, tagX - 16)} height={floor - top + 4} /></clipPath>
          </defs>
          {/* decisión 250: va detrás de todo. Si ese precio queda por encima de lo que se ve, no hay franja; si queda por debajo, es todo */}
          {gainOn && <rect className="gain-band" x={10} width={Math.max(0, tagX - 16)} y={targetY} height={Math.max(0, bandY(gainFrom) - targetY)}><title>{gainTitle}</title></rect>}
          {targetOn && <rect className="gain-band target" x={10} width={Math.max(0, tagX - 16)} y={top - 2} height={targetY - top + 2}><title>{targetTitle}</title></rect>}
          {(hi === lo
            ? [lo]
            : split ? [...(below > 14 ? [lo] : []), ...[0, 1, 2, 3].map((i) => midLo + ((midHi - midLo) * i) / 3), ...(above > 14 ? [hi] : [])]
            : [0, 1, 2, 3, 4].map((i) => lo + ((hi - lo) * i) / 4)
          ).map((n) => (
            <g key={n}>
              <path stroke="var(--edge)" d={"M10 " + y(n) + " H" + (w - 80)} />
              <text textAnchor="end" x={w - 2} y={y(n) + 4}>
                {money(n)}
              </text>
            </g>
          ))}
          {lines.map((l, k) => <polygon key={"area" + k} fill="url(#area)" points={l.from + "," + floor + " " + l.points + " " + l.to + "," + floor} />)}
          {lines.map((l, k) => <polyline key={"line" + k}
            points={l.points}
            fill="none"
            stroke="var(--teal)"
            strokeWidth={drawn.length > v.length ? 1.6 : 2.3}
            strokeLinejoin="round"
          />)}
          {waiting ? <g className="chart-waiting">
            <line x1={10} x2={tagX - 6} y1={y(v[0])} y2={y(v[0])}/>
            <text x={(10 + tagX) / 2} y={y(v[0]) - 12} textAnchor="middle">{narrow ? "Todavía sin precios de hoy" : "Todavía no hay precios de hoy. La rueda empieza a las 10:30."}</text>
          </g> : <circle
            cx={x(byMinute ? drawn[drawn.length - 1][0] : known[known.length - 1])}
            cy={y(byMinute ? drawn[drawn.length - 1][1] : vals[vals.length - 1])}
            r="3"
            fill="var(--teal)"
          />}
          {!wide && cuts.filter((c) => c.i <= now).map((c) => {
            // una marca por tramo; tocar un ícono abre abajo esas operaciones
            const ds = decisions.filter((d) => c.members.some((t) => t.slice(11) === d.stamp)), ops = ds.filter(isOperation), first = ops.length ? sideOf(ops.find((d) => sideOf(d) === "Compra") || ops[0]) : undefined;
            const from = c.members[0].slice(11), to = c.stamp.slice(11), span = from === to ? "a las " + to : "de " + from + " a " + to;
            const press = (side?: Side) => ({onClick: (e: React.MouseEvent) => { e.stopPropagation(); onCut?.(c.stamp, side); },
              onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); onCut?.(c.stamp, side); } }});
            const count = (side: Side) => { const n = ops.filter((d) => sideOf(d) === side).length; return n + (side === "Compra" ? (n === 1 ? " compra" : " compras") : n === 1 ? " venta" : " ventas"); };
            return <g key={c.stamp} className={"cut-line " + (cutStamp && c.members.includes(cutStamp) ? "chosen" : "")}
              role="button" tabIndex={0} aria-label={"Corte de las " + to} {...press(first)}>
              <rect x={x(c.i) - 6} y={18} width={12} height={floor - 18} fill="transparent" />
              <line x1={x(c.i)} x2={x(c.i)} y1={18} y2={floor} />
              {cutStamp && c.members.includes(cutStamp) && <text x={x(c.i)} y={12} textAnchor="middle">{to}</text>}
              {cutGlyphs(ds).map((g, k) => {
                const side: Side | undefined = g.glyph === "C" ? "Compra" : g.glyph === "V" ? "Venta" : undefined;
                const cy = 30 + (twoRows ? (Math.round(c.i / 2) % 2 ? 16 : 0) + 32 * k : 17 * k);
                return <g key={g.glyph} className={"decision-glyph " + g.tone + (side && side === cutSide && cutStamp && c.members.includes(cutStamp) ? " on" : "")}
                  {...(side ? {role: "button", tabIndex: 0, "aria-label": count(side) + " " + span, ...press(side)} : {})}>
                  <circle cx={x(c.i)} cy={cy} r={glyphR} />
                  {glyphR >= 6 && <text x={x(c.i)} y={cy + 3.2} textAnchor="middle">{g.glyph}</text>}
                  {side && <title>{count(side) + " " + span + ops.filter((d) => sideOf(d) === side).map((d) => "\n" + d.stamp + " · " + decisionLabel(d).text).join("")}</title>}
                </g>;
              })}
              <title>{ops.length ? "Operaciones " + span : (ds.length ? cutGlyphs(ds)[0].text + " " : "Corte ") + span}</title>
            </g>;
          })}
          {projPaths.length > 0 && (
            <g className="projection">
              {projPaths.map((path, k) => <polyline key={k} points={path.map((p) => x(p.i) + "," + y(p.precio)).join(" ")} />)}
              <circle cx={x(projPts[0].i)} cy={y(projPts[0].precio)} r={2.5} />
              <title>{"Nivel 2 (" + (ETIQUETA_OPCION[proj!.interprete || ""] ?? (proj!.interprete || "s/d")) + ")" + (proj!.autor ? " según " + quien(proj!.autor) : "") + ", corte " + proj!.stamp + (proj!.rango ? ": mínimo y máximo previstos hasta el cierre, sin decir cuál llega primero.\n" : ": recorrido previsto.\n") + projectionText(proj) + (proj!.motivos.length ? "\n· " + proj!.motivos.join("\n· ") : "")}</title>
            </g>
          )}
          {levelsOn && ([["soporte", sr.support], ["resistencia", sr.resistance]] as const).map(([name, l]) => l && (
            <g key={name} className={"sr-level " + name}>
              <line x1={x(known[0])} x2={x(v.length - 1)} y1={y(l.value)} y2={y(l.value)} />
              <title>{(name === "soporte" ? "Soporte" : "Resistencia") + " $ " + Math.round(l.value).toLocaleString("es-AR") + " · " + l.touches + " toques"}</title>
            </g>
          ))}
          {patternOn && pat && (
            <g className="pattern">
              <polyline points={pat.idx.map((i) => x(i) + "," + y(v[i])).join(" ")} />
              <line className="neck" clipPath="url(#price-area)" x1={x(pat.neck0[0])} y1={y(pat.neck0[1])} x2={x(pat.neck1[0])} y2={y(pat.neck1[1])} />
              {pat.objetivo !== null && !arrow(pat.objetivo) &&
                <line className="goal" x1={x(Math.max(0, v.length - 1 - Math.round(v.length / 8)))} x2={end} y1={y(pat.objetivo)} y2={y(pat.objetivo)} />}
              <title>{pat.tipo + " " + patternState(pat) + (pat.objetivo !== null ? " · objetivo $ " + Math.round(pat.objetivo).toLocaleString("es-AR") + (pat.alcanzado ? " (ya alcanzado)" : "") : "")}</title>
            </g>
          )}
          {trend && fit && fit.lines.map((l, k) => (
            <g key={k} className={"trend " + fit.kind}>
              <line className="trend-line" clipPath="url(#price-area)" x1={x(l.from[0])} y1={y(l.from[1])} x2={x(v.length - 1)} y2={y(l.end)}>
                <title>{"Tendencia " + fit.kind + (fit.kind === "lateral" ? " (" + l.edge + ")" : "")}</title>
              </line>
              {l.points.map(([i, p]) => <circle key={i} className="trend-pivot" cx={x(i)} cy={y(p)} r={2.5} />)}
            </g>
          ))}
          {/* los máximos y mínimos que se comparan, también los que no están sobre la línea */}
          {trend && periods?.trend && ([["Máximo", periods.trend.highs], ["Mínimo", periods.trend.lows]] as const).flatMap(([name, idx]) => idx.map((i) => (
            <circle key={name + i} className="trend-pivot" cx={x(i)} cy={y(v[i])} r={4}><title>{name + (month ? " de " + monthYear(periods.days[i]) : " de la semana del " + longDay(periods.days[i])) + ": " + money(v[i])}</title></circle>
          )))}
          {/* el último valor de cada técnica, llevado con puntos hasta la columna de precios: no es un pronóstico */}
          {!wide && graph?.overlays.map((line,k)=>{ const p=line.points.at(-1); return techOn(line.id)&&p&&p[1]>=lo&&p[1]<=hi&&<line key={"ext"+line.id} className="tech-ext" x1={x(p[0])} x2={w-80} y1={y(p[1])} y2={y(p[1])} stroke={TECH_COLORS[k%TECH_COLORS.length]}/>; })}
          {!wide && graph?.overlays.map((line,k)=>techOn(line.id)&&<g key={line.id} clipPath="url(#price-area)">
            <polyline points={line.points.map(([i,p])=>x(i)+","+y(p)).join(" ")} fill="none" stroke={TECH_COLORS[k%TECH_COLORS.length]} strokeWidth="1.5" strokeDasharray={k%2?"5 3":k===2?"2 3":undefined}><title>{line.label}</title></polyline>
            {line.points.length===1&&<circle cx={x(line.points[0][0])} cy={y(line.points[0][1])} r="3" fill={TECH_COLORS[k%TECH_COLORS.length]}><title>{line.label}</title></circle>}
          </g>)}
          {averages && movingAverages.map((m, k) => year
            ? <polyline key={m.p} className={"ma-line ma" + k} clipPath="url(#price-area)" points={points(m.series)} fill="none"><title>{"Media móvil de " + m.p + " días"}</title></polyline>
            : m.now !== null && (() => {
                if (arrow(m.now)) return null;
                return <g key={m.p} className={"ma-line ma" + k}>
                  <line x1={x(0)} x2={end} y1={y(m.now)} y2={y(m.now)} />
                  <title>{"Media móvil de " + m.p + " días: " + money(m.now)}</title>
                </g>;
              })())}
          {showVolume &&
            a.volume.map((qty, i) => {
              // el volumen de la primera barra después de un hueco es el de todo el hueco: no se dibuja
              const own = (k: number) => !blank.has(k) && (k === 0 || !blank.has(k - 1));
              if (!own(i)) return null;
              const height = (38 * qty) / Math.max(1, ...a.volume.filter((_, k) => own(k)));
              return (
                <rect
                  key={i}
                  x={x(i) - 1}
                  width={Math.max(1, Math.min(7, (x(1) - x(0)) * 0.7))}
                  y={372 - height}
                  height={height}
                  fill={
                    a.prices[i] < a.prices[i - 1] ? "var(--red)" : "var(--teal)"
                  }
                  opacity=".5"
                >
                  <title>{qty} unidades</title>
                </rect>
              );
            })}
          {!wide && showOrders && showFills && orders.filter((o) => o.kind === "Programada").flatMap((o) => (o.fills || []).filter((f) => f.bar <= now && fillAt(f) !== at(o)).map((f, k) => {
            // decisión 104: solo las programadas: de la marca (corte en que se envió, sobre la curva) al punto de la
            // curva donde se ejecutó; una inmediata se ejecuta en su corte y no lleva línea. Parciales: un punto cada una
            const {x: x1, y: y1} = markSpot(o), {x: x2, y: y2} = fillSpot(f);
            const partes = (o.fills || []).length;
            return <g key={"fill-" + orderKey(o) + "-" + k} className={"fill-link " + (o.side === "Compra" ? "buy" : "sell")}>
              {/* codo: baja (o sube) desde la marca hasta el precio de ejecución y sigue en horizontal hasta su hora */}
              {(x2 !== x1 || Math.abs(y2 - y1) > 12) && <polyline fill="none" points={x1 + "," + (y1 + (y2 > y1 ? 11 : -11)) + " " + x1 + "," + y2 + " " + x2 + "," + y2} />}
              <circle cx={x2} cy={y2} r={4} />
              <title>{o.side + (o.pair ? " " + o.pair : "") + " ejecutada " + f.at + " a " + money(f.price) + " · " + f.qty + (f.qty === 1 ? " acción" : " acciones") + (partes > 1 ? " (parte " + (k + 1) + " de " + partes + ")" : "")}</title>
            </g>;
          }))}
          {tags.map((t, k) => (
            <g key={t.key + t.text} className={"line-tag " + t.key}>
              {!narrow && <polyline points={[Math.max(t.from, end) + 4, tagX - 12].map((px) => px + "," + y(inside(t.price))).join(" ") + " " + (tagX - 3) + "," + tagYs[k]} />}
              <text x={tagX} y={tagYs[k] + 3.5}>{narrow ? t.short : t.text + (t.plain ? "" : " " + money(t.price)) + arrow(t.price)}</text>
              <title>{(t.title || t.text) + ": " + money(t.price) + (arrow(t.price) ? " (fuera de la escala que se ve)" : "")}</title>
            </g>
          ))}
          {/* decisión 153: los dos precios previstos, escritos en la línea */}
          {projEnds.map((p) => {
            const half = 44, up = p.name === "Máx.", py = y(p.precio);
            return <g key={p.name} className="projection">
              <circle cx={x(p.i)} cy={py} r={3.5} />
              <text x={Math.min(Math.max(x(p.i), half), tagX - 12 - half)} y={up ? (py - 9 < 48 && !wide ? py + 17 : py - 9) : (py + 17 > floor - 2 ? py - 9 : py + 17)} textAnchor="middle">{p.name + " " + money(p.precio)}</text>
              <title>{(up ? "Máximo" : "Mínimo") + " previsto: " + money(p.precio) + (proj?.rango ? " hasta el cierre. No se sabe a qué hora ni cuál llega primero" : ". La hora (" + p.hora + ") es estimada, solo para dibujar")}</title>
            </g>;
          })}
          {sales.map(({o, r, label, ...p}) => (
            <text key={"sale-" + orderKey(o)} className={"sale-net " + (r.net < 0 ? "loss" : "gain") + (r.sure ? "" : " waiting")} x={p.x} y={p.y} textAnchor="middle">{label}
              <title>{"Venta" + (o.pair ? " del lote " + o.pair : "") + ": " + (r.sure && !proposal ? (r.net < 0 ? "perdió " : "ganó ") : r.sure ? (r.net < 0 ? "habría perdido " : "habría ganado ") : r.net < 0 ? "perdería " : "ganaría ")
                + money(Math.abs(r.net)) + (r.sure ? "" : o.kind === "Programada" && o.target ? " si se vende a " + money(o.target) : " al último precio") + ", ya descontadas las comisiones de comprar y de vender"}</title>
            </text>
          ))}
          {ticks.map((i, j) => (
            <text key={i} x={x(i)} y={394} textAnchor="middle">
              {periods ? (i === now ? shortDay(periods.days[i]) : monthYear(periods.days[i])) : year
                ? ["−1 año", "−6 m", "Corte"][j]
                : a.preopen && !waiting ? "Referencia" : new Date((630 + i * 5) * 60000).toISOString().slice(11, 16)}
            </text>
          ))}
        </svg>
        {!wide && showOrders &&
          orders.map((o) => (
            <button
              key={orderKey(o)}
              className={"marker " + (o === picked || highlight?.(o) ? "chosen" : "")}
              style={{ left: markSpot(o).x, top: markSpot(o).y }}
              aria-label={o.side + (o.pair ? " lote " + o.pair : "") + " " + o.at}
              onClick={() => pick(o)}
            >
              <Marker o={o} />
            </button>
          ))}
        </div>
      </div>
      <div className="labels">
        <span className="pos">━ {periods ? month ? "Cierre de cada mes" : "Cierre de cada semana" : "Precio"}</span>
        {hasTrend && <button className={trend ? "" : "off"} aria-pressed={trend} onClick={() => toggle("tendencia")}
          title={fit ? "Técnica del nivel 1: tendencia " + fit.kind + " por máximos y mínimos" : periods?.reason || "Todavía no hay máximos y mínimos suficientes"}>
          ╱ Tendencia{periods && (periods.trend ? (month ? " mensual: " : " semanal: ") + periods.trend.kind + (periods.trend.broken ? ", pero está rota" : "") : (month ? " mensual" : " semanal") + ": falta historia")}</button>}
        {periods && hasTrend && <Help about={month ? "el gráfico mensual" : "el gráfico semanal"}>Cada punto es el último cierre de {month ? "un mes" : "una semana"}, hasta el {longDay(periods.days[now])}. El precio de hoy todavía no cuenta.
          <span>Los círculos son los últimos máximos y mínimos confirmados: se confirman recién {trendP.ventana} {month ? "meses" : "semanas"} después. Si los dos suben, la tendencia es alcista; si los dos bajan, bajista; si no, lateral.</span>
          <span>Esta técnica está declarada para el marco seleccionado por el autor que estás mirando.</span></Help>}
        {!periods && <>
        {hasLevels && <button className={levelsOn ? "" : "off"} aria-pressed={levelsOn} onClick={() => toggle("niveles")}
          title={sr.support || sr.resistance ? "Técnica del nivel 1: soporte y resistencia más cercanos al último precio" : "Todavía no hay niveles con toques suficientes"}>═ Soporte y resistencia</button>}
        {hasPattern && <button className={patternOn ? "" : "off"} aria-pressed={patternOn} onClick={() => toggle("patrones")}
          title={pat ? "Técnica del nivel 1: " + pat.tipo.toLowerCase() : "Sin patrón de precio vigente"}>◇ Patrón</button>}
        {hasAverages && <button className={averages ? "" : "off"} aria-pressed={averages} onClick={() => toggle("medias")}
          title={movingAverages.some((m) => m.now === null) ? "Faltan cierres diarios para alguna media" : "Técnica del nivel 1: medias móviles sobre cierres diarios"}>
          ┄ Medias móviles {effectiveMA.join(" y ")} días
        </button>}
        </>}
        {gainFrom !== null && <button className={gainOn ? "" : "off"} aria-pressed={gainOn} onClick={() => toggle("franja")} title={gainTitle}><i className="gain-swatch"/> Ganás desde {money(gainFrom)}</button>}
        {targetFrom !== null && <button className={targetOn ? "" : "off"} aria-pressed={targetOn} onClick={() => toggle("franja_minima")} title={targetTitle}><i className="gain-swatch target"/> Ganás {least} en total desde {money(targetFrom)}</button>}
        {bought.length > 0 && <button className={shown("compras") ? "" : "off"} aria-pressed={shown("compras")} onClick={() => toggle("compras")} title="A cuánto compraste lo que tenés en IOL">◂ Mis compras</button>}
        {!wide && (
          <>
            <button className={showOrders ? "" : "off"} aria-pressed={showOrders} onClick={() => toggle("operaciones")}>● {proposal ? "Propuestas" : "Operaciones"}</button>
            <button className={showFills && showOrders ? "" : "off"} aria-pressed={showFills} disabled={!showOrders} onClick={() => toggle("ejecuciones")} title={proposal ? "Línea de cada propuesta hasta el precio y la hora en que se habría hecho" : "Línea de cada orden programada hasta donde se ejecutó"}>└ {proposal ? "Precio alcanzado" : "Ejecuciones"}</button>
            <button className={shown("ganancias") && showOrders ? "" : "off"} aria-pressed={shown("ganancias")} disabled={!showOrders} onClick={() => toggle("ganancias")} title="Lo que deja cada venta, con las comisiones de comprar y de vender ya descontadas">$ Ganancia de cada venta</button>
            {hasVolume && <button className={volume ? "" : "off"} aria-pressed={volume} onClick={() => toggle("volumen")}>▥ Volumen</button>}
            <button className={projOn ? "" : "off"} aria-pressed={projOn} onClick={() => toggle("proyeccion")}
              title="Recorrido que previó el nivel 2 en el corte elegido (o en el último), con el mínimo y el máximo según el autor que estás mirando">┈ Proyección</button>
          </>
        )}
        {!wide && graph?.overlays.map((line,k)=><button type="button" key={line.id} aria-pressed={techOn(line.id)} className={techOn(line.id)?"":"off"} onClick={()=>toggleTech(line.id)} style={{color:TECH_COLORS[k%TECH_COLORS.length]}}>━ {line.label} · {line.points.length?money(line.points.at(-1)![1]):<span aria-hidden="true" style={{visibility:"hidden"}}>{money(line.hold||0)}</span>}</button>)}
        {!wide && graph?.oscillators.map(item=><button type="button" key={item.id} className={techOn(item.id)?"":"off"} aria-pressed={techOn(item.id)} onClick={()=>toggleTech(item.id)}>{item.label}</button>)}
      </div>
      {filled && <small className="sub">Tramos sin precio de IOL completados con Yahoo, solo en el dibujo: {spans(filled.bars)}.</small>}
      {!wide && graph?.oscillators.map(item=>techOn(item.id)&&<OscillatorGraph key={item.id} item={item} x={i=>zoom.x*w+x(i)*zoom.scale} width={w}/>)}
      {graphError ? <small className="sub">{graph?"No se pudieron actualizar las técnicas del autor; se ven las del corte anterior.":"No se pudieron recuperar las técnicas del autor."}</small> : !graph ? <small className="sub">{graphEnabled?"Cargando técnicas del autor…":"Las técnicas se muestran cuando se inicia una jornada."}</small> : <>
        {!graph.savedConfig && <small className="sub">Técnicas reconstruidas con los parámetros actuales; los datos guardados no se modifican.</small>}
        {!!graph.missing.length && <details className="sub"><summary>Técnicas sin datos suficientes ({graph.missing.length})</summary>{graph.missing.map(m=><div key={m}>{m}</div>)}</details>}
      </>}
    </>
  );
}
// decisión 183: esos dos motivos hablan de dónde compraría y vendería, no de lo que se estima para el día
// decisión 187: lo que dice la última novedad de la empresa. Es de la empresa, no de la orden: por eso va una sola vez por corte
const NEWS_TREND: Record<string, string> = {FAVORABLE: "a favor de la empresa", DESFAVORABLE: "en contra de la empresa", CONTRADICTORIA: "contradictorias", INCIERTA: "sin un efecto claro",
  SIN_NOVEDADES: "sin novedades", SIN_INFORMACION: "Broker no tiene ninguna de esta empresa"};
function NewsTrend({trend}: {trend: NonNullable<Decision["tendencia"]>}) {
  return <div className="sub news-used" title="Según la última noticia que Broker conocía a esa hora. Solo la estrategia de Aziz la exige para comprar.">Noticias: <b>{NEWS_TREND[trend.estado] || trend.estado}</b>
    {trend.titulo && trend.fecha ? " · «" + trend.titulo + "» (" + trend.fecha.slice(8) + "/" + trend.fecha.slice(5, 7) + ")" : ""}{trend.sin_comprobar ? " · enlace sin comprobar" : ""}</div>;
}
const levelText = (f: string) => f.replace(/^Mínimo previsto/, "Soporte para comprar").replace(/^Máximo previsto/, "Resistencia para vender").replace(/^Después del mínimo, suba prevista hasta/, "Resistencia para vender");
function CutOperations({side, from, to, who, decisions, orders, close, exact}: {side: Side; from: string; to: string; who: string; decisions: Decision[]; orders: Order[]; close: () => void; exact: (hour: string) => void}) {
  const proposal = useContext(Proposals), title = (side === "Compra" ? "Compras" : "Ventas") + (from === to ? " de las " + to : " de " + from + " a " + to);
  return <section className="cut-note" aria-label={title}>
    <div className="cut-note-head"><b>{title} según {who}</b><button type="button" className="btn-ghost" onClick={close}>Cerrar</button></div>
    <ul>{decisions.map((d, i) => {
      // en un mismo corte puede salir más de una venta: van en el orden en que se enviaron
      const l = decisionLabel(d), o = orders.filter((x) => x.at === d.stamp).reverse()[decisions.slice(0, i).filter((x) => x.stamp === d.stamp).length];
      return <li key={d.stamp! + i}>
        <div className="cut-line-head"><b className={"decision-text " + l.tone}>{d.stamp} · {l.text}</b>
          {d.autor && quien(d.autor) !== who && <span className="chip" title="La compró ese autor y la sigue cuidando hasta venderla">{quien(d.autor)}</span>}
          {(o?.qty ?? d.cantidad) != null && <span className="chip">{o?.qty ?? d.cantidad} {(o?.qty ?? d.cantidad) === 1 ? "acción" : "acciones"}</span>}
          {o && <span className="chip">{orderState(o, proposal)}{o.fills?.length ? ": " + o.fills.map((f) => f.at + (o.fills!.length > 1 ? ", " + f.qty : "") + " a " + money(f.price)).join(" · ") : ""}</span>}
          {o && saleResult(o) && <span className="chip">{isPending(o) ? "Dejaría " : proposal ? "Habría dejado " : "Dejó "}{saleResult(o)!.text}</span>}</div>
        <div className="sub">{d.motivo || "Sin motivo registrado."}</div>
        {d.elder_comparacion && <div className="sub" title={d.elder_comparacion.motivo}>Elder · {d.elder_comparacion.seleccionada ? elderOscilador[d.elder_comparacion.seleccionada] : "Sin selección operativa"}</div>}
        <button type="button" className="btn-ghost" onClick={() => exact(d.stamp!)}>Ver el análisis de las {d.stamp}</button>
      </li>;
    })}</ul>
  </section>;
}
function CutEvidence({ stamp, symbol, cut, close, projection, who, audit }: { stamp: string; symbol: string; cut?: Cut; close: () => void; projection?: Projection; who: string; audit?: ReactNode }) {
  // Solo lo que decidió el nivel 3 en ese corte; las órdenes ya están en la lista de abajo.
  // Mientras carga otro corte se deja visible el anterior (atenuado) para que la caja no se achique y crezca.
  const last = useRef<Cut | undefined>(undefined);
  if (cut) last.current = cut;
  const shown = cut || last.current;
  const decisions = (shown?.decisions || []).filter((d) => d.symbol === symbol);
  return (
    <section className={"cut-note" + (cut ? "" : " loading")} aria-label={"Corte de las " + stamp.slice(11)} aria-busy={!cut}>
      <div className="cut-note-head"><span><b>Corte de las {stamp.slice(11)} según {who}</b> {!cut && <Spinner/>}</span><button type="button" className="btn-ghost" onClick={close}>Cerrar</button></div>
      {!shown ? <p className="sub">Todavía se está calculando. Aparece solo.</p> : decisions.length ? <ul>{decisions.map((d, i) => {
        const l = decisionLabel(d);
        // solo una hora real (el modelo a veces devuelve texto en lugar de hora)
        const when = d.momento && /T\d\d:\d\d/.test(d.momento) ? d.momento.slice(11, 16) : (d.momento && /^\d\d:\d\d/.test(d.momento) ? d.momento.slice(0, 5) : null);
        const k = d.calculos || {};
        const costos = (k.costo_compra ?? 0) + (k.costo_venta_previsto ?? k.costo_venta ?? 0);
        const frenada = d.veto && d.propuesta;
        return <li key={d.intencion + i}>
          <div className="cut-line-head"><b className={"decision-text " + l.tone}>{d.intencion === "VENTA" ? "Venta" : "Compra"} · {l.text}</b>
            {d.autor && quien(d.autor) !== who && <span className="chip" title="La compró ese autor y la sigue cuidando hasta venderla">Decide {quien(d.autor)}</span>}
            {d.estimado != null && projection?.rango ? <span className="chip" title={projection.autor === "elder" ? "El canal de Elder: abajo está barata y arriba, cara. No es lo que se estima para el día: eso está en «Proyección»" : "Con Murphy, Broker compra en el soporte y vende en la resistencia. No es lo que se estima para el día: eso está en «Proyección»"}>
              {projection.autor === "elder" ? (d.intencion === "VENTA" ? "Arriba del canal " : "Abajo del canal ") : d.intencion === "VENTA" ? "Vendería en la resistencia " : "Compraría en el soporte "}<b>{money(d.estimado)}</b>{d.direccion ? " · " + d.direccion.toLowerCase() : ""}</span>
              : d.estimado != null ? <span className="chip" title={d.intencion === "VENTA" ? "Máximo que el nivel 2 considera defendible para vender" : "Mínimo que el nivel 2 considera defendible para comprar"}>
              Nivel 2 estima <b>{money(d.estimado)}</b>{when ? " hacia las " + when : ""}{d.direccion ? " · " + d.direccion.toLowerCase() : ""}{d.incertidumbre ? " · incertidumbre " + d.incertidumbre.toLowerCase().split(/[,;(]/)[0].trim() : ""}</span>
              : <span className="chip">Nivel 2 sin valor estimado</span>}</div>
          {frenada && <div className="veto-box">
            <div>Propuesta del nivel 3: {d.propuesta!.accion === "MODIFICAR" ? "cambiar la orden a" : d.propuesta!.accion === "COMPRAR" ? "compra" : "venta"} {(d.propuesta!.modalidad || "").toLowerCase()}{d.propuesta!.precio != null ? " a " + money(d.propuesta!.precio) : ""}.</div>
            <div><b>Python la frenó:</b> {d.motivo}</div>
            {k.neto_esperado != null && <div className="sub">Ganancia neta esperada <b className={k.neto_esperado < 0 ? "neg" : ""}>{money(k.neto_esperado)}</b>
              {d.salida != null ? " · sube hasta " + money(d.salida) : ""}{costos ? " · costos " + money(costos) : ""}{k.delta_minimo != null ? " · mínimo exigido " + money(k.delta_minimo) : ""}</div>}
          </div>}
          {!frenada && <div className="sub">{d.motivo || "Sin motivo registrado."}</div>}
          {d.elder_comparacion && <div className="sub" title={d.elder_comparacion.motivo}>Elder · {d.elder_comparacion.seleccionada ? "Alternativa N3: "+elderOscilador[d.elder_comparacion.seleccionada] : "Sin selección operativa"} · Ver comparación en auditoría</div>}
          {d.tendencia && i === decisions.findIndex((x) => x.tendencia) && <NewsTrend trend={d.tendencia}/>}
          {d.noticias && <div className="sub news-used">{d.noticias.version == null ? "Sin grafo de noticias al corte" : d.noticias.hechos ? "Noticias consideradas: " + d.noticias.hechos + (d.noticias.hechos === 1 ? " hecho" : " hechos") + (d.noticias.cobertura === "parcial" ? " · cobertura parcial" : "") : "Sin noticias de la empresa en el grafo"}</div>}
          {d.fundamentos?.length ? <ul className="sub fundamentos">{d.fundamentos.map((f, i) => <li key={i}>{projection?.rango ? levelText(f) : f}</li>)}</ul> : null}
        </li>;
      })}</ul> : <p className="sub">En este corte no se evaluó esta empresa.</p>}
      {projection && (projection.minimo || projection.maximo ? <details className="sub projection-note">
        <summary>Proyección{projection.autor ? " de " + quien(projection.autor) : ""}: mínimo <b>{projection.minimo ? money(projection.minimo.precio) : "sin dato"}</b> · máximo <b>{projection.maximo ? money(projection.maximo.precio) : "sin dato"}</b>. {projectionText(projection)}</summary>
        {projection.falta && <div>{projection.falta}</div>}
        {projection.motivos.length ? <ul className="fundamentos">{projection.motivos.map((f, i) => <li key={i}>{f}</li>)}</ul> : null}
      </details> : <p className="sub">{projection.falta || "Sin proyección en este corte."}</p>)}
      {audit}
    </section>
  );
}
// decisión 195: los últimos meses reales de cada empresa
type History = {days: number; expected: number; coverage: number; status: "pendiente" | "ok" | "sin_datos" | "error"; detail: string};
/** Las barras seguidas, como horarios: «11:00 a 14:20 y 15:05 a 15:10». */
function spans(bars: number[]) {
  const at = (i: number) => String(Math.floor((630 + 5 * i) / 60)).padStart(2, "0") + ":" + String((630 + 5 * i) % 60).padStart(2, "0");
  const out: [number, number][] = [];
  for (const i of bars) { const last = out[out.length - 1]; if (last && last[1] === i - 1) last[1] = i; else out.push([i, i]); }
  const text = out.map(([p, q]) => p === q ? at(p) : at(p) + " a " + at(q));
  return text.length > 1 ? text.slice(0, -1).join(", ") + " y " + text[text.length - 1] : text[0];
}
type PastDay = {day: string; coverage: number; curve: [number, number][]; previous: number | null; last: number; low: number; high: number};
type PastOperation = {id: string; stamp: string; side: string; qty: number; price: number};
type PastDaysData = History & {symbol: string; items: PastDay[]; operations: PastOperation[]};
const historyText = (h: History) => h.days ? h.days + (h.days === 1 ? " día real" : " días reales") : h.status === "pendiente" ? "Trayendo los días anteriores…" : h.status === "error" ? "Yahoo no respondió" : "Sin días anteriores";
const operationText = (o: PastOperation) => o.stamp.slice(11, 16) + " " + o.side + " de " + o.qty.toLocaleString("es-AR") + " a " + money(o.price);
/** La curva de una rueda, de 10:30 a 18:00. Donde no hay precio queda en blanco. */
function DayCurve({d, done = [], big = false}: {d: PastDay; done?: PastOperation[]; big?: boolean}) {
  const W = big ? 720 : 120, H = big ? 260 : 40, L = big ? 78 : 2, R = big ? 14 : 2, T = big ? 14 : 4, B = big ? 26 : 4;
  const low = Math.min(d.low, big && d.previous ? d.previous : d.low), high = Math.max(d.high, big && d.previous ? d.previous : d.high), room = Math.max(high - low, high * .002);
  const x = (i: number) => L + i / 90 * (W - L - R), y = (p: number) => T + (high - p) / room * (H - T - B);
  let path = "", before = -9;
  for (const [i, p] of d.curve) { path += (i - before > 3 ? "M" : "L") + x(i).toFixed(1) + " " + y(p).toFixed(1); before = i; }
  const up = d.previous === null || d.last >= d.previous;
  return <svg viewBox={"0 0 " + W + " " + H} className={"day-curve " + (up ? "up" : "down")} role="img" aria-label={"Curva del " + weekDay(d.day) + ": mínimo " + money(d.low) + ", máximo " + money(d.high) + ", último " + money(d.last)}>
    {big && <>{[d.high, d.low].map((p, k) => <g key={k}><line x1={L} x2={W - R} y1={y(p)} y2={y(p)} className="guide"/><text x={L - 8} y={y(p) + 4} textAnchor="end">{money(p)}</text></g>)}
      {d.previous !== null && <line x1={L} x2={W - R} y1={y(d.previous)} y2={y(d.previous)} className="previous"><title>{"Cierre anterior: " + money(d.previous)}</title></line>}
      {[[6, "11:00"], [30, "13:00"], [54, "15:00"], [78, "17:00"]].map(([i, t]) => <text key={t} x={x(i as number)} y={H - 6} textAnchor="middle">{t}</text>)}</>}
    <path d={path}/>
    {done.map((o) => <circle key={o.id} className={o.side === "Compra" ? "buy" : "sell"} r={big ? 6 : 3.5} cy={y(Math.min(high, Math.max(low, o.price)))}
      cx={x(Math.min(90, Math.max(0, (Number(o.stamp.slice(11, 13)) * 60 + Number(o.stamp.slice(14, 16)) - 630) / 5)))}>{big && <title>{operationText(o)}</title>}</circle>)}
  </svg>;
}
// decisión 209: solo para mirar. En Real, con lo que esa cuenta compró y vendió cada día
function PastDays({symbol, name, context, real, close}: {symbol: string; name: string; context: string; real: boolean; close: () => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<PastDaysData>(), [picked, pick] = useState(""), [note, setNote] = useState("");
  const load = (again = false) => api<PastDaysData>("companies/history" + (again ? "" : "?symbol=" + encodeURIComponent(symbol)), again ? {symbol} : undefined, context)
    .then((d) => { setData(d); setNote(""); }).catch((e) => setNote((e as Error).message));
  useEffect(() => { const box = dialog.current; box?.showModal(); void load(); return () => box?.close(); }, []);
  useEffect(() => {  // lo descarga el motor: se vuelve a mirar hasta que termine
    if (data?.status !== "pendiente") return;
    const t = setTimeout(() => void load(), 3000);
    return () => clearTimeout(t);
  }, [data]);
  const items = data?.items || [], at = Math.max(0, items.findIndex((d) => d.day === picked)), d = items[at];
  const change = (x: PastDay) => x.previous ? 100 * (x.last / x.previous - 1) : null;
  const done = (x: PastDay) => real ? (data?.operations || []).filter((o) => o.stamp.startsWith(x.day)).reverse() : [];
  const failed = data?.status === "error" || data?.status === "sin_datos";
  return <dialog ref={dialog} className="past-days" aria-labelledby="past-title" onCancel={(e) => { e.preventDefault(); close(); }} onClick={(e) => { if (e.target === dialog.current) close(); }}>
    <div className="past-box">
      <header><h2 id="past-title">{name === symbol ? symbol : name + " (" + symbol + ")"} · Días anteriores</h2><button type="button" aria-label="Cerrar" onClick={close}>✕</button></header>
      {!data ? <p className="sub">{note || <Spinner label="Buscando los días…"/>}</p> : !d ? <p className="sub">{data.detail || (data.status === "pendiente" ? "Trayendo los días anteriores…" : "Todavía no hay días guardados de esta empresa.")}</p> : <>
        <div className="past-line">
          <button type="button" aria-label="Día anterior" disabled={at >= items.length - 1} onClick={() => pick(items[at + 1].day)}>◀</button>
          <DayCalendar days={items.map((x) => x.day)} selectedDay={d.day} label={weekDay(d.day)} purpose="Elegir un día" available="con precios guardados" selectDay={pick}/>
          <button type="button" aria-label="Día siguiente" disabled={!at} onClick={() => pick(items[at - 1].day)}>▶</button>
          <span>{money(d.last)}</span><span className={(change(d) || 0) < 0 ? "neg" : "pos"}>{percent(change(d))}</span>
        </div>
        <DayCurve d={d} done={done(d)} big/>
        {real && <div className="past-done" aria-label="Tus operaciones de ese día">{done(d).length ? done(d).map((o) => <span key={o.id} className={o.side === "Compra" ? "buy" : "sell"}>{operationText(o)}</span>) : <span>Sin operaciones tuyas ese día</span>}</div>}
        <div className="past-list" role="group" aria-label="Elegir un día">{items.map((x) => <button key={x.day} type="button" aria-pressed={x === d} className={x === d ? "on" : ""} onClick={() => pick(x.day)}>
          <span>{weekDay(x.day)}</span><DayCurve d={x} done={done(x)}/><small className={(change(x) || 0) < 0 ? "neg" : "pos"}>{percent(change(x))}</small></button>)}</div>
      </>}
      {data && d && (note || failed || data.status === "pendiente") && <footer>
        <small className={note ? "warn" : "sub"} role="status">{note || (failed ? data.detail : "Trayendo los días anteriores…")}</small>
        {failed && <button type="button" onClick={() => void load(true)}>Reintentar</button>}
      </footer>}
    </div>
  </dialog>;
}
type Companies = {history?: Record<string, History>; items:{symbol:string;name:string;kind:string}[]; archived:{symbol:string;name:string}[]; max:number; slow:boolean; favorites:boolean; notice:string; engines:string[]; engineSeconds:Record<string,number>};
// decisión 142: empresas en seguimiento. La simulación tiene su propia lista (decisión 156)
function useCompanies(context: string, real: boolean, loaded = "", period = "", working = false) {
  const [list, setList] = useState<Companies>(), [busy, setBusy] = useState(""), [note, setNote] = useState<{symbol: string; text: string}>();
  const mode = real ? "" : "?mode=simulation";
  // la de Real también cambia sola (favoritos de IOL): se relee en cada corte
  useEffect(() => { void api<Companies>("companies" + mode, undefined, context).then(setList).catch(() => undefined); }, [context, mode, real && loaded]);
  useEffect(() => {  // el máximo se cambia en Parámetros
    const again = () => void api<Companies>("companies" + mode, undefined, context).then(setList).catch(() => undefined);
    window.addEventListener("broker:settings", again);
    return () => window.removeEventListener("broker:settings", again);
  }, [context, mode]);
  // decisión 195: mientras se traen los días de una empresa nueva, se vuelve a mirar
  useEffect(() => {
    const waiting = Object.values(list?.history || {}).map((h) => h.status);
    if (!waiting.includes("pendiente") && !(working && waiting.includes("error"))) return;
    const t = setTimeout(() => void api<Companies>("companies" + mode, undefined, context).then(setList).catch(() => undefined), waiting.includes("pendiente") ? 4000 : 30000);
    return () => clearTimeout(t);
  }, [list, context, mode, working]);
  async function run(path: "add" | "archive", symbol: string) {
    setBusy(symbol); setNote(undefined);
    try { setList(await api<Companies>("companies/" + path + mode, {symbol}, context)); return true; }
    catch (e) { setNote({symbol, text: (e as Error).message}); return false; }
    finally { setBusy(""); }
  }
  // el aviso flota sobre la lista y se va solo: no agranda la fila ni queda de una simulación anterior (decisión 159)
  useEffect(() => { setNote(undefined); }, [context, mode, period]);
  useEffect(() => {
    if (!note) return;
    const t = setTimeout(() => setNote(undefined), 12000);
    return () => clearTimeout(t);
  }, [note]);
  return {list, real, busy, note, run, dismiss: () => setNote(undefined)};
}
// decisión 163: lo que ya se vio de cada empresa en la jornada. Se guarda en este navegador, por cuenta y por modo
function useSeen(place: string, scope: string, viewing: string[]) {
  const id = place + "|" + scope;
  const read = (): string[] => { try { const s = JSON.parse(localStorage.getItem("broker:vistas:" + place) || "{}"); return s.scope === scope ? s.keys : []; } catch { return []; } };
  const [state, set] = useState(() => ({id, keys: read()})), [, wake] = useState(0);
  const keys = state.id === id ? state.keys : read();
  // con la pestaña oculta no se da nada por visto
  useEffect(() => {
    const back = () => wake((n) => n + 1);
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, []);
  useEffect(() => {
    const fresh = viewing.filter((k) => !keys.includes(k));
    if (document.hidden || (!fresh.length && state.id === id)) return;
    const next = [...keys, ...fresh];
    try { localStorage.setItem("broker:vistas:" + place, JSON.stringify({scope, keys: next})); } catch { /* sin almacenamiento: vale hasta recargar */ }
    set({id, keys: next});
  });
  return keys;
}
// decisiones 184 y 204: verde compra, azul venta (como en el gráfico), rojo algo raro
type Novelty = "raro" | "falta" | "compra" | "venta";
type Move = {key: string; at: string; text: string; state: string; kind: Novelty; why?: string};
const NOVELTIES: [Novelty, string][] = [["raro", "Pasó algo raro y no lo viste"], ["compra", "Compra sin ver"], ["venta", "Venta sin ver"]];
const FAILED: Record<string, string> = {INTERRUMPIDA: "Falló el análisis", NO_EVALUABLE: "No se pudo decidir"};
// decisión 212: en los primeros días de una simulación la estrategia todavía no tiene días anteriores que mirar. Es esperable, no una falla
const YOUNG = /Faltan ruedas anteriores/;
/** Lo raro de una empresa en el día. Esperar no lo es. Varios cortes seguidos con problemas avisan una sola vez. */
function strangeOf(x: Asset, decisions: Decision[], real: boolean): Move[] {
  const cuts = new Map<string, Decision | undefined>();
  for (const d of decisions) if (d.symbol === x.symbol && d.stamp) cuts.set(d.stamp, FAILED[d.estado] ? d : cuts.get(d.stamp));
  const out: Move[] = [];
  let before = "";
  for (const [at, d] of [...cuts].sort(([p], [q]) => p.localeCompare(q))) {
    const kind = !d ? "" : !real && d.estado === "NO_EVALUABLE" && YOUNG.test(d.motivo || "") ? "falta" : "raro";
    if (d && kind && kind !== before) out.push(kind === "falta" ? {key: "falta:" + x.symbol + at, at, text: "Todavía no opera", state: "", kind, why: "La estrategia necesita más días anteriores."}
      : {key: "raro:" + x.symbol + at, at, text: FAILED[d.estado], state: "", kind: "raro", why: d.motivo || undefined});
    before = kind;
  }
  if (x.stale && !x.preopen && !x.ended) {
    const blank = new Set(x.missing || []);
    let last = x.prices.length - 1;
    while (last >= 0 && blank.has(last)) last--;
    const m = 630 + 5 * Math.max(0, last), at = String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
    out.push({key: "raro:" + x.symbol + ":precio:" + last, at, text: "Sin precio" + (last < 0 ? "" : " desde las " + at), state: "", kind: "raro", why: "Mientras no llegue un precio, Broker no la analiza."});
  }
  return out;
}
function CompanyList({assets, orders, decisions = [], symbol, choose, store, account, context, runId = "", day = ""}: {account?: IolState; assets: Asset[]; orders: Order[]; decisions?: Decision[]; symbol?: string; choose: (s: string) => void; store: ReturnType<typeof useCompanies>; context: string; runId?: string; day?: string}) {
  const [q, search] = useState(""), [filter, setFilter] = useState(0), [past, setPast] = useState<{symbol: string; name: string}>(), [companyGraph,setCompanyGraph] = useState<{symbol:string;name:string;archived?:boolean}>();
  const {list, real, busy, note, run} = store, full = !!list && list.items.length >= list.max;
  const text = q.trim().toLowerCase(), typed = q.trim().toUpperCase(), ARCHIVED = 4;
  // decisión 166: los filtros van en un menú que flota, así la lista no se mueve; se cierra al elegir, al tocar afuera o con Escape
  const FILTERS = ["Todas", "Cartera", "Sin posición", "Compras pendientes", "Archivadas"], [filtering, setFiltering] = useState(false), menu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!filtering) return;
    const outside = (e: PointerEvent) => { if (!menu.current?.contains(e.target as Node)) setFiltering(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { setFiltering(false); menu.current?.querySelector("button")?.focus(); } };
    document.addEventListener("pointerdown", outside); document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [filtering]);
  const matches = (x: {symbol: string; name: string; kind?: string}) => (x.symbol + " " + x.name + " " + (x.kind || "")).toLowerCase().includes(text);
  // decisión 147: en Real, lo que tenés y tus compras pendientes son las de IOL
  const owned = (x: {symbol: string; lots?: Asset["lots"]}) => real ? account?.positions.find((p) => p.symbol === x.symbol)?.qty || 0 : (x.lots || []).reduce((n, l) => n + (l.qty ?? 1), 0);
  const buying = (s: string) => real ? !!account?.operations?.some((o) => o.symbol === s && o.side === "Compra" && o.state === "Pendiente") : orders.some((o) => o.symbol === s && isPending(o) && o.side === "Compra");
  // decisión 163: operaciones de hoy. En Real, las de IOL y las propuestas de Broker (una cumplida en IOL se cuenta una sola vez)
  const movesOf = (s: string): Move[] => [
    ...orders.filter((o) => o.symbol === s && (!o.day || o.day === day) && !(real && o.iol)).map((o) => ({key: orderKey(o) + ":" + (o.filled ?? (o.fill ? 1 : 0)), at: o.at,
      text: (real ? (o.side === "Compra" ? "Compraría " : "Vendería ") : o.side + " ") + (o.qty ?? 1) + (hasTarget(o) ? (o.rising ? " si sube a " : " a ") + money(o.target) : ""), state: orderState(o, real), kind: (o.side === "Compra" ? "compra" : "venta") as Novelty})),
    ...(real && day ? account?.operations || [] : []).filter((o) => o.symbol === s && o.stamp.slice(0, 10) >= day).map((o) => ({key: o.id + o.stamp + ":" + o.state, at: o.stamp.slice(11, 16),
      text: o.side + " " + (o.qty ?? "") + (o.price === null ? "" : " a " + (o.currency === "ARS" ? money(o.price) : o.currency + " " + (o.price / 100).toLocaleString("es-AR"))), state: o.state + " en IOL", kind: (o.state === "Rechazada" ? "raro" : o.side === "Compra" ? "compra" : "venta") as Novelty})),
  ].sort((x, y) => y.at.localeCompare(x.at));
  const moves = Object.fromEntries(assets.map((x) => [x.symbol, [...strangeOf(x, decisions, real), ...movesOf(x.symbol)]]));
  const seen = useSeen(context + (real ? ":real" : ":simulacion"), runId + day, (symbol && moves[symbol] || []).map((m) => m.key));
  // decisión 184: un punto por cada clase de novedad sin ver; si coinciden, van uno al lado del otro
  const news = (s: string) => s === symbol ? [] : NOVELTIES.filter(([k]) => moves[s].some((m) => m.kind === k && !seen.includes(m.key)));
  // primero lo que se tiene, después lo que tuvo operaciones hoy; con el mouse encima no se reordena
  const [hover, setHover] = useState(false), order = useRef<string[]>([]);
  const group = (x: Asset) => owned(x) ? 0 : moves[x.symbol].length || buying(x.symbol) ? 1 : 2;
  if (!hover) order.current = assets.slice().sort((x, y) => group(x) - group(y)).map((x) => x.symbol);
  const place = (x: Asset) => { const i = order.current.indexOf(x.symbol); return i < 0 ? assets.length : i; };
  const sorted = assets.slice().sort((x, y) => place(x) - place(y));
  // una sola desplegada: la elegida. La fila tocada queda bajo el mouse y su detalle, a la vista
  const [open, setOpen] = useState(true), scroller = useRef<HTMLDivElement>(null), touched = useRef<{row: HTMLElement; top: number}>(undefined);
  const touch = (s: string, button: HTMLElement) => {
    const row = button.parentElement!;
    touched.current = {row, top: row.getBoundingClientRect().top};
    if (s === symbol) setOpen(!open); else { setOpen(true); choose(s); }
  };
  useLayoutEffect(() => {
    const box = scroller.current, t = touched.current;
    touched.current = undefined;
    if (!box || !t) return;
    box.scrollTop += t.row.getBoundingClientRect().top - t.top;
    const below = t.row.getBoundingClientRect().bottom - box.getBoundingClientRect().bottom;
    if (below > 0) box.scrollTop += below;
  }, [open, symbol]);
  const rows = filter === ARCHIVED ? [] : sorted.filter((x) => matches(x) && (!filter || (filter === 1 && owned(x)) || (filter === 2 && !owned(x)) || (filter === 3 && buying(x.symbol))));
  // recién agregadas: todavía no tuvieron un corte
  const fresh = filter ? [] : (list?.items || []).filter((x) => matches(x) && !assets.some((y) => y.symbol === x.symbol));
  const archived = filter === ARCHIVED ? (list?.archived || []).filter(matches) : [];
  const addable = !!list && filter !== ARCHIVED && /^[A-Z0-9.]{2,12}$/.test(typed) && !list.items.some((x) => x.symbol === typed);
  const add = async (s: string) => { if (await run("add", s)) { search(""); setFilter(0); } };
  const said = (text: string) => <span className="sub">{text}</span>;
  const warned = note && <button type="button" role="alert" className="company-note" title="Cerrar" onClick={store.dismiss}>{note.text}</button>;
  // decisión 208: un solo pie con las acciones en íconos, igual en la desplegada y en la recién agregada
  const foot = (x: {symbol: string; name: string}) => {
    const h = list?.history?.[x.symbol], archivable = !!list && list.items.length > 1 && list.items.some((y) => y.symbol === x.symbol);
    const followed = !!list?.items.some(y=>y.symbol===x.symbol);
    return (h || archivable || followed) && <div className="company-foot">
      {h && <span title={h.detail || undefined}>{historyText(h)}</span>}
      <div className="company-tools">
        {followed && <button type="button" aria-label={"Ver grafo empresarial de " + x.symbol} title="Ver grafo empresarial" onClick={()=>setCompanyGraph(x)}><GraphIcon/></button>}
        {h && <button type="button" aria-label={"Ver los días anteriores de " + x.symbol} title="Ver días anteriores" onClick={() => setPast(x)}>
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M2.5 3.5h11v10h-11zM2.5 6.5h11M5.5 2v3M10.5 2v3" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/></svg></button>}
        {archivable && <button type="button" disabled={!!busy} aria-label={"Archivar " + x.symbol} title="Archivar: deja de seguirla. Conserva su historia y se puede volver a seguir" onClick={() => void run("archive", x.symbol)}>
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M2 3h12v3H2zM3 6v7h10V6M6.5 9h3" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/></svg></button>}
      </div>
    </div>;
  };
  const follow = (s: string, label: string) => <button type="button" className="company-act on" disabled={!!busy || full} title={full ? "Ya hay " + list!.max + " empresas: archivá una para hacer lugar" : real ? "Se comprueba en IOL" : "Con precios simulados"}
    aria-label={label + " " + s} onClick={() => void add(s)}>{busy === s ? "Buscando…" : label}</button>;
  return (
    <div className="company-col"><aside className="panel company-panel">
      <div className="pad">
        <div className="company-title"><h3>Empresas</h3>
          {list && !filter && <small className={list.slow || list.notice ? "warn" : "sub"} title={list.notice || (list.slow ? "Con el motor elegido, tantas empresas pueden no entrar en un corte. Mirá «Cada cuánto analiza Broker» en Parámetros" : "Empresas en seguimiento")}>{list.items.length} de {list.max}</small>}
          <div className="company-filter" ref={menu}>
            <button type="button" className={filter ? "on" : ""} aria-expanded={filtering} aria-label={"Filtrar empresas: " + FILTERS[filter]} title="Filtrar empresas" onClick={() => setFiltering(!filtering)}>
              {filter > 0 && <span>{filter === 3 ? "Pendientes" : FILTERS[filter]}</span>}
              <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M2 4h12M4.5 8h7M7 12h2" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/></svg>
            </button>
            {filtering && <div className="company-filter-menu" role="group" aria-label="Filtrar empresas">
              {FILTERS.map((t, k) => <button key={t} type="button" aria-pressed={filter === k} className={filter === k ? "on" : ""} onClick={() => { setFilter(k); setFiltering(false); }}>{t}</button>)}
            </div>}
          </div>
        </div>
        <form onSubmit={(e) => { e.preventDefault(); if (addable && !full && !busy) void add(typed); }}>
          <input type="search" value={q} aria-label="Buscar o agregar empresa" placeholder="Buscar o agregar (ej. BMA)" onChange={(e) => search(e.target.value)} />
        </form>
      </div>
      <div className="company-scroll" ref={scroller} onPointerEnter={(e) => { if (e.pointerType === "mouse") setHover(true); }} onPointerLeave={() => setHover(false)}>
      {rows.map((x) => {
        const on = symbol === x.symbol, unfolded = on && open, qty = owned(x), done = moves[x.symbol];
        return <div key={x.symbol} className="company-row">
          <button className={"company slim " + (on ? "on" : "")} aria-expanded={unfolded} aria-current={on || undefined} title={x.name} onClick={(e) => touch(x.symbol, e.currentTarget)}>
            <b>{x.symbol}</b>
            {news(x.symbol).map(([k, t]) => <i key={k} className={"company-dot " + k} role="img" aria-label={t} title={t}/>)}
            {qty > 0 && <small title="En cartera" aria-label={qty.toLocaleString("es-AR") + " en cartera"}>{qty.toLocaleString("es-AR")}</small>}
            <span className="company-price">{money(x.last ?? x.prices.at(-1)!)}</span>
            <i className="company-chevron" aria-hidden="true"/>
          </button>
          {unfolded && <div className="company-more">
            <div className="company-about"><span>{x.name} · {x.kind}</span>
              {(qty > 0 || !real || !!account?.syncedAt) && <span>{qty ? qty.toLocaleString("es-AR") + " en cartera" : "Sin posición"}</span>}</div>
            {done.length ? <ul>{done.slice(0, 3).map((m) => <li key={m.key} className={m.kind} title={m.why}><span>{m.at}</span><span>{m.text}<small>{m.state || (m.why && m.why.length > 110 ? m.why.slice(0, 108) + "…" : m.why)}</small></span></li>)}</ul> : <div>Sin operaciones hoy</div>}
            {done.length > 3 && <div className="company-rest">y {done.length - 3} más hoy</div>}
            {foot(x)}
          </div>}
        </div>;
      })}
      {fresh.map((x) => <div key={x.symbol} className="company-row editable fresh"><div className="company"><span><b>{x.symbol}</b> <small>{x.kind}</small>{said((owned(x) ? "En cartera · " + owned(x).toLocaleString("es-AR") + ". " : "") + "Aparece en el próximo corte con precio")}</span></div>{foot(x)}</div>)}
      {archived.map((x) => <div key={x.symbol} className="company-row editable"><div className="company"><span><b>{x.symbol}</b>{said(x.name)}</span></div><div className="company-tools"><button type="button" aria-label={"Ver grafo empresarial de " + x.symbol} title="Ver grafo empresarial sin reactivar el seguimiento" onClick={()=>setCompanyGraph({...x,archived:true})}><GraphIcon/></button></div>{follow(x.symbol, "Seguir")}</div>)}
      {addable && <div className="company-row editable"><div className="company"><span><b>{typed}</b>{said(list!.archived.some((x) => x.symbol === typed) ? "Archivada" : "No está en seguimiento")}</span></div>{follow(typed, "Agregar")}</div>}
      {!rows.length && !fresh.length && !archived.length && !addable && <div className="pad sub">{filter === ARCHIVED && !text ? "Ninguna archivada" : "Sin coincidencias"}</div>}
      </div>
      {warned}
      {companyGraph && <CompanyGraph key={companyGraph.symbol} symbol={companyGraph.symbol} name={companyGraph.name} archived={companyGraph.archived} context={context} real={real} api={api} close={()=>setCompanyGraph(undefined)}/>}
      {past && <PastDays symbol={past.symbol} name={past.name} context={context} real={real} close={() => setPast(undefined)}/>}
    </aside></div>
  );
}
// antes del primer corte ya se puede armar la lista
function CompaniesAlone({context, account}: {context: string; account?: IolState}) {
  const store = useCompanies(context, true);
  return <div className="main alone" style={{marginTop: 12}}><CompanyList assets={[]} orders={[]} store={store} account={account} context={context} choose={() => undefined}/></div>;
}
// decisión 144: la misma jornada según cada estrategia. Solo cambia lo que se mira: opera la de Parámetros
type Expert = {id: string; stamp: string | null; companies: Record<string, {result: number; buys: number; sells: number}> | null};
type ExpertDay = {stamp: string | null; projections: Projection[]; decisions: Decision[]; orders: Order[]; assets: Pick<Asset, "symbol" | "lots" | "realized" | "openResult">[]};
// `run`: la simulación que se mira, o "" en Real. `fast`: reloj acelerado; ahí solo se trae la jornada de `wanted`, la que se está mirando
function useExperts(context: string, run: string, on: boolean, fast: boolean, loaded: string, inUse: string, wanted?: string, archived = false, working = true) {
  const [list, setList] = useState<Expert[]>([]), [days, setDays] = useState<Record<string, ExpertDay>>({});
  const now = useRef({loaded, wanted, fast, working}), kick = useRef<() => void>(() => undefined);
  now.current = {loaded, wanted, fast, working};
  useEffect(() => {
    if (!on) return;
    setList([]); setDays({});
    const have: Record<string, string> = {}, query = new URLSearchParams({day:loaded.slice(0,10),...(run?{runId:run}:{})}).toString();
    let live = true, busy = false, again = false, timer: ReturnType<typeof setTimeout>;
    // se calculan después del corte en vivo: se vuelve a mirar hasta que estén al día. En Real se traen todas, para que cambiar sea instantáneo
    const load = async () => {
      if (busy) { again = true; return; }
      busy = true; again = false; clearTimeout(timer);
      const rows = await api<Expert[]>("iol/strategies?" + query, undefined, context).catch(() => undefined);
      if (!live) return;
      if (rows) setList(rows);
      const {loaded, wanted, fast} = now.current;
      await Promise.all((rows || []).filter((r) => (!fast || r.id === wanted) && (r.id === inUse ? (have[r.id] || "") < loaded : r.stamp && have[r.id] !== r.stamp)).map(async (r) => {
        const day = await api<ExpertDay>("iol/strategy?id=" + r.id + "&" + query, undefined, context).catch(() => undefined);
        if (live && day) { have[r.id] = day.stamp || ""; setDays((d) => ({...d, [r.id]: day})); }
      }));
      if (!live) return;
      busy = false;
      const behind = !rows || rows.some((r) => (!now.current.fast || r.id === now.current.wanted || r.id !== inUse) && ((r.id === inUse ? have[r.id] : r.stamp) || "") < now.current.loaded);
      if (again) void load(); else if (behind && !archived && now.current.working) timer = setTimeout(() => void load(), now.current.fast ? 1000 : 5000);
    };
    kick.current = () => void load();
    void load();
    return () => { live = false; clearTimeout(timer); kick.current = () => undefined; };
  }, [context, run, on, inUse, loaded.slice(0,10), archived]);
  const first = useRef(true);
  useEffect(() => { if (first.current) first.current = false; else kick.current(); }, [loaded, wanted, working]);
  return {list, days};
}
// decisión 172: las vistas de la jornada van en la misma barra que las herramientas
const PROPOSALS = 4;
function Views({page, go, alerts, real}: {page:number; go:(n:number)=>void; alerts:number; real:boolean}) {
  const views: [number, string][] = [[0, "Jornada"], [1, "Órdenes"], ...(real ? [[PROPOSALS, "Propuestas"] as [number, string]] : []), [2, "Alertas"], [3, "Registro"]];
  return <nav className="views" aria-label="Vistas de la jornada">{views.map(([n, label]) =>
    <button key={n} type="button" aria-pressed={page === n} className={page === n ? "on" : ""} title={n === PROPOSALS ? "Lo que Broker habría hecho. No se envía a IOL" : undefined} onClick={() => go(n)}>
      {label}{n === 2 && alerts > 0 && <span className="pill warn">{alerts}</span>}</button>)}</nav>;
}
// decisión 232: lo que falla ahora al traer datos, aparte de lo que pasó en un corte
function DataAlerts({items}: {items: DataAlert[]}) {
  return <div className="panel pad sep data-alerts" role="status"><h3>Problemas para obtener datos</h3>
    {items.map(({source, text}) => <p key={source} className="warn"><b>{source}.</b> {text}</p>)}</div>;
}
type View = {symbol: string; strategy: string; available?:boolean};
type SavedJourney = {day:string;stamp:string;data:Cut;stamps:string[];storedStamps:string[]};
type JourneyDay = {day:string;stamp:string};
function Panel({ data, status, loaded, iol, page, go, onView, archived, savedStamps, initialView, journeyControl }: { data: Cut; status: Status; loaded: string; iol: Iol; page: number; go: (n: number) => void; onView: (v: View) => void; archived?:boolean; savedStamps?:string[]; initialView?:View; journeyControl?:ReactNode }) {
  const [wanted, choose] = useState(initialView?.symbol || "EDN"),
    [orderFilter, of] = useState(0),
    [selection, pick] = useState<Order>(),
    [chosenCut, chooseCut] = useState<string>(),
    [cutSide, setCutSide] = useState<Side>(),
    [cache, setCache] = useState<Record<string, Cut>>({});
  // decisión 142: se ven las empresas en seguimiento; una archivada desaparece enseguida
  const store = useCompanies(status.accountContext, status.mode === "real", loaded, status.simulation?.runId, !!status.working), items = store.list?.items;
  // en Simulación, la que otra cuenta archivó y acá sigue comprada o con una orden pendiente se ve hasta que se cierre (decisión 159)
  const held = (x: Asset) => status.mode !== "real" && (x.lots.length > 0 || data.orders.some((o) => o.symbol === x.symbol && isPending(o)));
  const active = archived ? data.assets : items ? data.assets.filter((x) => items.some((i) => i.symbol === x.symbol) || held(x)) : data.assets, followed = active.length ? active : items ? [] : data.assets;
  const inUse = status.real.strategy, isReal = status.mode === "real";
  const day = loaded.slice(0, 10), run = isReal ? "" : status.simulation?.runId || "", fast = !isReal && (status.simulation?.speed || 1) > 1;
  const [picked, setExpert] = useState<string>(initialView?.strategy || inUse), waiting = data.assets.some((x) => x.waiting), expert = picked !== inUse && !waiting ? picked : undefined;
  // la que opera ya trae sus proyecciones en cada corte; se la pide solo si algún corte del día se hizo con otra
  const mixed = (data.dayProjections || []).some((p) => p.autor && p.autor !== inUse);
  const experts = useExperts(status.accountContext, run, (isReal || !!run) && !waiting, fast, loaded, inUse, expert || (mixed ? inUse : undefined), !!archived, !!status.working);
  const dayOf = (id: string) => (experts.days[id]?.stamp || "").startsWith(day) ? experts.days[id] : undefined, seen = expert ? dayOf(expert) : undefined;
  const market = followed.find((x) => x.symbol === wanted) || followed[0] || data.assets[0], symbol = market.symbol;
  useEffect(() => { onView({ symbol, strategy: expert || inUse, available: !expert || !!seen?.stamp }); }, [symbol, expert, inUse, seen?.stamp]);
  // decisión 153: la proyección es la del autor que se mira. La de la estrategia en uso es la que hizo en vivo; los cortes que se
  // analizaron con otra (o antes de esta decisión) se completan con los que Broker recorrió después con ella.
  const mine = expert || inUse, lived = (data.dayProjections || []).filter((p) => p.autor === mine);
  const redone = (dayOf(mine)?.projections || []).filter((p) => expert || !lived.some((q) => q.stamp === p.stamp && q.symbol === p.symbol));
  const projected = [...(expert ? [] : lived), ...redone].filter((p) => p.symbol === symbol).sort((p, q) => p.stamp.localeCompare(q.stamp));
  const recent = usePriceNow(status.accountContext, isReal && !archived && !waiting && !!status.working, symbol, loaded);
  const atCut: Asset = expert ? {...market, lots: [], realized: 0, openResult: 0, ...seen?.assets.find((x) => x.symbol === symbol)} : market;
  const a: Asset = recent.length && atCut.curve?.length ? {...atCut, curve: [...atCut.curve, ...recent.filter(([i]) => i >= atCut.curve!.at(-1)![0])], last: recent.at(-1)![1]} : atCut;
  // decisión 261: cada autor con su frecuencia: si se mira otro, los cortes son los que Broker recorrió con él
  const ofExpert = expert && seen ? [...seen.decisions, ...seen.projections].map((d) => day + " " + d.stamp) : [], live = status.stamps.filter(t=>t.startsWith(day)&&t<=loaded);
  const stampsOfDay = [...new Set([loaded,...(ofExpert.length ? ofExpert : live)])].filter((t) => t && t <= loaded).sort();
  const visualEvery = status.visualCutMinutes || 10;
  const groups = new Map<number, string[]>();
  for (const t of stampsOfDay) {
    const n = Math.ceil((stampMinutes(t) - 630) / visualEvery);
    groups.set(n, [...(groups.get(n) || []), t]);
  }
  const cuts: CutMark[] = [...groups.values()].map(members => {
    const stamp = members[members.length - 1];
    return {stamp, members, i: Math.max(0, Math.min(Math.max(0, a.prices.length - 1, a.curve?.at(-1)?.[0] ?? 0), (stampMinutes(stamp) - 630) / 5))};
  });
  const decided = ((expert ? seen?.decisions : data.dayDecisions) || []).filter((d) => d.symbol === symbol);
  const chosenGroup = cuts.find(c => chosenCut && c.members.includes(chosenCut));
  const cutStamp = chosenCut && stampsOfDay.includes(chosenCut) ? chosenCut : stampsOfDay.at(-1);
  // decisión 267: las compras o las ventas del tramo elegido, con el estado de la orden de cada una
  const chosenOps = !chosenGroup || !cutSide ? [] : decided.filter((d) => isOperation(d) && sideOf(d) === cutSide && chosenGroup.members.some((t) => t.slice(11) === d.stamp))
    .sort((p, q) => p.stamp!.localeCompare(q.stamp!));
  const graph = useTechniqueGraph(status.accountContext,run,day,(ofExpert.length ? [...live].sort().reverse().find((t) => t <= (cutStamp || loaded)) : cutStamp) || loaded,symbol,mine,isReal || !!run);
  useEffect(()=>{chooseCut(undefined);pick(undefined);setCache({});},[day]);
  useEffect(() => {
    if (!chosenCut || !cutStamp || expert || cache[cutStamp] || (archived && !savedStamps?.includes(cutStamp))) return;
    let live = true;
    api<Cut>("cut?stamp=" + encodeURIComponent(cutStamp) + "&runId=" + encodeURIComponent(status.simulation?.runId || ""), undefined, status.accountContext)
      .then((x) => { if (live) setCache((old) => ({ ...old, [cutStamp]: x })); })
      .catch(() => undefined);
    return () => { live = false; };
  }, [cutStamp, chosenCut, archived, expert]);
  const orders = data.orders.slice().reverse(),
    specific = (expert ? (seen?.orders || []).slice().reverse() : orders).filter((o) => o.symbol === symbol),
    selected = specific.find(o => o.at === selection?.at && o.lot === selection?.lot && o.day === selection?.day),
    // decisión 131: las de hoy van en el gráfico; de los días anteriores, primero lo que sigue sin vender
    today = specific.filter((o) => !o.day || o.day === day), before = specific.filter((o) => o.day && o.day < day),
    kept = before.filter((o) => o.side === "Compra" && a.lots.some((l) => l.id === o.lot)), past = before.filter((o) => !kept.includes(o));
  // órdenes enviadas en el corte elegido (entre el corte anterior y este)
  const inCut = (o: Order) => {
    if (!chosenCut || (o.day && o.day !== day)) return false;
    if (chosenOps.length) return o.side === cutSide && chosenOps.some((d) => d.stamp === o.at);
    const k = stampsOfDay.indexOf(chosenCut), t = Number(o.at.slice(0, 2)) * 60 + Number(o.at.slice(3));
    return t > (k > 0 ? stampMinutes(stampsOfDay[k - 1]) : -1) && t <= stampMinutes(chosenCut);
  };
  const tabs = (labels: string[], i: number, set: (n: number) => void) =>
    labels.map((t, k) => (
      <button
        key={t}
        aria-pressed={i === k}
        className={i === k ? "on" : ""}
        onClick={() => set(k)}
      >
        {t}
      </button>
    ));
  // lo que hizo la simulación va en presente; lo de Real y lo de una estrategia que solo se mira, en condicional (decisiones 147 y 156)
  const would = isReal || (!!expert && page === 0);
  function open(o: Order) {
    choose(o.symbol);
    pick(o);
    go(0);
  }
  function rows(items: Order[]) {
    return items.length ? (
      items.map((o) => (
        <button
          key={orderKey(o)}
          className={"event " + (!page && selected === o ? "on" : !page && inCut(o) ? "in-cut" : "")}
          onClick={() => { chooseCut(undefined); open(o); }}
        >
          <span>{o.day && o.day !== day && <small className="other-day">{shortDay(o.day)}</small>}{o.at}</span>
          <Marker o={o} />
          <span>
            {page === 1 || page === PROPOSALS
              ? o.symbol +
                " · " +
                (data.assets.find((x) => x.symbol === o.symbol)?.kind || "Archivada") +
                " · "
              : ""}
            {would ? (o.side === "Compra" ? "Compraría" : "Vendería") + (o.kind === "Programada" ? "" : " en el momento") : o.side + " " + o.kind.toLowerCase()}{hasTarget(o) ? (o.rising ? " · si sube a " : " · ") + money(o.target) : ""}{o.replaces ? " · reemplaza la de las " + o.replaces : ""}
          </span>
          <span className={"state " + (o.fill ? "pos" : isPending(o) ? "warn" : "sub")}>
            {orderState(o, would)}
          </span>
          {!page && selected === o && (
            <span className="detail">
              {o.reason}
              <small>
                Lote {o.pair ?? o.lot}{o.author ? " · " + quien(o.author) : ""}{o.switched ? " · se canceló al cambiar de estrategia" : ""}{o.cancelled ? " · se canceló a las " + o.cancelled : ""}{(() => { const l = a.lots.find((x) => x.id === o.lot); return l ? " · costo " + money(l.cost) : ""; })()} · {o.qty ?? 1} {(o.qty ?? 1) === 1 ? "unidad" : "unidades"} ·{" "}
                {o.iol ? (o.iol.price ? "En IOL: " + o.iol.qty + " a " + money(o.iol.price) + " a las " + o.iol.at : "En IOL") : (o.fills || []).length > 1 ? (o.fill ? (would ? "Se habría hecho en partes: " : "Ejecutada en partes: ") : orderState(o, would) + ": ") + o.fills!.map((f) => f.at + " " + f.qty + " a " + money(f.price)).join(" · ") : o.fill ? (would ? "Se habría hecho " : "Ejecución simulada ") + o.fill + (o.fills?.[0] ? " a " + money(o.fills[0].price) : "") : o.filled ? orderState(o, would) : isReal ? "No se envía a IOL" : "Sin ejecución"}{" "}
                {isPending(o) && o.expectedNet != null ? "· Dejaría " + money(o.expectedNet) : o.net !== null ? (would ? "· Habría dejado " : "· Neto ") + money(o.net) : ""}
              </small>
            </span>
          )}
        </button>
      ))
    ) : (
      <p className="sub pad">{would ? "Sin propuestas." : "Sin órdenes para esta selección."}</p>
    );
  }
  return (
    <>
      {page === 0 && (
        <>
          {archived ? <p className="panel pad sub">Jornada guardada del {weekDay(day)} · solo lectura · cierre registrado {loaded.slice(11)}</p> : isReal ? <IolStats iol={iol}/> : <SimStats data={data} day={loaded.slice(0, 10)} simulation={status.simulation}/>}
          <div className="main">
            {archived ? <section className="panel pad"><h3>Empresas de esta jornada</h3>{!followed.some(x=>x.symbol===wanted)&&<small className="sub">{wanted}: sin datos guardados este día</small>}{followed.map(x=><button type="button" className={"event saved-company "+(x.symbol===symbol?"on":"")} key={x.symbol} onClick={()=>{choose(x.symbol);pick(undefined);}}>{x.symbol} · {x.name}</button>)}</section> : <CompanyList assets={a === atCut ? followed : followed.map((x) => x.symbol === symbol ? {...x, last: a.last} : x)} orders={orders} decisions={data.dayDecisions} symbol={symbol} store={store} account={iol.data} context={status.accountContext} runId={run} day={day}
              choose={(s) => { choose(s); pick(undefined); }}/>}
            <Proposals.Provider value={would}><section className="panel pad">
              {journeyControl}
              {expert && archived && !seen?.stamp && <p className="sub">No hay resultados guardados de {quien(expert)} para esta fecha (o aún se están recuperando).</p>}
              <Chart
                a={a}
                author={quien(expert || inUse)}
                priceAt={waiting ? undefined : loaded.slice(11, 16)}
                fresh={a !== atCut}
                isReal={isReal}
                owned={isReal && !archived ? iol.data?.positions.find((p) => p.symbol === symbol) : undefined}
                experts={(isReal || !!run) && !waiting && experts.list.map((e) => {
                  const on = e.id === (expert || inUse), late = !archived && e.id !== inUse && (e.stamp || "") < (fast ? day : loaded);
                  const own = e.companies?.[symbol];  // decisión 158: solo lo de la empresa que se mira
                  return <button key={e.id} type="button" className={on ? "on" : ""} aria-pressed={on} onClick={() => { pick(undefined); setExpert(e.id); }}
                    disabled={!!archived && e.id!==inUse && !e.stamp} title={(archived && !e.stamp ? "Sin comparación guardada para este día" : e.id === inUse ? "Es la elegida en Parámetros" : "Solo para mirar, con el motor mecánico") + (late ? ". Calculando" + (e.stamp ? ", va por las " + e.stamp.slice(11) : "") : "") + (own ? ". Hoy en " + a.name + ": " + own.buys + (own.buys === 1 ? " compra y " : " compras y ") + own.sells + (own.sells === 1 ? " venta" : " ventas") : "")}>
                    <i className={e.id === inUse ? "uses" : late ? "late" : ""} aria-label={e.id === inUse ? "Elegida" : late ? "Calculando" : undefined}/>{quien(e.id)} <small className={(own?.result || 0) < 0 ? "neg" : (own?.result || 0) > 0 ? "pos" : ""}>{own ? money(own.result) : archived && !e.stamp ? "s/d" : "…"}</small></button>;
                })}
                orders={today}
                day={day}
                picked={selected}
                highlight={inCut}
                pick={pick}
                cuts={waiting ? [] : cuts}
                cutStamp={chosenCut}
                cutSide={cutSide}
                onCut={(t, side) => { pick(undefined); chooseCut(chosenGroup?.stamp === t && cutSide === side ? undefined : t); setCutSide(side); }}
                decisions={decided}
                projections={projected}
                summary={projected.some((p) => p.rango) ? undefined : projectionScore(projected)}
                range={rangeScore(projected)}
                graph={graph?.data} graphError={graph?.error} graphEnabled={isReal||!!run}
                trendCfg={status.trend}
                levelCfg={status.levels}
                patternCfg={status.patterns}
                chartHidden={status.chartHidden}
                context={status.accountContext}
              />
              {chosenGroup && chosenOps.length > 0 && <CutOperations key={chosenGroup.stamp + cutSide} side={cutSide!} from={chosenGroup.members[0].slice(11)} to={chosenGroup.stamp.slice(11)} who={quien(expert || inUse)}
                decisions={chosenOps} orders={today.filter((o) => o.side === cutSide)} close={() => chooseCut(undefined)} exact={(t) => { chooseCut(day + " " + t); setCutSide(undefined); }}/>}
              {chosenGroup && !chosenOps.length && chosenGroup.members.length > 1 && <div className="sep">
                <label>Resumen visual · {chosenGroup.members.length} análisis desde {chosenGroup.members[0].slice(11)} hasta {chosenGroup.stamp.slice(11)}
                  <select value={chosenCut} onChange={e=>{chooseCut(e.target.value);setCutSide(undefined);}}>
                    {chosenGroup.members.map(t=><option key={t} value={t}>{t.slice(11)} · ver decisión exacta</option>)}
                  </select>
                </label>
              </div>}
              {chosenCut && !chosenOps.length && cutStamp === chosenCut && <CutEvidence key={expert || inUse} who={quien(expert || (cache[cutStamp] ?? (cutStamp === loaded ? data : undefined))?.strategy || inUse)} stamp={cutStamp} symbol={symbol} cut={expert ? seen && (seen.stamp || "") >= cutStamp ? {...data, decisions: seen.decisions.filter((d) => d.stamp === cutStamp.slice(11))} : undefined : cache[cutStamp] ?? (cutStamp === loaded ? data : archived ? {...data,decisions:(data.dayDecisions||[]).filter(d=>d.stamp===cutStamp.slice(11))} : undefined)} close={() => chooseCut(undefined)}
                projection={projected.find((p) => p.stamp === cutStamp.slice(11))}
                audit={(isReal || run) && <AuditCut api={api} money={money} context={status.accountContext} run={run} symbol={symbol} stamp={cutStamp}
                  strategy={expert || (data.dayCuts || []).find(x => x.stamp === cutStamp.slice(11))?.strategy || (data.dayDecisions || []).find(d => d.stamp === cutStamp.slice(11) && d.symbol === symbol)?.autor || (cache[cutStamp] ?? data).strategy || inUse}/>} />}
              <div className="sep">
                <h3>{(would ? "Qué haría Broker según " : "Qué hizo Broker según ") + quien(expert || inUse)}</h3>
                <div className="sub">
                  {isReal ? "Propuestas con tu saldo de IOL. No se envían. Tocá una para ver el motivo." : expert ? "Solo para mirar: la simulación opera con " + quien(inUse) + ". Tocá una para ver el motivo." : a.lots.length
                    ? a.lots.length + (a.lots.length === 1 ? " lote abierto" : " lotes abiertos") + ". Tocá una orden para ver su costo y su motivo."
                    : "Sin lotes abiertos"}
                </div>
                {rows(today)}
                {kept.length > 0 && <><h3 className="kept-title">{would ? "De días anteriores, todavía no vendería" : "De días anteriores, sin vender"}</h3>{rows(kept)}</>}
                {past.length > 0 && <details className="past-orders"><summary>{would ? "Otras propuestas" : "Otras órdenes"} de días anteriores ({past.length})</summary>{rows(past)}</details>}
              </div>
            </section></Proposals.Provider>
          </div>
        </>
      )}
      {isReal && page === 1 && !archived && <IolOrders iol={iol}/>}
      {isReal && page === 1 && archived && <div className="panel pad">Órdenes/propuestas guardadas de {weekDay(day)}{rows(orders.filter(o=>o.day===day))}</div>}
      {(page === PROPOSALS || (page === 1 && !isReal)) && (
        <div className="panel pad sep">
          <div className="tabs">
            {tabs(
              isReal ? ["Todas", "Se habrían hecho", "Esperan el precio", "Compras", "Ventas"] : ["Todas", "Ejecutadas", "Pendientes", "Compras", "Ventas"],
              orderFilter,
              of,
            )}
          </div>
          {rows(
            orders.filter(o=>!archived || o.day===day).filter(
              (o) =>
                [
                  true,
                  !!o.fill,
                  isPending(o),
                  o.side === "Compra",
                  o.side === "Venta",
                ][orderFilter],
            ),
          )}
        </div>
      )}
      {page === 2 && !archived && !!status.dataAlerts?.length && <DataAlerts items={status.dataAlerts}/>}
      {page === 2 && (
        <div className="panel pad sep">
          <h3>Alertas del corte</h3>
          {data.alerts.length ? (
            data.alerts.map((t) => (
              <p key={t} className="warn">
                {t}
              </p>
            ))
          ) : (
            <p>Sin incidencias.</p>
          )}
        </div>
      )}
      {archived && page===3 && <div className="panel pad sub">El registro de eventos en vivo no corresponde a esta jornada. Consultá los cortes guardados en Jornada.</div>}
      {page === 3 && !archived && (
        <div className="panel pad sep">
          <h3>Registro actual · Últimos 40 eventos</h3>
          {status.events.map((e) => (
            <div key={e.id} className="log sep">
              <span className="sub">
                {new Date(e.at * 1000).toLocaleString("es-AR", {
                  timeZone: "America/Argentina/Buenos_Aires",
                })}
              </span>
              <b>{e.source}</b>
              {e.text}
            </div>
          ))}
        </div>
      )}
    </>
  );
}
function PauseDialog({ cancel, confirmPause, busy }: {
  cancel: () => void;
  confirmPause: () => void;
  busy: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const cancelButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const element = dialog.current;
    const previous = document.activeElement;
    if (!element) return;
    element.showModal();
    cancelButton.current?.focus();
    return () => {
      element.close();
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, []);
  return (
    <dialog ref={dialog} className="confirmation" aria-labelledby="pause-title"
      aria-describedby="pause-description" onCancel={event => { event.preventDefault(); cancel(); }}>
      <div className="confirmation-heading">
        <span className="pause-symbol" aria-hidden="true"><i/><i/></span>
        <h2 id="pause-title">Pausar Broker</h2>
      </div>
      <p id="pause-description">Se detendrá la agenda de todas las empresas de tu cuenta.</p>
      <p className="confirmation-warning">Las órdenes ya enviadas a IOL podrían seguir activas. Pausar Broker no las cancela.</p>
      <div className="confirmation-actions">
        <button ref={cancelButton} type="button" onClick={cancel}>Cancelar</button>
        <button type="button" className="confirm-pause" disabled={busy} onClick={confirmPause}>Confirmar pausa</button>
      </div>
    </dialog>
  );
}
function RandomDialog({last, cancel, go, busy}: {last: string; cancel: () => void; go: () => void; busy: boolean}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { const box = dialog.current; box?.showModal(); return () => box?.close(); }, []);
  return <dialog ref={dialog} className="confirmation" aria-labelledby="random-title" aria-describedby="random-text" onCancel={(e) => { e.preventDefault(); cancel(); }}>
    <div className="confirmation-heading"><h2 id="random-title">Se terminaron los días reales</h2></div>
    <p id="random-text">{last ? "El último fue el " + weekDay(last.slice(0, 10)) + ". " : ""}Podés seguir con precios al azar, con el mismo saldo y las mismas acciones. Lo que ganes desde ahí se muestra aparte.</p>
    <div className="confirmation-actions">
      <button type="button" autoFocus onClick={cancel}>Cancelar</button>
      <button type="button" className="btn-primary" disabled={busy} onClick={go}>Seguir al azar</button>
    </div>
  </dialog>;
}
function SimulationClock({ simulation }: {simulation: Status["simulation"]}) {
  const [epoch, setEpoch] = useState(simulation?.virtualEpoch ?? 0);
  useEffect(() => {
    if (!simulation) return;
    const base = simulation.virtualEpoch;
    const start = performance.now();
    const at = new Date(base * 1000);
    // El servidor fija el reloj y su día. La animación local nunca cambia la agenda.
    setEpoch(base);
    if (simulation.stopped) return;
    const interval = window.setInterval(() => {
      const elapsed = (performance.now() - start) / 1000 * (simulation.speed || 1);  // decisión 122
      const parts = new Intl.DateTimeFormat("es-AR", {timeZone:"America/Argentina/Buenos_Aires",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}).format(at).split(":").map(Number);
      const now = parts[0]*3600+parts[1]*60+parts[2];
      // decisión 157: si es un solo día, se detiene a las 18:10
      const soloHoy = simulation.oneDay || !!simulation.replay && !simulation.randomFrom;  // decisión 173: con días reales, el servidor pasa al siguiente grabado
      const tope = soloHoy ? 65400 : 66600;
      // decisión 131: a las 18:30 el servidor pasa al día hábil siguiente; en pausa el reloj queda detenido
      // decisión 162: con IA y el reloj acelerado, espera en el corte que se está preparando
      const espera = simulation.waitAt ? Math.max(0, simulation.waitAt - base) : Infinity;
      setEpoch(base + (simulation.stopped ? 0 : Math.min(espera, elapsed, soloHoy ? Math.max(0, tope - now) : (now < tope ? tope - 1 : 86399) - now)));
    }, 250);
    return () => clearInterval(interval);
  }, [simulation?.runId, simulation?.virtualEpoch, simulation?.speed, simulation?.stopped, simulation?.oneDay, simulation?.replay, simulation?.randomFrom, simulation?.waitAt]);
  return <span className="sim-clock" aria-label="Hora simulada">{simulation ? weekDay(new Date(epoch * 1000).toLocaleDateString("en-CA", {timeZone:"America/Argentina/Buenos_Aires"})) + " · " + new Date(epoch * 1000).toLocaleTimeString("es-AR", {timeZone:"America/Argentina/Buenos_Aires",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}) : "—:—:—"}</span>;
}
type RecordedDay = {day: string; symbols: string[]; coverage: number};
// decisión 173: los días reales que se pueden simular, del más nuevo al más viejo. Se piden al abrir «Hora simulada»
function useRecordedDays(context: string|undefined, open: boolean) {
  const [days, setDays] = useState<RecordedDay[]>(), [note, setNote] = useState(""), [reading, setReading] = useState(false);
  const load = () => api<RecordedDay[]>("simulation/days", undefined, context).then(setDays);
  useEffect(() => { if (open && context) { setNote(""); load().catch(() => setNote("No se pudieron leer los días grabados.")); } }, [open, context]);
  /** Trae el día de un archivo de «Descargar jornada». Devuelve la fecha si se puede simular. */
  async function bring(file: File): Promise<string> {
    setReading(true); setNote("");
    try {
      const x = await file.text().then(JSON.parse).catch(() => { throw Error("No se pudo leer el archivo."); });
      const got = await api<{day:string; symbols:string[]; others:string[]}>("simulation/days", {formato:x?.formato || "", fuente:x?.fuente || "", dia:x?.dia || "", precios:x?.precios || []}, context);
      await load();
      setNote(!got.symbols.length ? "Se guardó el "+weekDay(got.day)+", pero tu simulación no sigue esas empresas ("+got.others.join(", ")+"). Agregalas en Empresas para poder elegirlo."
        : "Se agregó el "+weekDay(got.day)+"."+(got.others.length ? " Tu simulación no sigue "+got.others.join(", ")+"." : ""));
      return got.symbols.length ? got.day : "";
    } catch (e) { setNote((e as Error).message); return ""; }
    finally { setReading(false); }
  }
  return {days, note, reading, bring, quiet: () => setNote("")};
}
// decisión 209: qué precios recorre la simulación nueva: todos los días reales, los que siguen a una fecha, o ninguno
type Source = "todos" | "fecha" | "azar";
type Ending = "fin" | "azar" | "dia";  // decisión 210: parar después del último día, seguir al azar o parar cada día
function PriceField({recorded, source, setSource, day, setDay, repeat, setRepeat, repeatable, busy}: {recorded: ReturnType<typeof useRecordedDays>; source: Source; setSource: (x:Source)=>void; day: string; setDay: (x:string)=>void; repeat: boolean; setRepeat: (x:boolean)=>void; repeatable: boolean; busy: boolean}) {
  const days = recorded.days, none = !!days && !days.length;
  const list = days?.map(d=>d.day) || [], at = list.indexOf(day);  // del más nuevo al más viejo
  const choose = (x: string) => { recorded.quiet(); setDay(x); };
  return <>
    <label className="clock-field wide"><span>Precios</span><select value={source === "azar" && repeat ? "repetir" : source} onChange={e=>{const x=e.target.value; recorded.quiet(); setRepeat(x==="repetir"); setSource(x==="repetir"?"azar":x as Source);}} disabled={busy || !days}>
      <option value="todos" disabled={none}>Todos los días reales</option><option value="fecha" disabled={none}>Reales desde una fecha</option><option value="azar">Al azar</option>{repeatable && <option value="repetir">Al azar, repetir los mismos</option>}</select></label>
    {source === "fecha" && <div className="clock-field from-day"><label htmlFor="start-day">Desde</label><div className="day-step">
      <button type="button" aria-label="Día real anterior" title="Día real anterior" disabled={busy || at < 0 || at >= list.length - 1} onClick={()=>choose(list[at + 1])}>◀</button>
      <DayCalendar id="start-day" days={list} selectedDay={day} label={day ? weekDay(day)+"/"+day.slice(0,4) : "—"} purpose="Elegir desde qué día simular" available="con precios reales" selectDay={choose} disabled={busy}/>
      <button type="button" aria-label="Día real siguiente" title="Día real siguiente" disabled={busy || at <= 0} onClick={()=>choose(list[at - 1])}>▶</button></div></div>}
  </>;
}
function BringDay({recorded, busy, done}: {recorded: ReturnType<typeof useRecordedDays>; busy: boolean; done: (day: string) => void}) {
  const file = useRef<HTMLInputElement>(null);
  return <><button type="button" className="clock-file" disabled={busy || recorded.reading} aria-label="Traer un día de un archivo" title="Traer un día grabado en otra PC: elegí el archivo que baja «Descargar jornada» en Real" onClick={()=>file.current?.click()}>
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M8 2v7.5M4.8 6.5 8 9.7l3.2-3.2M2.5 11v2.5h11V11" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/></svg></button>
    <input ref={file} type="file" accept=".json,application/json" hidden onChange={e=>{const f=e.target.files?.[0]; e.target.value=""; if(f) void recorded.bring(f).then(d=>{if(d) done(d);});}}/></>;
}
/** En una frase, lo que va a hacer la simulación nueva. */
function planText(days: RecordedDay[]|undefined, source: Source, day: string, ending: Ending) {
  if (!days) return "Buscando los días reales…";
  if (source === "azar") return (days.length ? "" : "Todavía no hay días reales de tus empresas. ") + "Precios inventados" + (ending === "dia" ? ": para al final de cada día y seguís con «Reanudar»." : ", hasta que la pares.");
  const count = days.findIndex(d=>d.day===day) + 1, last = days[0].day;
  return (count === 1 ? "Recorre el " + weekDay(last) : "Recorre " + (source === "todos" ? "los " : "") + count + " días reales, del " + shortDay(day) + " al " + shortDay(last) + ",")
    + (ending === "azar" ? " y después sigue al azar, sin pedirte nada, hasta que la pares." : ending === "dia" ? " y para al final de cada uno: seguís con «Reanudar»." : " y para.");
}
function PendingCut({status}: {status:Status}) {
  const clock = pendingCutClock(status);
  return clock ? <span className="pending-cut"><Spinner label={"Preparando el corte de las "+clock+"…"}/></span> : null;
}
// Estado de la línea de tiempo en un punto, como el del grafo de noticias (decisión 94)
function agendaIndicator(steps: AgendaStep[], status: Status, real: boolean): {cls:string; text:string} {
  const errors = steps.filter(s=>s.status==="error").length, warnings = steps.filter(s=>s.status==="warning").length;
  const last = [...steps].filter(s=>s.status!=="pending").sort((a,b)=>(b.actual||b.planned).localeCompare(a.actual||a.planned))[0];
  const lastText = last ? " Último: "+last.label+" · "+(last.actual||last.planned)+"." : "";
  if (errors) return {cls:"error", text:errors+(errors===1?" problema":" problemas")+" en la jornada."+lastText};
  if (warnings) return {cls:"incident", text:warnings+(warnings===1?" aviso":" avisos")+" en la jornada."+lastText};
  const preparing = !real && pendingCutClock(status);
  if (preparing || steps.some(s=>s.status==="running")) return {cls:"working", text:(preparing?"Preparando el corte de las "+preparing+".":"Trabajando.")+lastText};
  if (!last || (!real && status.paused)) return {cls:"", text:(last ? "En pausa." : "Sin eventos todavía.")+lastText};
  return {cls:"connected", text:"Todo en orden."+lastText};
}
function pendingCutClock(status: Status): string | null {
  // El motor arma cada corte (con IA puede tardar): mientras tanto, un aviso discreto.
  if (!status.simulation || status.paused) return null;
  const parts = new Intl.DateTimeFormat("en-CA",{timeZone:"America/Argentina/Buenos_Aires",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date(status.simulation.virtualEpoch*1000));
  const get = (t:string) => parts.find(p=>p.type===t)?.value || "";
  const minutes = Number(get("hour"))*60 + Number(get("minute"));
  if (minutes < 630 || minutes >= 1080) return null;
  const every = status.cutMinutes || 10, floor = 630 + Math.floor((minutes - 630) / every) * every;  // decisión 185: desde la apertura
  const clock = String(Math.floor(floor/60)).padStart(2,"0")+":"+String(floor%60).padStart(2,"0");
  const stamp = get("year")+"-"+get("month")+"-"+get("day")+" "+clock;
  if (status.stamps.some(t => t >= stamp)) return null;
  return clock;
}
function Agenda({ steps, real, busy, calibrate, updateGraphs }: {steps: AgendaStep[]; real:boolean; busy:boolean; calibrate:()=>void; updateGraphs:()=>void}) {
  const [selected, select] = useState<string>();
  const current = steps.find(s => s.key === selected);
  return <section className="day-agenda" aria-label="Línea de tiempo de la jornada">
    <div className="agenda-title"><h3>Línea de tiempo de la jornada</h3><span className="sub">{real ? "Precios de IOL · Broker no envía órdenes" : "Rueda ficticia · Noticias reales"}</span></div>
    <ol className="agenda-track">{steps.map((step, index) => <li key={step.key} className={step.status === "ok" && steps[index + 1]?.status === "ok" ? "linked-complete" : ""}>
      <button type="button" className={"agenda-step " + step.status} aria-expanded={selected === step.key}
        aria-label={step.label + " · " + ({ok:"Completado",warning:"Con incidencias",error:"Error",pending:"Pendiente",running:"En curso"}[step.status])}
        onClick={() => select(selected === step.key ? undefined : step.key)}>
        <span className="agenda-dot" aria-hidden="true">{step.status === "ok" ? "✓" : step.status === "warning" || step.status === "error" ? "!" : step.status === "running" ? "…" : "○"}</span>
        <span className="agenda-label">{step.label}</span>
        <small>{step.note || (step.key === "open" ? step.planned : step.actual || step.planned)}</small>
      </button>
      {step.action && <button type="button" className="agenda-now" disabled={busy} title={step.detail} onClick={step.key==="company_graphs"?updateGraphs:calibrate}>{step.key==="company_graphs"?"Actualizar todo":"Hacer ahora"}</button>}
    </li>)}</ol>
    {current && <p className="agenda-detail" role="status"><b>{current.label}:</b> {current.key === "open" && !real && current.status === "ok" ? "Apertura de referencia de la rueda simulada; no implica haber recibido datos de IOL." : current.detail} Horario previsto: {current.planned}.{current.actual && " Registrado: " + current.actual + "."}{current.next && " Próximo: " + current.next + "."}</p>}
  </section>;
}
function RealClock({epoch}:{epoch:number}) {
  const [now, setNow] = useState(epoch*1000);
  useEffect(() => {const start=performance.now();setNow(epoch*1000);const id=setInterval(()=>setNow(epoch*1000+performance.now()-start),1000);return()=>clearInterval(id);}, [epoch]);
  return <span className="toolbar-clock">{new Date(now).toLocaleTimeString("es-AR", {timeZone:"America/Argentina/Buenos_Aires",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"})} ART</span>;
}
type AIConnection = {id:string; name:string; ending:string; revision:number; provider:string; model:string; status:string; detail:string; retry_at:number};
type AIProviders = Record<string,{label:string}>;
type AIForm = {id?:string;name:string;revision:number;provider:string;model:string;key:string};
type AIModel = {id:string;label:string};
// decisión 303: las conexiones se usan para interpretación, no para adquisición de noticias
function ConnectionsManager({context, refresh}:{context:string;refresh:()=>Promise<void>}) {
  const [rows,setRows] = useState<AIConnection[]>([]);
  const [providers,setProviders] = useState<AIProviders>({});
  const [form,setForm] = useState<AIForm>();
  const [models,setModels] = useState<AIModel[]>([]);
  const [newKey,setNewKey] = useState(false);
  const [remove,setRemove] = useState<string>();
  const [busy,setBusy] = useState(false);
  const [searching,setSearching] = useState(false);
  const [message,setMessage] = useState("");
  const [loaded,setLoaded] = useState(false);
  const live = useRef(true);
  async function load() {
    try {
      const data=await api<{connections:AIConnection[];providers:AIProviders}>("news/connections",undefined,context);
      if(!live.current)return;
      setRows(data.connections);setProviders(data.providers);setLoaded(true);
      if(!data.connections.length)setForm({name:"",provider:Object.keys(data.providers)[0],model:"",key:"",revision:0});
    } catch {if(live.current)setMessage("No se pudo obtener la configuración.");}
  }
  useEffect(()=>{live.current=true;void load();return()=>{live.current=false;};},[context]);
  // decisión 251: al cambiar una clave ya cargada, la lista de modelos se pide sola con esa clave; no hay que volver a escribirla
  function edit(row:AIConnection) {
    const data={id:row.id,name:row.name,revision:row.revision,provider:row.provider,model:row.model,key:""};
    setNewKey(false);setForm(data);void searchModels(data);
  }
  async function searchModels(form:AIForm) {
    const own=rows.find(r=>r.id===form.id), current=!form.key&&own?.provider===form.provider?own.model:"";
    setSearching(true);setMessage("");setModels([]);
    try {
      const data=await api<{models:AIModel[]}>("news/models",{provider:form.provider,key:form.key||null,id:form.id},context);
      if(!live.current)return;
      setModels(data.models);
      setForm(f=>f&&{...f,model:f.model===current||data.models.some(m=>m.id===f.model)?f.model:""});
      if(!data.models.length)setMessage("El proveedor no devolvió modelos de texto disponibles.");
    } catch (error) {setMessage(error instanceof Error && !/^\d+$/.test(error.message) && error.message !== "Failed to fetch" ? error.message : "No se pudo conectar con Broker para consultar los modelos.");}
    finally {setSearching(false);}
  }
  async function save(data:AIForm) {
    setBusy(true);setMessage("");
    try {await api("news/connections",data,context);setForm(undefined);setModels([]);await load();await refresh();}
    catch (error) {setMessage(error instanceof Error && !/^\d+$/.test(error.message) ? error.message : "No se pudo guardar la configuración.");}
    finally {setBusy(false);}
  }
  async function erase(row:AIConnection) {
    setBusy(true);setMessage("");
    try {await api("news/connections/delete",{id:row.id,revision:row.revision},context);setRemove(undefined);setForm(undefined);setModels([]);await load();await refresh();}
    catch {setMessage("No se pudo eliminar la conexión.");}
    finally {setBusy(false);}
  }
  const statuses:Record<string,string>={pending:"Pendiente de primera consulta",ok:"Disponible",quota:"Cuota agotada / límite",credentials:"Credencial inválida",network:"Sin conexión",model:"Modelo no disponible para esta clave",error:"Error"};
  // decisión 107: con varias claves, la que está en espera dice hasta cuándo
  const statusText=(row:AIConnection)=>row.retry_at*1000>Date.now()&&(row.status==="quota"||row.status==="credentials")
    ?(row.status==="quota"?"Sin cuota":"Clave rechazada")+" · se vuelve a usar a las "+new Date(row.retry_at*1000).toLocaleTimeString("es-AR",{timeZone:"America/Argentina/Buenos_Aires",hour:"2-digit",minute:"2-digit",hour12:false})
    :statuses[row.status]||row.status;
  const saved=rows.find(r=>r.id===form?.id);
  const locked=busy||searching;
  const keepsKey=!!form&&!!saved&&saved.provider===form.provider&&!newKey;
  const ending=(row:AIConnection)=>row.ending?"termina en …"+row.ending:"";
  const needsCatalog=!!form&&!keepsKey;
  return <section className="ai-manager" aria-label="Configuración de IA">
    {!form&&message&&<p role="alert" className="warn">{message}</p>}
    {!loaded&&<Spinner label="Cargando configuración…"/>}
    {loaded&&!rows.length&&!form&&<button type="button" onClick={()=>setForm({name:"",provider:Object.keys(providers)[0],model:"",key:"",revision:0})}>Configurar conexión de IA</button>}
    {!form&&rows.map((row,i)=><article className="ai-connection" key={row.id}>
      <div className="ai-connection-info"><b>{rows.length>1?"Clave "+(i+1)+" · ":""}{row.name||"Sin nombre"}</b><small>{[providers[row.provider]?.label||row.provider,row.model,ending(row)].filter(Boolean).join(" · ")}</small><small className={"ai-connection-status "+row.status}>{statusText(row)}</small>{row.status!=="ok"&&row.status!=="pending"&&row.detail&&<small>{row.detail}</small>}</div>
      <div className="ai-connection-actions"><button disabled={locked} type="button" onClick={()=>edit(row)}>Cambiar</button><button disabled={locked} type="button" className="ai-danger" onClick={()=>setRemove(row.id)}>Eliminar</button></div>
      {remove===row.id&&<div className="ai-delete" role="alert"><span>¿Eliminar esta clave?</span><button type="button" onClick={()=>setRemove(undefined)}>Cancelar</button><button type="button" className="ai-danger" disabled={locked} onClick={()=>void erase(row)}>Confirmar</button></div>}
    </article>)}
    {loaded&&rows.length>0&&!form&&<div className="ai-add"><button type="button" disabled={locked} onClick={()=>{setModels([]);setMessage("");setNewKey(false);setForm({name:"",provider:rows[0].provider,model:"",key:"",revision:0});}}>+ Agregar otra clave</button>
      <span className="sub">Se usan en orden. Si una se queda sin cuota, Broker sigue con la siguiente.</span></div>}
    {form&&<form className="ai-form" onSubmit={e=>{e.preventDefault();void save(form);}}>
      <h4>{saved?"Cambiar clave"+(saved.name?" · "+saved.name:""):rows.length?"Agregar otra clave":"Configurar conexión de IA"}</h4>
      <div className="ai-form-grid">
        <label className="ai-key">Nombre<input type="text" disabled={busy} required={!saved} maxLength={60} autoComplete="off" value={form.name} placeholder="Por ejemplo, el proyecto de Google" onChange={e=>{const name=e.target.value;setForm(f=>f&&{...f,name});}}/></label>
        <label>Proveedor<select value={form.provider} disabled={locked} onChange={e=>{const provider=e.target.value,next={...form,provider,model:saved?.provider===provider?saved.model:"",key:""};setModels([]);setMessage("");setNewKey(false);setForm(next);if(saved?.provider===provider)void searchModels(next);}}>{Object.entries(providers).map(([id,p])=><option key={id} value={id}>{p.label}</option>)}</select></label>
        {keepsKey&&saved?<div className="ai-saved-key"><span>API key</span><div><span>Guardada{saved.ending?" · "+ending(saved):""}</span><button type="button" disabled={locked} onClick={()=>{setNewKey(true);setModels([]);setMessage("");setForm({...form,model:""});}}>Reemplazar</button></div></div>
        :<label>API key<input type="password" disabled={locked} required autoComplete="new-password" value={form.key} placeholder="Ingresá la clave del proveedor" onChange={e=>{setModels([]);setMessage("");setForm({...form,key:e.target.value,model:""});}}/>{saved?.provider===form.provider&&<button type="button" className="ai-keep" disabled={locked} onClick={()=>{const next={...form,key:"",model:saved.model};setNewKey(false);setForm(next);void searchModels(next);}}>Conservar la clave guardada</button>}</label>}
      </div>
      <div className="ai-model-field">
        <label>Modelo<select required disabled={locked||(!models.length&&!form.model)} value={form.model} onChange={e=>setForm({...form,model:e.target.value})}>
          <option value="">Elegí un modelo</option>
          {form.model&&!models.some(m=>m.id===form.model)&&<option value={form.model}>{form.model} (guardado)</option>}
          {models.map(m=><option value={m.id} key={m.id}>{m.label===m.id?m.id:m.label+" · "+m.id}</option>)}
        </select></label>
        <button type="button" disabled={locked||(!form.key.trim()&&!keepsKey)} onClick={()=>void searchModels(form)}>{searching?"Buscando…":models.length?"Actualizar modelos":"Buscar modelos"}</button>
      </div>
      {message&&<p role="alert" className="ai-error">{message}</p>}
      <p className="sub">La clave se guarda cifrada. Una clave de otro proyecto de Google trae su propia cuota.</p>
      <div className="ai-form-actions"><button type="button" disabled={locked} onClick={()=>{setForm(undefined);setModels([]);setMessage("");}}>Cancelar</button><button className="ai-primary" disabled={locked||!form.model||(needsCatalog&&!models.some(m=>m.id===form.model))} type="submit">{busy?"Guardando…":"Guardar"}</button></div>
    </form>}
  </section>;
}
function newsIndicator(news:NewsState): {cls:string; text:string} {
  const activity = news.activity;
  if(!news.configured) return {cls:"", text:"Fuentes de noticias sin configurar."};
  if(activity) return {cls:activity.status==="running"?"working":activity.status==="warning"?"incident":activity.status==="ok"?"connected":"", text:activity.detail};
  return {cls:"", text:news.detail};
}
const newsKinds: Record<string, {label:string; className:string}> = {
  empresa:{label:"Empresa",className:"empresa"},
  noticia:{label:"Artículo / noticia",className:"noticia"},
  afirmacion:{label:"Afirmación previa",className:"afirmacion"},
  acontecimiento:{label:"Acontecimiento candidato",className:"acontecimiento"},
  sector:{label:"Sector",className:"sector"},
  contexto:{label:"Contexto / otros",className:"contexto"},
};
function newsKind(kind:string, role?:string) {
  return newsKinds[role==="legacy_claim"?"afirmacion":kind] || newsKinds.contexto;
}
const artDate = (ms:number) => new Date(ms).toLocaleString("es-AR",{timeZone:"America/Argentina/Buenos_Aires",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});
const scheduleDate = (ms:number, schedule:NewsSchedule) => artDate(ms)+(schedule.clock==="simulation"?" (hora simulada)":" ART");
function FlowDetails({flow, news, bar=true}: {flow:"historical"|"incremental"; news:NewsState; bar?:boolean}) {
  const r=news.research?.flows[flow];
  if(!r) return null;
  return <details>
    <summary>{flow==="historical"?"Carga histórica":"Actualización incremental"}: {r.planned ? r.completed+" de "+r.planned+" tareas" : (flow==="incremental"&&news.schedule?.nextExecution ? "próxima actualización "+scheduleDate(news.schedule.nextExecution,news.schedule) : "aún sin tareas")}</summary>
    {bar && r.planned>0 && <progress aria-label="Tareas completadas" max={r.planned} value={r.completed}/>}
    <p className="sub">Avance de tareas registradas; no acredita cobertura total del universo. {r.lastSuccessfulAt ? "Última cobertura exitosa: "+artDate(r.lastSuccessfulAt)+" ART." : "Sin cobertura exitosa todavía."}{r.failed ? " Fallidas: "+r.failed+"." : ""}</p>
    <ul className="news-scopes">{(news.research!.scopes||[]).filter(sc=>sc.flow===flow).map(sc=><li key={sc.scopeKind+sc.scopeKey}>{sc.scopeKey}: {sc.completed} de {sc.planned}{sc.latestCoveredEnd ? " · cubierto hasta "+artDate(sc.latestCoveredEnd)+" ART" : " · sin cobertura"}</li>)}</ul>
    <ul>{r.missing.map((m,i)=><li key={i}>{m.scopeKind}: {m.scopeKey} · {new Date(m.start).toISOString()} – {new Date(m.end).toISOString()} · {m.status}</li>)}</ul>
  </details>;
}

function StartupNotice({startup, news, context, refresh}: {startup:NewsStartup; news:NewsState; context:string; refresh:()=>Promise<void>}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (startup.status === "complete") return null;
  const scopes = [...new Set(startup.missing.map(m=>m.scopeKey))];
  const gaps = Object.values(startup.missing.reduce<Record<string,{start:number;end:number;keys:string[]}>>((acc,m)=>{
    const k=m.start+"-"+m.end; (acc[k]??={start:m.start,end:m.end,keys:[]}).keys.push(m.scopeKey); return acc;},{}));
  async function answer(decision:"continue"|"stop") {
    setBusy(true); setError("");
    try {
      await api("news/startup", {decision, missing:startup.missing}, context);
      await refresh();
    } catch { setError("La brecha cambió o no se pudo registrar. Revisá el aviso y respondé de nuevo."); await refresh(); }
    finally { setBusy(false); }
  }
  const hist = news.research?.flows.historical;
  const loading = !startup.limitedSources && !!news.configured && !!hist && hist.planned>hist.completed;
  const title = startup.authorized ? "Jornada "+startup.sessionDay+": se opera con noticias incompletas"
    : news.activity?.status==="running" ? "Se están obteniendo las noticias del día anterior" : "Faltan las noticias del día anterior";
  return <div className={"news-startup "+(startup.authorized?"accepted":"")} role="alert">
    <b>{title}</b>
    <p>{startup.authorized
      ? "Sin cobertura verificada en "+scopes.length+" instrumento(s): "+(scopes.join(", ")||"universo desconocido")+". La respuesta vale solo para esta jornada y este faltante; se revalida si se recupera la cobertura."
      : loading
        ? "La investigación automática tiene pendientes las noticias de "+scopes.length+" instrumento(s): "+scopes.join(", ")+". Mientras no terminen, Broker no opera. Cuando terminen, se habilita solo."
        : "Sin cobertura verificada en "+scopes.length+" instrumento(s): "+(scopes.join(", ")||"universo desconocido")+". Broker no opera mientras falten. La actualización automática se realiza según el horario configurado."}</p>
    <ul>{gaps.map((g,i)=><li key={i}>{artDate(g.start)} – {artDate(g.end)} ART · {g.keys.join(", ")}</li>)}</ul>
    {startup.limitedSources && <p className="sub">Las APIs gratuitas aportan las notas que devuelven, pero no certifican un día completo ni pueden completar un histórico inaccesible. Las consultas continúan independientemente de esta confirmación.</p>}
    {!startup.limitedSources && hist?.planned ? <>
      <progress aria-label="Avance de la carga histórica" max={hist.planned} value={hist.completed}/>
      <FlowDetails flow="historical" news={news} bar={false}/>
    </> : null}
    {startup.manualPaused && <small>Broker sigue en pausa manual; esta respuesta no la levanta.</small>}
    {!startup.authorized && startup.policy==="esperar" && <small>Según tus Parámetros, Broker espera cobertura verificada sin preguntar. Si la fuente no puede acreditarla, podés revisar esa política en Parámetros › Noticias.</small>}
    {!startup.authorized && startup.policy!=="esperar" && <>
      <p>{loading ? "¿Esperás a que termine o operás con las noticias que ya hay? Operar igual vale solo para hoy y para este faltante." : "¿Querés operar esta jornada con las noticias disponibles? Vale solo para hoy y para este faltante."}</p>
      <div className="news-startup-actions">
        <button type="button" className="btn-primary" disabled={busy} onClick={()=>void answer("continue")}>Operar con las noticias disponibles</button>
        <button type="button" className="btn-ghost" disabled={busy} onClick={()=>void answer("stop")}>{loading ? "Esperar a que termine" : "No operar por ahora"}</button>
      </div>
    </>}
    {startup.policy!=="esperar" && !startup.authorized && <small>Para no tener que responder cada jornada, elegí qué hacer siempre en Parámetros › Noticias.</small>}
    {startup.decision==="stop" && !startup.authorized && <small>{loading ? "Elegiste esperar: Broker no opera hasta que termine la carga." : "Elegiste no operar: Broker queda sin operar mientras falte la cobertura."}</small>}
    {error && <small className="warning">{error}</small>}
  </div>;
}

function ScheduleInfo({schedule}: {schedule:NewsSchedule}) {
  // La frecuencia se edita en Parámetros › Noticias (decisión 81); acá solo se informa.
  return <dl className="facts">
    <dt>Reloj de ejecución</dt><dd>{schedule.clock==="simulation"?"Hora simulada":"Hora real ART"}</dd>
    <dt>Frecuencia</dt><dd>cada {schedule.incrementalMinutes} min, todos los días ({schedule.agendaWindow})</dd>
    <dt>Próxima actualización</dt><dd>{schedule.nextExecution ? scheduleDate(schedule.nextExecution,schedule) : "Sin próxima actualización en este momento"}</dd>
    {schedule.reason && <><dt>Nota</dt><dd className="sub">{schedule.reason}</dd></>}
  </dl>;
}

const LOSS_KEY = "nivel4.perdida_maxima_lote_pct";  // decisión 301: vacío es «sin límite»
const RISE_KEY = "nivel4.suba_maxima_compra_pct";  // decisión 298: vacío también es «sin límite»
type SettingValue = number|boolean|string|number[]|null;
type SettingItem = {key:string;label:string;unit:string;type:string;scope?:"sistema"|"usuario";value:SettingValue;default:SettingValue;help:string;confirmed?:boolean;effective?:number;reason?:string|null;locked?:string};
// decisión 103 (revisada): la pantalla no marca valores «estimados»; solo avisa si un parámetro quedó vacío.
function Spinner({label}: {label?:string}) {
  return <span className="spinner-wrap" role="status"><span className="spinner" aria-hidden="true"/>{label && <span>{label}</span>}</span>;
}
function SettingRow({item, admin: puede, context, onSaved, bare=false, decide=5}: {item:SettingItem; decide?:number; admin:boolean; context:string; onSaved:(items:SettingItem[])=>void; bare?:boolean}) {
  const admin = puede && !item.locked;  // decisión 285: la frecuencia de una estrategia que es solo para simular no se cambia
  // decisión 101: los importes se guardan en centavos pero se muestran y se cargan en pesos
  const pesos = item.unit.startsWith("centavos");
  const unit = pesos ? item.unit.replace(/^centavos/, "pesos") : item.unit;
  const list = item.type.startsWith("intlist:"), minutes = item.type.startsWith("minutos:");
  const show = (v:SettingItem["value"]) => v===null ? "" : Array.isArray(v) ? v.join(", ") : typeof v==="boolean" ? (v?"si":"no") : pesos && typeof v==="number" ? String(v/100).replace(".",",") : String(v);
  const [text, setText] = useState(show(item.value));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(()=>setText(show(item.value)),[item.value]);
  const textual = item.type==="url" || item.type==="model" || item.type==="time" || item.type.startsWith("choice:");
  const parsed = (): SettingValue|undefined => {
    if (list) { const parts = text.split(/[,;\s]+/).filter(Boolean).map(Number); return parts.length && parts.every(n=>Number.isInteger(n)&&n>0) ? [...new Set(parts)].sort((x,y)=>x-y) : undefined; }
    if (item.type==="bool") return text==="si" ? true : text==="no" ? false : undefined;
    if (text.trim()==="") return item.type==="time" ? undefined : null;
    if (textual) return text.trim();
    const n = Number(text.replace(/\./g, pesos ? "" : ".").replace(",","."));
    return !Number.isFinite(n) ? undefined : pesos ? Math.round(n*100) : n;
  };
  const value = parsed();
  const same = JSON.stringify(value) === JSON.stringify(item.value);
  async function save() {
    setBusy(true); setError("");
    try { const d = await api<{items:SettingItem[]}>("settings", {key:item.key, value}, context); onSaved(d.items); }
    catch { setError("No se pudo guardar: revisá el valor."); }
    finally { setBusy(false); }
  }
  const control = item.type==="bool"
    ? <select value={text} disabled={!admin} onChange={e=>setText(e.target.value)}><option value="si">Sí</option><option value="no">No</option></select>
    : item.type.startsWith("choice:")
    ? <select id={"set-"+item.key} value={text} disabled={!admin} onChange={e=>setText(e.target.value)}>{item.type.slice(7).split("|").map(o=><option key={o} value={o}>{ETIQUETA_OPCION[o] ?? o}</option>)}</select>
    : minutes
    ? <select id={"set-"+item.key} value={text} disabled={!admin} onChange={e=>setText(e.target.value)}>{item.type.slice(8).split("|").map(o=><option key={o} value={o}>{minutesText(Number(o))}</option>)}</select>
    : <input id={"set-"+item.key} type={item.type==="time"?"time":"text"} className={textual||list?"wide":""} value={text} inputMode={textual||list ? "text" : "decimal"} disabled={!admin} placeholder={item.key===LOSS_KEY||item.key===RISE_KEY?"Sin límite":"sin definir"} onChange={e=>setText(e.target.value)}/>;
  const help = item.help.replace(/\s*\bESTIMADO\b[^.]*\.\s*/g, " ").trim();
  const Tag = bare ? "div" : "li";
  return <Tag className={bare ? "setting-line" : "setting-card"} style={item.key===WAIT_KEY ? {gridColumn:"1 / -1"} : undefined}>
    <div className="setting-head">
      <label htmlFor={"set-"+item.key}>{item.label}</label>
      {item.value===null && <span className="pill bad">{item.key===LOSS_KEY||item.key===RISE_KEY?"Sin límite":"Sin definir"}</span>}
    </div>
    <div className="setting-control">
      <span className="input-group">{control}{item.type!=="bool" && !item.type.startsWith("choice:") && !minutes && <span className="input-unit">{unit}</span>}</span>
      {admin && <button type="button" className="btn-primary" disabled={busy||value===undefined||same} onClick={()=>void save()}>{busy ? <Spinner/> : "Guardar"}</button>}
    </div>
    <small className="setting-help">{(h=>h.charAt(0).toUpperCase()+h.slice(1))(help.replace(/^ESTIMADO\s*(\((decisión \d+)\))?[.,:]?\s*/,"").replace(/\s*\(decisi[oó]n(es)? [\d y,]+\)/g,""))}</small>
    {error && <small className="warning">{error}</small>}
    {item.locked && <small className="setting-help">{item.locked}</small>}
    {item.reason && <small className="warning">Ahora va cada {minutesText(item.effective!)}. {item.reason}</small>}
    {item.key==="nivel4.frecuencia_visual_cortes_min" ? <VisualFrequencyExample every={Number(text)} decide={decide}/> : minutes ? <FrequencyExample every={Number(text)} options={item.type.slice(8).split("|").map(Number)} context={context}/> : <SettingExample item={item}/>}
  </Tag>;
}
// decisión 265: la cambia sola la estrategia; la tarjeta siempre muestra la que rige
const DECIDE_KEY = "nivel4.frecuencia_cortes_min";
const minutesText = (n:number) => n===1 ? "1 minuto" : n+" minutos";
// decisión 185: cuánto tarda cada motor en un corte con las empresas de la cuenta, y desde qué frecuencia entra. Sigue al valor
// que se está eligiendo, aunque todavía no se haya guardado. Los segundos por empresa vienen de `backend/ritmo.py`
const HOLGURA = .75;  // un corte puede demorar más que lo medido: tiene que entrar en tres cuartos del tiempo
const duration = (s:number) => s < 1 ? "menos de 1 segundo" : s < 60 ? Math.round(s)+" segundos" : s < 3600 ? (s/60).toLocaleString("es-AR",{maximumFractionDigits:s<600?1:0})+" minutos" : (s/3600).toLocaleString("es-AR",{maximumFractionDigits:1})+" horas";
function FrequencyExample({every, options, context}: {every:number; options:number[]; context:string}) {
  const [lists, setLists] = useState<Companies[]>();
  useEffect(() => {
    let live = true;
    const load = () => void Promise.all(["", "?mode=simulation"].map(m=>api<Companies>("companies"+m, undefined, context))).then(x=>{ if (live) setLists(x); }).catch(()=>undefined);
    load(); window.addEventListener("broker:settings", load);
    return () => { live = false; window.removeEventListener("broker:settings", load); };
  }, [context]);
  const count = Math.max(1, ...(lists||[]).map(l=>l.items.length)), seconds = lists?.[0].engineSeconds || {};
  return <div className="setting-example frequency-example">
    <p>Cuánto tarda cada motor en analizar {lists ? <><b>tus {count} empresas</b></> : "tus empresas"}, y cada cuánto conviene como mínimo.</p>
    {["mecanico","ollama_express","gemini","ollama"].map(id=>{
      const takes = (seconds[id] || 0) * count, share = takes / (every*60) * 100, late = share > 100;
      const least = options.find(o=>takes <= o*60*HOLGURA);
      return <div key={id} className="example-row">
        <b>{id==="mecanico" ? "Mecánico" : ETIQUETA_OPCION[id]}{lists?.[0].engines.includes(id) && <span className="pill">En uso</span>}</b>
        <div className="example-bar" aria-hidden="true">{!lists ? <span className="none" style={{width:"100%"}}/> : late ? <span className="late" style={{width:"100%"}}>no termina a tiempo: se saltea cortes</span>
          : <><span className="wait" style={{width:Math.max(share,.6)+"%"}}>{share>=14 && "analiza"}</span><span className="free" style={{width:(100-Math.max(share,.6))+"%"}}>{share<=80 && "libre hasta el corte siguiente"}</span></>}</div>
        <span>{!lists ? "…" : least ? <>Mínimo: <b>{minutesText(least)}</b></> : <b>No entra ni en {options[options.length-1]} minutos</b>}<small>{lists ? "tarda "+duration(takes) : "\u00a0"}</small></span>
      </div>;})}
    <small className="example-axis">La barra va de un corte al siguiente: {minutesText(every)}</small>
    <p className="example-end">Ollama y Ollama express se midieron en tu PC personal: en la virtual tardan mucho más. Gemini se midió con 5 empresas y solo compras: con acciones para vender puede tardar el doble. Gemini además tiene un límite de consultas por día, y <b>cuanto más seguido, antes se agota</b>.</p>
  </div>;
}
// Ejemplo dibujado de los otros dos valores de «Ritmo y ejecución» (decisión 169). Medido con el motor en una simulación del 21/12: es fijo, no
// se recalcula con el valor cargado. Cada tramo: ancho en %, clase y texto.
const RHYTHM_TITLE = "Ritmo y ejecución", MONEY_TITLE = "Nivel 4 · Cuidado del dinero", WAIT_KEY = "nivel4.espera_apertura_min";
function VisualFrequencyExample({every, decide}: {every:number; decide:number}) {
  const duration = 30, step = Math.max(5, every || 10), marks = (n:number, tone:string) => <div className="example-bar" style={{position:"relative"}}>
    <span className="none" style={{width:"100%"}}/>
    {Array.from({length:Math.floor(duration/n)+1},(_,i)=><span key={i} className={tone} style={{position:"absolute",left:`calc(${i*n/duration*100}% - 1px)`,width:3,height:"100%"}}/>)}
  </div>;
  return <div className="setting-example">
    <div className="example-row"><b>Operaciones (ejemplo)</b>{marks(decide,"wait")}<span>Cada {decide} min</span></div>
    <div className="example-row"><b>Marcas visibles</b>{marks(step,"got")}<span>Cada {step} min</span></div>
    <small className="example-axis">11:00 ————— 11:15 ————— 11:30</small>
    <p className="example-end">Un grupo reúne todos los análisis de ese intervalo. Tocá la marca y elegí la hora exacta. No cambia cuándo se opera.</p>
  </div>;
}

type Bar = {value:number; name:string; parts:[number,string,string][]; result:ReactNode; detail:string};
const EXAMPLES: Record<string,{intro:ReactNode; bars:Bar[]; axis?:string; end:ReactNode}> = {
  [WAIT_KEY]: {
    intro:<>Ejemplo: qué hace Broker desde que abre el mercado, a las 10:30, con un corte cada 10 minutos.</>,
    bars:[
      {value:0, name:"Sin espera", parts:[[100,"free","puede comprar y vender"]], result:<>Primera decisión <b>10:33</b></>, detail:"45 cortes con decisión"},
      {value:10, name:"10 minutos", parts:[[10,"wait","mira"],[90,"free","puede comprar y vender"]], result:<>Primera decisión <b>10:40</b></>, detail:"44 cortes con decisión"},
      {value:30, name:"30 minutos", parts:[[30,"wait","solo mira"],[70,"free","puede comprar y vender"]], result:<>Primera decisión <b>11:00</b></>, detail:"42 cortes con decisión"},
    ],
    axis:"La barra muestra de 10:30 a 12:10",
    end:<>En esa rueda la primera orden de compra de Edenor salió <b>al mismo precio</b> en los tres casos: solo cambió la hora en que Broker empezó a decidir.</>},
  "nivel4.espera_sin_rueda_min": {
    intro:<>Ejemplo sin ninguna cotización de hoy; IOL sí responde. La rueda debería abrir a las <b>10:30</b>.</>,
    bars:[
      {value:5,name:"5 minutos",parts:[[8.33,"wait",""],[91.67,"none","reposo"]],result:<>Reposo a las <b>10:35</b></>,detail:"esperó 5 min"},
      {value:15,name:"15 minutos",parts:[[25,"wait","espera precios"],[75,"none","reposo"]],result:<>Reposo a las <b>10:45</b></>,detail:"esperó 15 min"},
      {value:30,name:"30 minutos",parts:[[50,"wait","espera precios"],[50,"none","reposo"]],result:<>Reposo a las <b>11:00</b></>,detail:"esperó 30 min"},
    ],
    axis:"10:30 · apertura prevista ————————————————— 11:30",
    end:<>Si llega una cotización de hoy, no se declara sin rueda. No afecta la espera para decidir del Nivel 4. Ejemplo ilustrativo, no una simulación.</>},
  "nivel4.cierre_sin_operaciones_min": {
    intro:<>Ejemplo ilustrativo de una rueda iniciada: las empresas venían operando y desde las <b>16:00</b> siguen llegando cotizaciones, pero sin operaciones nuevas.</>,
    bars:[
      {value:15,name:"15 minutos",parts:[[25,"wait","observa silencio"],[75,"none","cierre anticipado"]],result:<>Cierre detectado <b>16:15</b></>,detail:"si sigue sin operaciones"},
      {value:30,name:"30 minutos",parts:[[50,"wait","observa silencio"],[50,"none","cierre anticipado"]],result:<>Cierre detectado <b>16:30</b></>,detail:"si sigue sin operaciones"},
      {value:60,name:"60 minutos",parts:[[100,"wait","observa silencio hasta 17:00"]],result:<>Cierre detectado <b>17:00</b></>,detail:"si sigue sin operaciones"},
    ],
    axis:"16:00 · última operación ————————————————— 17:00",
    end:<>Necesita cotizaciones durante el intervalo y al menos 5 empresas que antes operaban seguido. <b>Un problema de red no es un cierre.</b> Si vuelven a operar, continúa.</>},
  "simulador.participacion_volumen_pct": {
    intro:<>Ejemplo: Broker pide <b>2.000 acciones de Pampa</b>. A las 16:25 el mercado operó 11.736.</>,
    bars:[
      {value:1, name:"1 %", parts:[[5.85,"got",""],[6.3,"later",""],[87.85,"none","sin conseguir"]], result:<>Consigue <b>243</b> de 2.000</>, detail:"en 2 partes: 117 y 126"},
      {value:10, name:"10 %", parts:[[58.65,"got","16:25 · 1.173"],[41.35,"later","16:30 · 827"]], result:<>Consigue <b>2.000</b> de 2.000</>, detail:"en 2 partes"},
      {value:50, name:"50 %", parts:[[100,"got","16:25 · 2.000"]], result:<>Consigue <b>2.000</b> de 2.000</>, detail:"de una vez"},
    ],
    end:<>En este ejemplo, con una acción los tres valores dieron el mismo resultado. <b>También afecta una sola acción si el volumen es bajo:</b> si se negociaron 4 acciones, el 10 % permite 0 unidades (se redondea hacia abajo).</>},
};
function RetryExample({value}: {value:SettingItem["value"]}) {
  const duration=60;
  const fmt=(minute:number)=>{const total=10*60+45+minute;return Math.floor(total/60)+":"+String(total%60).padStart(2,"0");};
  const choices=[...new Set([5,15,30,...(typeof value==="number"&&value>=1&&value<=120?[value]:[])])].sort((a,b)=>a-b);
  const span=Math.max(duration,...choices);
  return <div className="setting-example">
    <p>Ejemplo ilustrativo: última consulta a IOL a las <b>10:45</b>, sin precios de hoy. Cada marca es una nueva consulta.</p>
    {choices.map(n=><div className="example-row" key={n}><b>{n} min {value===n&&<span className="pill">En uso</span>}</b>
      <div className="example-bar" style={{position:"relative"}} aria-hidden="true"><span className="none" style={{width:"100%"}}>reposo</span>
        {Array.from({length:Math.floor(span/n)},(_,i)=><span key={i} className="got" style={{position:"absolute",left:`calc(${(i+1)*n/span*100}% - 3px)`,width:3,height:"100%"}}/>)}
      </div><span>Primera a las <b>{fmt(n)}</b><small>luego {fmt(n*2)}</small></span></div>)}
    <small className="example-axis">10:45 · última consulta ————————————————— {fmt(span)}</small>
    <p className="example-end">Horarios orientativos dentro de la rueda. Si llega un precio de hoy, vuelve al ritmo habitual. No es la frecuencia del autor.</p>
  </div>;
}
function SettingExample({item}: {item:SettingItem}) {
  if(item.key==="nivel4.reconsulta_sin_rueda_min") return <RetryExample value={item.value}/>;
  const example = EXAMPLES[item.key];
  if (!example) return null;
  return <div className="setting-example">
    <p>{example.intro}</p>
    {example.bars.map(b=><div key={b.value} className="example-row">
      <b>{b.name}{item.value===b.value && <span className="pill">En uso</span>}</b>
      <div className="example-bar" aria-hidden="true">{b.parts.map(([width,tone,text],i)=><span key={i} className={tone} style={{width:width+"%"}}>{text}</span>)}</div>
      <span>{b.result}<small>{b.detail}</small></span>
    </div>)}
    {example.axis && <small className="example-axis">{example.axis}</small>}
    <p className="example-end">{example.end}</p>
  </div>;
}
// Agrupación de los parámetros por tema, en acordeón (pedido del titular, decisión 80)
const AI_TITLE = "Motor de interpretación";
const TECH_TITLE = "Técnicas del nivel 1";
const COMPANIES_TITLE = "Empresas en seguimiento";
// decisión 113: una tarjeta por técnica, con todos sus parámetros adentro
const TECHNIQUES: Record<string, {name:string; what:string; note?:string; sharedWith?:string[]}> = {
  medias_moviles: {name:"Medias móviles", what:"Promedio de los cierres diarios"},
  tendencia: {name:"Tendencia", what:"Máximos y mínimos que suben, bajan o van de lado", sharedWith:["soporte_resistencia", "rsi"], note:"La tolerancia para dar una tendencia por rota se toma de Soportes y resistencias."},
  rsi: {name:"RSI", what:"Fuerza relativa de las subas frente a las bajas", note:"Para ver si el precio y el índice se contradicen, la ventana se toma de Tendencia."},
  macd: {name:"MACD", what:"Distancia entre una media rápida y una lenta"},
  confirmacion_volumen: {name:"Confirmación por volumen", what:"Si el volumen acompaña el movimiento del precio"},
  soporte_resistencia: {name:"Soportes y resistencias", what:"Precios donde la acción frenó varias veces", note:"La ventana de máximos y mínimos se toma de la técnica Tendencia."},
  patrones_precio: {name:"Patrones de precio", what:"Doble techo, doble piso y hombro-cabeza-hombro", note:"La ventana se toma de Tendencia, la tolerancia de Soportes y resistencias, y el volumen habitual de Confirmación por volumen."},
  vwap: {name:"VWAP", what:"Precio medio del día según el volumen: arriba mandan los compradores", note:"No tiene parámetros."},
  soporte_resistencia_dia: {name:"Soportes y resistencias del día", what:"Precios donde la acción frenó varias veces en la rueda", note:"La ventana de máximos y mínimos se toma de la técnica Tendencia."},
  medias_intradia: {name:"Medias del día", what:"Promedios sobre el gráfico de 5 minutos"},
  cierre_anterior: {name:"Cierre anterior", what:"El precio con el que terminó el día previo", note:"No tiene parámetros."},
  rango_apertura: {name:"Ruptura de apertura", what:"Cuando el precio supera el máximo de los primeros minutos"},
  patron_abcd: {name:"Patrón ABCD", what:"Sube, retrocede sin perder el piso y vuelve a subir"},
  accion_en_juego: {name:"Acción en juego", what:"Si ese día se mueve más que lo habitual"},
  caida_dia: {name:"Caída en el día", what:"Cerró ayer en su precio más bajo y hoy cae más"},
  media_tendencia: {name:"Promedio largo", what:"Si la acción viene subiendo a largo plazo"},
  tendencia_semanal: {name:"Tendencia semanal", what:"Si los picos y los valles de cada semana suben"},
  retroceso: {name:"Retroceso de la suba", what:"Cuánto devolvió la acción de su última suba, y dónde va el stop"},
  ruptura_semanas: {name:"Ruptura de cuatro semanas", what:"Si ayer cerró por encima del máximo de las cuatro semanas anteriores"},
  media_salida: {name:"Promedio corto de salida", what:"Si la acción ya rebotó"},
  marea: {name:"Dirección de la hora", what:"Si el gráfico de una hora sube o baja"},
  estocastico: {name:"Estocástico", what:"Si la acción cayó o subió de más en el gráfico de 10 minutos"},
  elder_ray: {name:"Elder-Ray", what:"Potencia compradora y vendedora respecto a la EMA"},
  williams_r: {name:"Williams %R", what:"Posición del cierre en el rango reciente"},
  indice_fuerza: {name:"Índice de Fuerza", what:"Movimiento de precio ponderado por volumen confiable"},
  barra_previa: {name:"Última barra", what:"De dónde salen el precio de compra y el stop"},
  canal: {name:"Canal", what:"Entre qué precios se movió casi siempre"},
};
// decisión 127: primero las técnicas de la estrategia vigente; las de las demás quedan plegadas
function TechniqueCards({items, context, onSaved, active}: {items:SettingItem[]; context:string; onSaved:(items:SettingItem[])=>void; active?:string[]}) {
  // también las técnicas sin parámetros propios (decisión 117), para que su tarjeta diga de dónde los toma
  const ids = [...new Set([...items.map(i=>i.key.split(".")[1]), ...Object.keys(TECHNIQUES).filter(k=>TECHNIQUES[k].note)])];
  const cards = (list:string[]) => <ul className="card-grid">{list.map(id=><li key={id} className="setting-card technique-card">
    <div className="setting-head"><b>{TECHNIQUES[id]?.name ?? id}</b><small>{TECHNIQUES[id]?.what}</small>{TECHNIQUES[id]?.note && <small className="technique-note">↳ {TECHNIQUES[id].note}</small>}</div>
    {items.filter(i=>i.key.split(".")[1]===id).map(i=><SettingRow key={i.key} item={i} admin={true} context={context} onSaved={onSaved} bare/>)}
  </li>)}</ul>;
  const own = ids.filter(id=>!active||active.includes(id)||(TECHNIQUES[id]?.sharedWith||[]).some(x=>active.includes(x))), rest = ids.filter(id=>!own.includes(id));
  return <>{cards(own)}{rest.length>0 && <details className="other-techniques"><summary>Técnicas de otras estrategias ({rest.length})</summary>{cards(rest)}</details>}</>;
}
const SETTING_GROUPS: {title:string; hint:string; match:(k:string)=>boolean; personal?:boolean}[] = [
  {title:"Mi sesión", hint:"Cuánto tiempo permanece abierto tu acceso a Broker (desarrollo local)", match:k=>k==="acceso.duracion_sesion_horas"},
  // decisión 240: los límites que valen para todos los autores, juntos. La clave guardada de cada uno no cambia
  {title:MONEY_TITLE, hint:"Tus límites, por encima de cualquier autor: cuánto comprar, cuánto ganar, cuánto perder, las comisiones de IOL y desde cuándo operar", match:k=>k.startsWith("nivel3.cantidad")||k===RISE_KEY||k.startsWith("nivel3.ganancia")||k===LOSS_KEY||k.startsWith("nivel3.comision")||k===WAIT_KEY, personal:true},
  {title:"Mi simulación", hint:"Con qué saldo arranca cada rueda ficticia", match:k=>k.startsWith("simulador.capital")},
  {title:COMPANIES_TITLE, hint:"Tu lista de empresas: si suma tus favoritos de IOL y cuántas puede tener", match:k=>k==="iol.empresas_maximo", personal:true},
  {title:RHYTHM_TITLE, hint:"Nivel 5 · Cada cuánto opera el autor, marcas del gráfico y cuidados de la rueda", match:k=>k.startsWith("nivel4.")||k.startsWith("simulador.participacion")},
  {title:"Noticias", hint:"Noticias del día anterior, búsqueda de novedades y fuentes gratuitas", match:k=>k.startsWith("noticias.")},
  {title:"Roberto IA", hint:"Cuánto tiene que caer una acción para comprar y en qué parte de la semana", match:k=>k.startsWith("roberto.")},
  {title:TECH_TITLE, hint:"Cada técnica de análisis con sus parámetros", match:k=>k.startsWith("tecnica.")},
  {title:AI_TITLE, hint:"Motor de los niveles 2 y 3 y conexión de IA (Gemini) que usan también las noticias", match:k=>k.startsWith("nivel2.")||k.startsWith("nivel3.proponente")||k.startsWith("ollama.")},
];
// decisión 93: en el grupo de IA solo se ve la configuración del motor elegido (Ollama o Gemini)
function aiVisible(items:SettingItem[]) {
  const motors = items.filter(i=>i.key==="nivel2.interprete"||i.key==="nivel3.proponente").map(i=>String(i.value));
  const ollama = motors.includes("ollama") || motors.includes("ollama_express"), gemini = motors.includes("gemini");
  const levels = (m:string) => ["nivel 2","nivel 3"].filter((_,k)=>motors[k]===m).join(" y ");
  return {motors, ollama, gemini, levels, shown: items.filter(i=>!i.key.startsWith("ollama.") || ollama)};
}
// decisión 166: seguir los favoritos de IOL (146) es configuración del dueño, no algo de la lista
function FavoritesCard({context}: {context:string}) {
  const [list, setList] = useState<Companies>(), [busy, setBusy] = useState(false), [error, setError] = useState("");
  const load = () => api<Companies>("companies", undefined, context).then(setList).catch(()=>setError("No se pudo leer la opción."));
  useEffect(()=>{void load();},[context]);
  async function change(active:boolean) {
    setBusy(true); setError("");
    try { setList(await api<Companies>("companies/favorites", {active}, context)); }
    catch (e) { await load(); setError((e as Error).message); }
    finally { setBusy(false); window.dispatchEvent(new Event("broker:settings")); }
  }
  return <li className="setting-card">
    <div className="setting-head"><label htmlFor="set-favoritos">Seguir mis favoritos de IOL</label></div>
    <div className="setting-control"><label className="setting-check"><input id="set-favoritos" type="checkbox" checked={!!list?.favorites} disabled={!list||busy} onChange={e=>void change(e.target.checked)}/>{busy ? "Leyendo tus favoritos…" : list?.favorites ? "Activado" : "Desactivado"}</label></div>
    <small className="setting-help">Suma a la lista de Real las acciones y CEDEARs de tus favoritos de IOL. Una archivada no vuelve sola, y quitar un favorito en IOL no la archiva acá.</small>
    {(error||list?.notice) && <small className="warn">{error||list?.notice}</small>}
  </li>;
}
// decisión 255: la clave de GNews se carga como las de Gemini: nombre, guardada cifrada y solo se ve cómo termina
function FreeNewsKey({context}: {context:string}) {
  const [saved, setSaved] = useState<{name:string;ending:string}|null>(), [form, setForm] = useState<{name:string;key:string}>();
  const [newKey, setNewKey] = useState(false), [remove, setRemove] = useState(false), [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const load = () => api<{key:{name:string;ending:string}|null}>("news/free-key", undefined, context).then(d=>setSaved(d.key)).catch(()=>setMessage("No se pudo leer la clave de GNews."));
  useEffect(()=>{void load();},[context]);
  const problem = (e:unknown, text:string) => setMessage(e instanceof Error && !/^\d+$/.test(e.message) && e.message !== "Failed to fetch" ? e.message : text);
  async function save(data:{name:string;key:string}) {
    setBusy(true); setMessage("");
    try { const r = await api<{notice:string}>("news/free-key", {name:data.name, key:data.key||null}, context); setForm(undefined); setMessage(r.notice); await load(); }
    catch (e) { problem(e, "No se pudo guardar la clave."); }
    finally { setBusy(false); }
  }
  async function erase() {
    setBusy(true); setMessage("");
    try { await api("news/free-key/delete", {}, context); setRemove(false); await load(); }
    catch (e) { problem(e, "No se pudo eliminar la clave."); }
    finally { setBusy(false); }
  }
  const ending = saved?.ending ? " · termina en …"+saved.ending : "", keeps = !!saved && !newKey;
  return <section aria-label="Fuentes gratuitas de noticias">
    <div className="engine-box"><b>Fuentes gratuitas de noticias</b><span>GNews a las 8:00 (una ronda diaria), Ámbito a las 8:15 y Yahoo a las 8:30. Ámbito y Yahoo consultan novedades según ritmo y horario configurados, sin clave. Estas fuentes alimentan el grafo sin usar Gemini. Sus notas crudas todavía no influyen en las compras ni en las ventas.</span></div>
    <div className="engine-connection"><section className="ai-manager" aria-label="Clave de GNews">
      {!form && message && <p role="alert" className="warn">{message}</p>}
      {saved===undefined && !message && <Spinner label="Cargando configuración…"/>}
      {saved && !form && <article className="ai-connection">
        <div className="ai-connection-info"><b>{saved.name}</b><small>GNews{ending}</small></div>
        <div className="ai-connection-actions"><button type="button" disabled={busy} onClick={()=>{setMessage("");setNewKey(false);setForm({name:saved.name,key:""});}}>Cambiar</button><button type="button" className="ai-danger" disabled={busy} onClick={()=>setRemove(true)}>Eliminar</button></div>
        {remove && <div className="ai-delete" role="alert"><span>¿Eliminar esta clave?</span><button type="button" onClick={()=>setRemove(false)}>Cancelar</button><button type="button" className="ai-danger" disabled={busy} onClick={()=>void erase()}>Confirmar</button></div>}
      </article>}
      {saved===null && !form && <button type="button" onClick={()=>{setMessage("");setNewKey(true);setForm({name:"",key:""});}}>Cargar la clave de GNews</button>}
      {form && <form className="ai-form" onSubmit={e=>{e.preventDefault();void save(form);}}>
        <h4>{saved?"Cambiar clave · "+saved.name:"Cargar la clave de GNews"}</h4>
        <div className="ai-form-grid">
          <label>Nombre<input type="text" required maxLength={60} autoComplete="off" disabled={busy} value={form.name} placeholder="Por ejemplo, GNews gratis" onChange={e=>setForm({...form,name:e.target.value})}/></label>
          {keeps ? <div className="ai-saved-key"><span>API key</span><div><span>Guardada{ending}</span><button type="button" disabled={busy} onClick={()=>setNewKey(true)}>Reemplazar</button></div></div>
          : <label>API key<input type="password" required autoComplete="new-password" disabled={busy} value={form.key} placeholder="Pegá la clave de GNews" onChange={e=>setForm({...form,key:e.target.value})}/>{saved && <button type="button" className="ai-keep" disabled={busy} onClick={()=>{setNewKey(false);setForm({...form,key:""});}}>Conservar la clave guardada</button>}</label>}
        </div>
        {message && <p role="alert" className="ai-error">{message}</p>}
        <p className="sub">La clave se guarda cifrada y se comprueba al guardarla. Es gratis en gnews.io, para uso personal.</p>
        <div className="ai-form-actions"><button type="button" disabled={busy} onClick={()=>{setForm(undefined);setMessage("");}}>Cancelar</button><button className="ai-primary" type="submit" disabled={busy}>{busy?"Guardando…":"Guardar"}</button></div>
      </form>}
    </section></div>
  </section>;
}
function SettingGroup({title, hint, items: all, context, onSaved, open, owner=false, connection, techniques}: {title:string; hint:string; items:SettingItem[]; context:string; onSaved:(items:SettingItem[])=>void; open:boolean; owner?:boolean; connection?:()=>Promise<void>; techniques?:string[]}) {
  const ai = title === AI_TITLE ? aiVisible(all) : null;
  const items = ai ? ai.shown : all;
  const missing = items.filter(i=>i.value===null && i.key!==LOSS_KEY && i.key!==RISE_KEY).length;
  return <details className={"accordion"+(owner?" owner":"")} open={open}>
    <summary>
      <span className="accordion-title"><b>{title}</b><small>{hint}</small></span>
      <span className="accordion-badges">
        {missing>0 && <span className="pill bad">{missing} sin definir</span>}
        {ai ? <><span className="pill">Nivel 2: {ETIQUETA_OPCION[ai.motors[0]] ?? ai.motors[0]}</span><span className="pill">Nivel 3: {ETIQUETA_OPCION[ai.motors[1]] ?? ai.motors[1]}</span></>
          : <span className="pill">{items.length + (title===COMPANIES_TITLE?1:0)}</span>}
      </span>
    </summary>
    {ai ? <>
      <ul className="card-grid">{items.filter(i=>!i.key.startsWith("ollama.")).map(i=><SettingRow key={i.key} item={i} admin={true} context={context} onSaved={onSaved}/>)}</ul>
      {ai.ollama && <div className="engine-box"><b>{["ollama", "ollama_express"].filter(m=>ai.motors.includes(m)).map(m=>ETIQUETA_OPCION[m] + " · " + ai.levels(m)).join(" — ")}</b><span>Modelo local en esta PC o en la VM.</span></div>}
      {ai.ollama && <ul className="card-grid">{items.filter(i=>i.key.startsWith("ollama.")).map(i=><SettingRow key={i.key} item={i} admin={true} context={context} onSaved={onSaved}/>)}</ul>}
      {connection && <div className="engine-box"><b>Conexión de IA para interpretación{ai.gemini?" · Gemini en "+ai.levels("gemini"):""}</b><span>Clave y modelo del dueño. Las fuentes de noticias no utilizan esta conexión.</span></div>}
      {connection && <div className="engine-connection"><ConnectionsManager context={context} refresh={connection}/></div>}
    </> : title === TECH_TITLE ? <TechniqueCards items={items} context={context} onSaved={onSaved} active={techniques}/>
    : <ul className={"card-grid"+(title===RHYTHM_TITLE?" wide":"")}>{items.map(i=><SettingRow key={i.key} item={i} decide={items.find(x=>x.key===DECIDE_KEY)?.effective} admin={true} context={context} onSaved={onSaved}/>)}{title===COMPANIES_TITLE && <FavoritesCard context={context}/>}</ul>}
    {title==="Noticias" && owner && <FreeNewsKey context={context}/>}
    {title===RHYTHM_TITLE && <small className="example-source">El ejemplo de volumen se midió en una simulación con precios inventados y un corte cada 10 minutos. Los ejemplos de apertura, reconsulta y cierre son ilustrativos.</small>}
    {title===MONEY_TITLE && items.some(i=>i.key===WAIT_KEY) && <small className="example-source">Las comisiones y la espera valen para todas las cuentas; los demás límites son solo de la tuya. El ejemplo de la espera se midió en una simulación, con precios inventados y un corte cada 10 minutos.</small>}
  </details>;
}
function SettingsPanel({context, refresh, focusAI=false, focusIol=false}: {context:string; refresh:()=>Promise<void>; focusAI?:boolean; focusIol?:boolean}) {
  const [data, setData] = useState<{items:SettingItem[];admin:boolean}>();
  const [error, setError] = useState("");
  const [strategy, setStrategy] = useState<StrategyState>();
  const [iol, setIol] = useState<IolState>();
  const loadIol = () => api<IolState>("iol", undefined, context).then(setIol).catch(()=>setError("No se pudo leer la conexión con IOL."));
  useEffect(()=>{void loadIol();},[context]);
  const loadStrategy = () => api<StrategyState>("strategies", undefined, context).then(setStrategy).catch(()=>setError("No se pudo leer la estrategia vigente."));
  useEffect(()=>{void loadStrategy();},[context]);
  const loadSettings = () => api<{items:SettingItem[];admin:boolean}>("settings", undefined, context).then(setData).catch(()=>setError("No se pudieron leer los parámetros."));
  useEffect(()=>{void loadSettings();},[context]);
  if (!data || !strategy) return error ? <p className="warning">{error}</p> : <Spinner label="Cargando parámetros…"/>;
  const inUse = strategy.available.find(x=>x.id===strategy.active.id);
  const onSaved = (items:SettingItem[]) => { setData({...data, items}); void loadStrategy(); window.dispatchEvent(new Event("broker:settings")); };
  const groups = (scope:"usuario"|"sistema") => {
    // un tema nunca se parte en dos (decisión 167): para el dueño, todo lo de noticias va en el sistema; los demás solo tienen su preferencia
    const mine = (i:SettingItem) => (i.scope==="usuario" && !(data.admin && i.key.startsWith("noticias."))) || SETTING_GROUPS.some(g=>g.personal&&g.match(i.key));
    const items = data.items.filter(i=>!i.key.startsWith("grafico.")&&mine(i)===(scope==="usuario"));
    const used = new Set<string>();
    const out = SETTING_GROUPS.map(g=>{const list=items.filter(i=>!used.has(i.key)&&g.match(i.key)); list.forEach(i=>used.add(i.key)); return {...g, items:list};}).filter(g=>g.items.length||(scope==="usuario"&&g.title===COMPANIES_TITLE)); // sus favoritos los elige cada cuenta
    const rest = items.filter(i=>!used.has(i.key));
    return rest.length ? [...out, {title:"Otros", hint:"Parámetros sin tema asignado", match:()=>true, items:rest}] : out;
  };
  return <div className="settings-panel" aria-label="Parámetros de funcionamiento">
    <IolCard context={context} refresh={refresh} open={focusIol} data={iol} setData={setIol}/>
    <details className="accordion">
      <summary>
        <span className="accordion-title"><b>Estrategia y plazo</b><small>Con las reglas de qué autor opera Broker y para qué plazo</small></span>
        <span className="accordion-badges"><span className="pill">{inUse?.autor || strategy.active.id}</span><span className="pill">{inUse?.plazos.find(p=>p.id===strategy.active.horizon)?.nombre || strategy.active.horizon}</span></span>
      </summary>
      <StrategyPanel data={strategy} context={context} onChange={async()=>{await loadStrategy(); await loadSettings(); await refresh();}}/>
    </details>
    {/* decisión 167: primero lo personal y después lo del sistema; solo el color los distingue */}
    {groups("usuario").map(g=><SettingGroup key={g.title} {...g} context={context} onSaved={onSaved} open={false}/>)}
    {data.admin && <CompanyGraphSources context={context} api={api}/>}
    {data.admin && groups("sistema").map(g=><SettingGroup key={g.title} {...g} context={context} onSaved={onSaved} open={focusAI&&g.title===AI_TITLE} owner connection={g.title===AI_TITLE?refresh:undefined} techniques={inUse?.tecnicas}/>)}
  </div>;
}

type StrategyTerm = {id:string;nombre:string;recomendado:boolean;motivo:string|null;disponible:boolean};
type StrategyInfo = {id:string;nombre:string|null;autor:string|null;version:string|null;estado:string|null;plazos:StrategyTerm[];tecnicas:string[];frecuencias?:{decidir_min:number|null;barras_min?:number|null;motivo?:string|null}|null};
type StrategyState = {
  available: StrategyInfo[];
  active: {id:string;version:string|null;horizon:string;since:number|null;default:boolean;decide:number;real:string};
  history: {id:number;strategy_id:string;version:string|null;horizon:string;start_at:number;end_at:number|null}[];
};
// decisión 127: la estrategia y el plazo se eligen juntos, dentro de Parámetros
function StrategyPanel({data, context, onChange}: {data:StrategyState; context:string; onChange:()=>Promise<void>}) {
  const [choice, setChoice] = useState(data.active.id);
  const [horizon, setHorizon] = useState(data.active.horizon);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const info = (id:string) => data.available.find(x=>x.id===id);
  const name = (id:string) => (info(id)?.autor || id) + (info(id)?.nombre ? " · " + info(id)?.nombre : "");
  const term = (id:string, h:string) => info(id)?.plazos.find(p=>p.id===h);
  const terms = info(choice)?.plazos || [];
  const chosen = term(choice, horizon);
  function pick(id:string) {
    setChoice(id);
    const free = info(id)?.plazos.filter(p=>p.disponible) || [];
    if (!free.some(p=>p.id===horizon)) setHorizon(free[0]?.id || "");
  }
  async function activate() {
    setBusy(true); setError("");
    try { await api("strategies/activate", {id:choice, horizon}, context); await onChange(); }
    catch (e) { setError(String((e as Error).message)==="409" ? "Esa estrategia ya está vigente." : "No se cambió: sigue la anterior. Volvé a intentar en un momento."); }
    finally { setBusy(false); }
  }
  const same = choice===data.active.id && horizon===data.active.horizon && !data.active.default;
  return <div className="strategy-panel" aria-label="Estrategia vigente">
    <div className="card-grid two">
      <section className="card">
        <div className="card-kicker">Estrategia vigente <span className="pill ok">En uso</span></div>
        <h4>{info(data.active.id)?.autor || data.active.id}</h4>
        <dl className="facts">
          <dt>Estrategia</dt><dd>{info(data.active.id)?.nombre || "s/d"}</dd>
          <dt>Plazo</dt><dd>{term(data.active.id, data.active.horizon)?.nombre || data.active.horizon}</dd>
          {data.active.real!==data.active.id && <><dt>Dónde</dt><dd>Solo en Simulación. En Real sigue {info(data.active.real)?.autor || data.active.real}</dd></>}
          <dt>Desde</dt><dd>{data.active.since ? artDate(data.active.since)+" ART" : "Por defecto (todavía no se eligió)"}</dd>
          <dt>Frecuencia</dt><dd title={info(data.active.id)?.frecuencias?.motivo || undefined}>{"Decide cada "+minutesText(data.active.decide)+". Mira órdenes y stops con cada precio"+(info(data.active.id)?.frecuencias?.barras_min ? ". Entra mirando barras de "+minutesText(info(data.active.id)!.frecuencias!.barras_min!) : "")}</dd>
        </dl>
      </section>
      <section className="card">
        <div className="card-kicker">Cambiar estrategia</div>
        <div className="strategy-form">
          <label>Autor <select value={choice} onChange={e=>pick(e.target.value)}>
            {data.available.map(x=><option key={x.id} value={x.id}>{name(x.id)}</option>)}
          </select></label>
          <label>Plazo <select value={horizon} onChange={e=>setHorizon(e.target.value)}>
            {terms.map(p=><option key={p.id} value={p.id} disabled={!p.disponible}>{p.nombre}{p.recomendado?" · recomendado":""}{p.disponible?"":" (versión 2)"}</option>)}
          </select></label>
          <small className="strategy-why">{chosen?.motivo}</small>
          <button type="button" className="btn-primary" disabled={busy||same||!chosen?.disponible} onClick={()=>void activate()}>{busy ? <Spinner/> : "Usar esta estrategia"}</button>
        </div>
        {error && <small className="warning">{error}</small>}
      </section>
    </div>
    {data.history.length>0 && <details className="card strategy-history">
      <summary>Historial</summary>
      <table className="mini-table"><thead><tr><th>Estrategia</th><th>Plazo</th><th>Desde</th><th>Hasta</th></tr></thead>
        <tbody>{data.history.map(h=><tr key={h.id}><td>{name(h.strategy_id)}</td><td>{term(h.strategy_id,h.horizon)?.nombre || h.horizon}</td><td>{artDate(h.start_at)}</td><td>{h.end_at ? artDate(h.end_at) : <span className="pill ok">Vigente</span>}</td></tr>)}</tbody></table>
    </details>}
  </div>;
}

// decisión 186: noticias pedidas a mano a cualquier IA, sin usar las claves de Broker
type ExternalResult = {ok:boolean; saved:boolean; problem?:string; fix?:string|null; summary?:{ai:string; news:number; new:number; sources:number; checked:number; companies:{symbol:string;news:number}[]; without:string[]; incremental:{covered:number;missing:string[];period:boolean}|null; items:{title:string;links:{url:string;linkCheck:string}[]}[]; dropped:string[]}};
function ExternalNews({context, refresh}: {context:string; refresh:()=>Promise<void>}) {
  const [companies, setCompanies] = useState<string[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [days, setDays] = useState(7);
  const [since, setSince] = useState<string|null>(null);  // decisión 272: desde cuándo falta la actualización incremental
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<""|"check"|"save">("");
  const [copied, setCopied] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<ExternalResult>();
  const file = useRef<HTMLInputElement>(null);
  useEffect(()=>{
    let live = true;
    api<{companies:string[];pendingSince:string|null}>("news/external",undefined,context).then(d=>{if(live){setCompanies(d.companies);setChosen(d.companies);setSince(d.pendingSince);if(d.pendingSince)setDays(0);}}).catch(()=>{if(live)setError("No se pudo preparar el pedido. Volvé a abrir esta sección.");});
    return ()=>{live=false;};
  },[context]);
  useEffect(()=>{ if(!copied)return; const t=setTimeout(()=>setCopied(""),2500); return ()=>clearTimeout(t); },[copied]);
  const change = (value:string) => { setText(value); setResult(undefined); setError(""); };
  async function copy() {
    setError("");
    try {
      const q = new URLSearchParams({days:String(days), symbols:chosen.length===companies.length?"":chosen.join(",")});
      await toClipboard((await api<{text:string}>("news/external?"+q, undefined, context)).text);
      setCopied("ask");
    } catch { setError("No se pudo copiar el pedido."); }
  }
  async function send(save:boolean) {
    setBusy(save?"save":"check"); setError("");
    try {
      const r = await api<ExternalResult>("news/external", {text, save}, context);
      setResult(r);
      if (r.saved) {
        setText("");
        await refresh();
        void api<{pendingSince:string|null}>("news/external",undefined,context).then(d=>setSince(d.pendingSince)).catch(()=>{});
      }
    } catch { setError("No se pudo revisar la respuesta. Volvé a intentar."); }
    finally { setBusy(""); }
  }
  const s = result?.summary, inc = s?.incremental, plural = (n:number, one:string, many:string) => n+" "+(n===1?one:many);
  return <div className="external-news">
    <section>
      <h4>1. Copiá el pedido y pegalo en una IA con búsqueda web</h4>
      <div className="external-row">
        <label>Noticias <select value={days} onChange={e=>setDays(Number(e.target.value))}>{since && <option value={0}>desde el {since.slice(8,10)}/{since.slice(5,7)} (lo pendiente)</option>}{[3,7,30].map(d=><option key={d} value={d}>de los últimos {d} días</option>)}</select></label>
        <button type="button" className="btn-primary" disabled={!chosen.length} onClick={()=>void copy()}>{copied==="ask"?"Copiado":"Copiar pedido"}</button>
      </div>
      <div className="external-companies" role="group" aria-label="Empresas del pedido">{companies.map(x=><button key={x} type="button" aria-pressed={chosen.includes(x)} onClick={()=>setChosen(chosen.includes(x)?chosen.filter(y=>y!==x):companies.filter(y=>y===x||chosen.includes(y)))}>{x}</button>)}</div>
      <small className="sub">Si la respuesta sale cortada, pedí menos empresas por vez.</small>
    </section>
    <section>
      <h4>2. Pegá acá la respuesta</h4>
      <textarea aria-label="Respuesta de la IA" rows={6} spellCheck={false} value={text} disabled={!!busy} placeholder="{ … }" onChange={e=>change(e.target.value)}/>
      <div className="external-row">
        <button type="button" className="btn-ghost" disabled={!!busy} onClick={()=>file.current?.click()}>Elegir archivo</button>
        <input ref={file} type="file" accept=".json,.txt,application/json,text/plain" hidden onChange={e=>{const f=e.target.files?.[0]; e.target.value=""; if(f) void f.text().then(change);}}/>
        <button type="button" className={result?.ok&&!result.saved?"btn-ghost":"btn-primary"} disabled={!!busy||!text.trim()} onClick={()=>void send(false)}>{busy==="check"?<Spinner label="Abriendo los enlaces…"/>:"Revisar"}</button>
      </div>
    </section>
    {error && <p className="external-result bad" role="alert">{error}</p>}
    {result && !result.ok && <div className="external-result bad" role="alert"><p>{result.problem}</p>
      {result.fix && <button type="button" className="btn-ghost" onClick={()=>void toClipboard(result.fix!).then(()=>setCopied("fix"),()=>setError("No se pudo copiar."))}>{copied==="fix"?"Copiado":"Copiar corrección para la IA"}</button>}</div>}
    {result?.ok && s && <div className={"external-result "+(s.checked<s.sources||s.dropped.length||inc?.missing.length?"warn":"ok")} role="status">
      <b>{s.news===0 ? (result.saved?"Listo: la búsqueda quedó registrada, sin novedades.":"La IA buscó y no encontró novedades.") : result.saved&&s.new===0 ? "Listo: estas noticias ya estaban cargadas." : result.saved ? "Listo: se "+(s.new===1?"cargó 1 noticia nueva":"cargaron "+s.new+" noticias nuevas")+"." : plural(s.news,"noticia","noticias")+" para cargar"+(s.new<s.news?" ("+plural(s.new,"nueva","nuevas")+")":"")}</b>
      {inc && (inc.missing.length>0 || inc.covered>0) && <span>{!inc.missing.length ? (result.saved?"Actualización incremental cumplida.":"Al cargar, la actualización incremental queda cumplida.") : !inc.period ? "No cuenta para la actualización incremental: la respuesta no dice qué período buscó. Copiá de nuevo el pedido." : "En la actualización incremental "+(result.saved?"todavía falta ":"va a faltar ")+inc.missing.join(", ")+". Pedí esas empresas con el período «lo pendiente»."}</span>}
      <span>{[s.companies.map(x=>x.symbol+": "+x.news).join(" · ") || (s.news ? "Ninguna toca directamente a tus empresas." : ""), s.without.length ? "Sin noticias: "+s.without.join(", ") : ""].filter(Boolean).join(" · ")}</span>
      {s.sources>0 && <span>{s.checked===s.sources ? "Broker abrió "+plural(s.sources,"enlace","enlaces")+" y todos coinciden con la noticia." : "Enlaces comprobados: "+s.checked+" de "+s.sources+". A los demás Broker no pudo entrar o no encontró ahí la noticia"+(result.saved?".":": abrilos desde «Ver las noticias» antes de cargar.")}</span>}
      {s.items.length>0 && <details><summary>Ver las noticias</summary><ul>{s.items.map((x,i)=><li key={i}>{x.title} {x.links.map((l,j)=><a key={j} href={l.url} target="_blank" rel="noreferrer">{l.linkCheck==="ok"?"nota":"nota sin comprobar"} </a>)}</li>)}</ul></details>}
      {s.dropped.length>0 && <details><summary>{plural(s.dropped.length,"descarte","descartes")}</summary><ul>{s.dropped.map((t,i)=><li key={i}>{t}</li>)}</ul></details>}
      {!result.saved && <div className="external-row">
        <button type="button" className="btn-primary" disabled={!!busy} onClick={()=>void send(true)}>{busy==="save"?<Spinner label="Cargando…"/>:"Cargar en Broker"}</button>
        {result.fix && <button type="button" className="btn-ghost" onClick={()=>void toClipboard(result.fix!).then(()=>setCopied("fix"),()=>setError("No se pudo copiar."))}>{copied==="fix"?"Copiado":"Copiar corrección para la IA"}</button>}
      </div>}
    </div>}
  </div>;
}

// decisión 257: mismos valores que backend/news_topics.py
const NEWS_TOPICS: Record<string,string> = {directivos:"Directivos", justicia:"Justicia o delito", dividendo:"Dividendo o recompra", opinion:"Opinión o recomendación", resultados:"Balance y resultados", regulacion:"Gobierno y regulación", servicio:"Fallas, paros y accidentes", negocio:"Inversiones, acuerdos y productos", mercado:"Movimiento de la acción", sin_clasificar:"Sin clasificar"};
function NewsPanel({status, refresh, openSettings}: {status:Status; refresh:()=>Promise<void>; openSettings:()=>void}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [copied, setCopied] = useState<"Copiando…"|"Copiado"|"No se pudo copiar">();
  useEffect(()=>{ if(!copied || copied==="Copiando…")return; const t=setTimeout(()=>setCopied(undefined),2500); return ()=>clearTimeout(t); },[copied]);
  const [selected, select] = useState<string>();
  const [external, setExternal] = useState(false);
  const [companyGraph, setCompanyGraph] = useState<{target:NewsGraphTarget;mode:"real"|"simulation"}>();
  const [graphFilter, setGraphFilter] = useState<"all"|"neighbors"|"isolated"|"events">("all");
  const g = status.news.graph;
  const quality = status.news.quality;
  const eventStats = g?.eventConsolidation;
  const eventScope = new Set((g?.nodes||[]).flatMap(n=>n.eventGroup ? [n.id,...n.eventGroup.members,...n.eventGroup.referencedEntities]:[]));
  // Los IDs estables permiten conservar la selección al llegar una noticia.
  useEffect(()=>{if(selected && !g?.nodes.some(n=>n.id===selected)){select(undefined);setGraphFilter("all");}},[g?.generatedAt,selected,g?.nodes]);
  useEffect(()=>setCompanyGraph(undefined),[status.mode]);
  const node = g?.nodes.find(n => n.id === selected);
  const related = g?.edges.filter(e=>e.from===node?.id||e.to===node?.id) || [];
  const neighbors = new Set(related.map(e=>e.from===node?.id?e.to:e.from));
  const running = busy || status.news.status === "running";
  const manualPending = !!status.news.acquisition?.manual;
  const acq = status.news.acquisition;
  const isolated = new Set(quality?.isolatedNodes||[]);
  const visibleNodes = (g?.nodes||[]).filter(n=>graphFilter==="isolated" ? isolated.has(n.id)
    : graphFilter==="neighbors" && node ? n.id===node.id||neighbors.has(n.id) : graphFilter==="events" ? eventScope.has(n.id) : true);
  const graphTarget = node?.companyGraph;
  const targetMode = graphTarget && (status.mode in graphTarget.modes ? status.mode
    : "real" in graphTarget.modes ? "real" : "simulation");
  async function submit() {
    setBusy(true); setMessage("");
    try {
      await api("news/refresh", {}, status.accountContext);
      await refresh();
      setMessage("Actualización solicitada. Se usarán las fuentes gratuitas disponibles; se respetan las consultas recientes y sus límites.");
    } catch { setMessage("No se confirmó la operación. Revisá la configuración y el registro."); }
    finally { setBusy(false); }
  }
  async function copyGraph() {
    setCopied("Copiando…");
    try {
      await toClipboard(await (await newsExport(status.accountContext)).text());
      setCopied("Copiado");
    } catch { setCopied("No se pudo copiar"); }
  }
  async function download() {
    setMessage("");
    try {
      const url = URL.createObjectURL(await newsExport(status.accountContext));
      const a = document.createElement("a");
      a.href = url; a.download = "grafo-noticias-"+new Date().toISOString().slice(0,16).replace(/[:T]/g,"")+".json";
      document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    } catch { setMessage("No se pudo descargar el grafo."); }
  }
  const toggleNode=(id:string)=>select(current=>current===id?undefined:id);
  const [query, setQuery] = useState("");
  const clusters = eventStats ? ["empresa","acontecimiento","noticia","sector","afirmacion","contexto"] : ["empresa","noticia","sector","contexto"];
  const centers = eventStats ? [{x:180,y:175},{x:550,y:175},{x:920,y:175},{x:180,y:530},{x:550,y:530},{x:920,y:530}]
    : [{x:225,y:175},{x:675,y:175},{x:225,y:475},{x:675,y:475}];
  const degree = new Map<string,number>();
  g?.edges.forEach(e=>{degree.set(e.from,(degree.get(e.from)||0)+1);degree.set(e.to,(degree.get(e.to)||0)+1);});
  const placed = new Map<string,{x:number;y:number;r:number}>();
  const groups = clusters.map((kind,ci)=>{
    const list = visibleNodes.filter(n=>newsKind(n.kind,n.newsRole).className===kind).sort((x,y)=>(degree.get(y.id)||0)-(degree.get(x.id)||0));
    const step = Math.min(18, 128/Math.sqrt(Math.max(list.length,1)));
    list.forEach((n,k)=>{const rad=step*Math.sqrt(k+.5), ang=k*2.39996;
      placed.set(n.id,{x:centers[ci].x+Math.cos(ang)*rad,y:centers[ci].y+Math.sin(ang)*rad,r:Math.min(8,step*.42)});});
    return {kind,count:list.length,center:centers[ci]};
  });
  const found = query.trim() ? (g?.nodes||[]).filter(n=>[n.label,...(n.aliases||[])].some(name=>name.toLowerCase().includes(query.trim().toLowerCase()))) : [];
  const foundIds = new Set(found.map(n=>n.id));
  const nodeName=(id:string)=>g?.nodes.find(n=>n.id===id)?.label || id;
  const goNode=(id:string)=>{select(id);setGraphFilter(f=>f==="events"&&eventScope.has(id)?f:"all");};
  const sourceLinks=(indices:number[])=>indices.map(i=><a key={i} href={g?.sources[i]?.url} target="_blank" rel="noreferrer" title={g?.sources[i]?.title}>[{i+1}]</a>);
  const indicator = newsIndicator(status.news);
  const tone = indicator.cls==="connected" ? "ok" : indicator.cls==="incident" ? "warn" : "";
  const dateOnly = (seconds:number|null|undefined) => seconds == null ? "Sin datos" : new Date(seconds*1000).toLocaleDateString("es-AR",{timeZone:"America/Argentina/Buenos_Aires"});
  const sourceStatus = (value:string) => ({ok:"Respondió", warning:"Parcial", error:"Falló", running:"Consultando", pending:"Pendiente", disabled:"Sin clave"} as Record<string,string>)[value]||value;
  const enabled = acq?.sources.filter(s=>s.configured)||[];
  const responded = enabled.filter(s=>s.status==="ok"||s.status==="warning").length;
  const kindCount = (k:string) => (g?.nodes||[]).filter(n=>newsKind(n.kind,n.newsRole).className===k).length;
  return <section className="news-panel" aria-label="Grafo de noticias">
    <header className="news-toolbar">
      <div className="news-title">
        <h3>Grafo de noticias <span className={"pill "+tone}>{indicator.text}</span></h3>
        <small>{g ? "Noticias reales · actualizado "+new Date(g.generatedAt*1000).toLocaleString("es-AR",{timeZone:"America/Argentina/Buenos_Aires",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})+" ART · "+g.model : "Noticias reales"}</small>
      </div>
      <div className="news-actions">
        {g && <button type="button" className="btn-ghost" aria-live="polite" disabled={copied==="Copiando…"} onClick={()=>void copyGraph()} title="Copia al portapapeles el mismo JSON completo que se descarga, sin claves">{copied||"Copiar grafo"}</button>}
        {g && <button type="button" className="btn-ghost" onClick={()=>void download()} title="Grafo y todas las notas gratuitas retenidas, sin claves">Descargar JSON</button>}
        <button type="button" className="btn-ghost" aria-expanded={external} title="Importación manual de evidencia adicional, independiente de las fuentes automáticas" onClick={()=>setExternal(!external)}>Cargar evidencia manual</button>
        {status.news.canManage&&status.news.configured&&<button type="button" className="btn-primary" disabled={running||manualPending} onClick={()=>void submit()}>{running ? <Spinner label="Consultando…"/> : manualPending?"Actualización solicitada":g?"Actualizar grafo":"Generar grafo"}</button>}
      </div>
    </header>
    {g && status.news.otherDay && <p className="news-result" role="note">{status.news.otherDay}</p>}
    {acq?.sources.some(s=>!s.configured) && <p className="sub">GNews necesita una clave en Parámetros › Noticias. Ámbito y Yahoo siguen funcionando sin IA ni clave.</p>}
    {external && <ExternalNews context={status.accountContext} refresh={refresh}/>}
    {running && <p className="news-result" role="status" aria-live="polite">Consultando fuentes gratuitas de noticias…</p>}
    {!running && (message || (status.news.status==="warning" && status.news.configured)) && <p className="news-result warning" role="status">{message || status.news.detail}</p>}
    {status.news.startup && <StartupNotice startup={status.news.startup} news={status.news} context={status.accountContext} refresh={refresh}/>}
    <div className="news-tiles">
      <div className="news-tile"><small>Histórico disponible</small><b>{acq?.stored??0}</b><span className="sub">Asociaciones nota–empresa guardadas</span><span className="sub">{acq?.oldest ? dateOnly(acq.oldest)+" – "+dateOnly(acq.newest) : "Todavía sin notas de estas fuentes"}</span></div>
      <div className="news-tile"><small>Actualización incremental</small><b>{responded} de {enabled.length} fuentes</b><span className="sub">{manualPending?"Solicitud en curso":status.news.activity?.detail}</span>{enabled.some(s=>s.status==="error"||s.status==="warning")&&<span className="pill bad">Con incidencias</span>}</div>
      <div className="news-tile"><small>Nodos</small><b>{g?.nodes.length ?? 0}</b><span className="sub">{kindCount("empresa")} empresas · {kindCount("noticia")} artículos{eventStats ? " · "+eventStats.candidateEvents+" acontecimientos candidatos" : ""}</span></div>
      <div className="news-tile"><small>Relaciones</small><b>{g?.edges.length ?? 0}</b><span className="sub">{g?.sources.length ?? 0} fuentes</span></div>
    </div>
    {acq && <details className="accordion">
      <summary><span className="accordion-title"><b>Detalle de las fuentes</b><small>Última consulta, artículos guardados, período solicitado y reintentos</small></span></summary>
      <div className="accordion-body">
        <p className="sub">Ventana solicitada: {acq.lookbackDays} días. Las notas disponibles se conservan {acq.retentionDays} días. No equivale a un histórico completo; las antiguas investigaciones de IA se conservan como evidencia previa.</p>
        {acq.sources.map(s=><details key={s.key}><summary>{s.label} · {sourceStatus(s.status)} · {s.stored} asociaciones</summary>
          <p>{s.detail} {s.lastAttempt!=null && "Última consulta "+artDate(s.lastAttempt*1000)+" ART."}</p>
          <p className="sub">{s.limitation} {s.scope.length} empresas aplicables; {s.searchedScope.length} en el alcance de la última consulta registrada.</p>
          {s.requestedFrom!=null&&<p className="sub">Rango solicitado/filtro: {dateOnly(s.requestedFrom)} – {dateOnly(s.requestedTo)}. No implica cobertura completa.</p>}
          {s.retryAt!=null&&<p className="sub">Reintento a partir de {artDate(s.retryAt*1000)} ART.</p>}
          {s.parts.length>0&&<ul className="news-scopes">{s.parts.map(p=><li key={p.key}>{p.key}: {p.status==="ok"?p.returned+" resultados":p.status==="not_attempted"?"Sin consultar":p.detail||"Falló"}</li>)}</ul>}
        </details>)}
      </div>
    </details>}
    {g ? <>
      {g.freeCoverage && <p className="sub">Fuentes gratuitas: {g.freeCoverage.shown} de {g.freeCoverage.available} asociaciones recientes visibles · {g.freeCoverage.companies} empresas conocidas ({g.freeCoverage.archivedOnly} solo archivadas). No acredita cobertura histórica.</p>}
      {eventStats && <details className="accordion news-event-summary">
        <summary><span className="accordion-title"><b>Acontecimientos candidatos · {eventStats.candidateEvents}</b><small>{eventStats.linkedArticles} de {eventStats.articles} artículos vinculados · {eventStats.review.length} coincidencias por revisar</small></span></summary>
        <div className="accordion-body">
          <p className="sub">Cada artículo conserva su fuente. Se agrupan posibles relatos de un mismo hecho; no se certifica su veracidad ni que las fuentes sean independientes. Los artículos sin grupo siguen disponibles.</p>
          {eventStats.groups.length ? <ul className="graph-relations">{eventStats.groups.map(id=><li key={id}><button type="button" onClick={()=>goNode(id)}>{nodeName(id)}</button><small>{g.nodes.find(n=>n.id===id)?.eventGroup?.members.length||0} relatos vinculados</small></li>)}</ul>:<p className="sub">Por ahora no se encontró una coincidencia suficientemente clara.</p>}
          {eventStats.review.length>0&&<details><summary>{eventStats.review.length} coincidencias pendientes, sin agrupar</summary><ul className="graph-relations">{eventStats.review.map(r=><li key={r.nodes.join(":")}>{r.nodes.map(id=><button key={id} type="button" onClick={()=>goNode(id)}>{nodeName(id)}</button>)}<small>{r.reason}</small></li>)}</ul></details>}
        </div>
      </details>}
      {quality && <div className="news-quality" aria-label="Calidad del grafo">
        <span>{quality.isolatedNodes.length} nodos sin relaciones</span>
        {quality.isolatedOriginalNodes && quality.isolatedOriginalNodes.length!==quality.isolatedNodes.length && <span>{quality.isolatedOriginalNodes.length} aislados sin contar vínculos candidatos</span>}
        {g.identityReview && <span>{g.identityReview.length} posibles duplicados empresariales por revisar</span>}
        <span>{quality.factsWithoutEventDate}/{quality.temporalNodes} afirmaciones sin fecha del hecho</span>
        <span>{quality.sourcesWithPublication}/{g.sources.length} fuentes con fecha de publicación</span>
        <span>{quality.redirectSources} enlaces de paso sin comprobar</span>
        {quality.danglingReferences>0 && <span className="warn">{quality.danglingReferences} referencias rotas</span>}
      </div>}
      <div className="graph-toolbar">
        <div className="graph-legend" aria-label="Tipos de nodo">
          {Object.values(newsKinds).filter(k=>eventStats||!["afirmacion","acontecimiento"].includes(k.className)).map(k=><span key={k.className}><i className={"kind-"+k.className}/>{k.label}</span>)}
        </div>
        <div className="graph-filter"><button type="button" aria-pressed={graphFilter==="all"} onClick={()=>setGraphFilter("all")}>Todos</button><button type="button" disabled={!node} aria-pressed={graphFilter==="neighbors"} onClick={()=>setGraphFilter("neighbors")}>Vecindad</button>{eventStats && <button type="button" disabled={!eventStats.candidateEvents} aria-pressed={graphFilter==="events"} onClick={()=>{setGraphFilter("events");if(selected&&!eventScope.has(selected))select(undefined);}}>Acontecimientos ({eventStats.candidateEvents})</button>}<button type="button" aria-pressed={graphFilter==="isolated"} onClick={()=>setGraphFilter("isolated")}>Sin enlaces ({isolated.size})</button></div>
        <div className="graph-search">
          <input type="search" aria-label="Buscar nodo" value={query} placeholder="Buscar empresa, sector o hecho" onChange={e=>setQuery(e.target.value)}/>
          {query.trim() && <ul aria-label="Resultados de búsqueda">{found.slice(0,8).map(n=><li key={n.id}><button type="button" onClick={()=>{select(n.id);setGraphFilter("all");setQuery("");}}><i className={"kind-"+newsKind(n.kind,n.newsRole).className}/>{n.label}</button></li>)}{!found.length && <li className="sub">Sin coincidencias.</li>}{found.length>8 && <li className="sub">y {found.length-8} más; refiná la búsqueda.</li>}</ul>}
        </div>
      </div>
      <div className="graph-wrap">
        <svg viewBox={eventStats?"0 0 1100 710":"0 0 900 650"} role="group" aria-label="Red de artículos, acontecimientos candidatos, empresas y sectores">
          {groups.map(gr=>gr.count>0 && <g key={gr.kind}><circle cx={gr.center.x} cy={gr.center.y} r={Math.min(150,Math.min(18,128/Math.sqrt(gr.count))*Math.sqrt(gr.count)+16)} className={"graph-zone kind-"+gr.kind}/><text className="graph-zone-title" x={gr.center.x} y={gr.center.y-Math.min(150,Math.min(18,128/Math.sqrt(gr.count))*Math.sqrt(gr.count)+16)-8} textAnchor="middle">{newsKinds[gr.kind].label} · {gr.count}</text></g>)}
          {g.edges.map((edge,i)=>{const a=placed.get(edge.from), b=placed.get(edge.to);if(!a||!b)return null;return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className={"graph-edge "+(edge.derived?"event-link ":"")+(node?(edge.from===node.id||edge.to===node.id?"related":"muted"):"")}><title>{edge.label}</title></line>;})}
          {visibleNodes.map(n=>{const p=placed.get(n.id);if(!p)return null;const label=n.id===node?.id||(graphFilter==="neighbors"&&visibleNodes.length<=20)||(graphFilter==="events"&&n.kind==="acontecimiento"&&(eventStats?.candidateEvents||0)<=10);return <g key={n.id} className={"graph-node "+(node?(n.id===node.id?"selected":neighbors.has(n.id)?"related":"muted"):"")+(foundIds.has(n.id)?" found":"")} onClick={()=>toggleNode(n.id)} role="button" tabIndex={0} aria-pressed={n.id===node?.id} aria-label={n.label+" · "+newsKind(n.kind,n.newsRole).label} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();toggleNode(n.id);}else if(e.key==="Escape")select(undefined);}}>
            <circle cx={p.x} cy={p.y} r={p.r} className={"kind-"+newsKind(n.kind,n.newsRole).className}/>
            {label && <text className="graph-label" x={p.x} y={p.y-p.r-5} textAnchor="middle">{n.label.length>34?n.label.slice(0,33)+"…":n.label}</text>}
            <title>{n.label}</title>
          </g>;})}
        </svg>
        <aside className="graph-details" aria-label="Detalle del nodo">
          {node ? <>
            <div className="graph-detail-head"><div><span className={"graph-badge kind-"+newsKind(node.kind,node.newsRole).className}>{newsKind(node.kind,node.newsRole).label}</span><h4>{node.label}</h4></div><button type="button" onClick={()=>{select(undefined);setGraphFilter("all");}}>Limpiar</button></div>
            {node.kind==="empresa" && <section className="news-company-bridge">
              {graphTarget && targetMode ? <><button type="button" className="btn-primary" onClick={()=>setCompanyGraph({target:graphTarget,mode:targetMode})}><GraphIcon/> Ver grafo empresarial · {graphTarget.symbol}</button>
                <small>Perfil guardado v{graphTarget.version} · {graphTarget.modes[targetMode]?"Archivada":"En seguimiento"}{targetMode!==status.mode?" · otro modo":""}. Coincidencia por nombre; no prueba identidad de la noticia.</small></>
                : <p className="sub">No hay un perfil guardado identificable de forma única en tu seguimiento o archivo.</p>}
            </section>}
            {node.kind==="empresa" && node.companyIdentity && <section><h5>Identidad empresarial</h5>
              {node.companyIdentity.state==="matched" ? <><p>Coincidencia con el perfil contrastado · {node.companyIdentity.id}</p><small>Identifica el emisor por nombre, no acredita las afirmaciones de la noticia.</small>
                <p className="sub">Alias del perfil: {Array.from(new Set(node.companyIdentity.aliases?.map(a=>a.name)||[])).join(", ")}</p></> :
                <p className="sub">{node.companyIdentity.state==="ambiguous"?"Identidad ambigua: no se fusionó.":"Sin identidad empresarial contrastada: no se fusionó."}{node.companyIdentity.state==="ambiguous" && " Candidatos: "+[...(node.companyIdentity.candidates||[]),...(node.companyIdentity.unverifiedSymbols||[])].join(", ")}</p>}
              {(g.identityReview||[]).filter(r=>r.nodes.includes(node.id)).map(r=><p key={r.nodes.join(":")} className="sub">Posible coincidencia: <button type="button" className="link" onClick={()=>select(r.nodes.find(id=>id!==node.id)!)}>{nodeName(r.nodes.find(id=>id!==node.id)!)}</button> · {r.reason}</p>)}
            </section>}
            {node.eventGroup && <section className="event-detail"><h5>Relatos vinculados · {node.eventGroup.members.length}</h5>
              <p className="sub">Agrupación candidata, no hecho confirmado. {node.eventGroup.sourceUrls} URL distintas; pueden ser reproducciones de una misma fuente.</p>
              <ul className="graph-relations">{node.eventGroup.members.map(id=><li key={id}><button type="button" onClick={()=>goNode(id)}>{nodeName(id)}</button><small>{node.eventGroup?.articles.includes(id)?"Artículo":"Afirmación previa"}</small></li>)}</ul>
              <p className="sub">Fechas de publicación: {node.eventGroup.publicationDates.join(" · ")||"Desconocidas"}. No equivalen a la fecha del hecho.</p>
              {node.eventGroup.eventDateEvidence?.map(d=><p key={d.node} className="sub">Fecha del hecho declarada: {d.date} · <button type="button" className="link" onClick={()=>goNode(d.node)}>{nodeName(d.node)}</button></p>)}
              {node.eventGroup.referencedEntities.length>0&&<><h5>Entidades referidas en la cobertura</h5><ul className="graph-relations">{node.eventGroup.referencedEntities.map(id=><li key={id}><button type="button" onClick={()=>goNode(id)}>{nodeName(id)}</button></li>)}</ul></>}
              <details><summary>Por qué se agruparon</summary><ul className="graph-relations">{node.eventGroup.matches.map(m=><li key={m.nodes.join(":")}><small>{m.reason}{m.score!=null?" · similitud textual "+Math.round(m.score*100)+" %":""}</small><span>{m.nodes.map(nodeName).join(" / ")}</span></li>)}</ul></details>
            </section>}
            {node.newsRole && <section><h5>Acontecimiento relacionado</h5>{node.eventGroupId ? <><button type="button" className="link" onClick={()=>goNode(node.eventGroupId!)}>{nodeName(node.eventGroupId)}</button><small>Vínculo candidato; no verifica el hecho.</small></>:<p className="sub">Todavía sin agrupación contrastable; se conserva el relato original.</p>}
              {(eventStats?.review||[]).filter(r=>r.nodes.includes(node.id)).map(r=><p key={r.nodes.join(":")} className="sub">Por revisar: <button type="button" className="link" onClick={()=>goNode(r.nodes.find(id=>id!==node.id)!)}>{nodeName(r.nodes.find(id=>id!==node.id)!)}</button> · {r.reason}</p>)}
            </section>}
            <section><h5>Qué es</h5><p>{node.detail||"Sin descripción."}</p>{node.otherDetails?.length ? <ul className="graph-sources">{node.otherDetails.map((d,i)=><li key={i}>{d}</li>)}</ul> : null}</section>
            <section><h5>Datos</h5>
              <dl className="graph-facts">
                {!["empresa","sector","institucion","persona","instrumento"].includes(node.kind) && <><dt>Fecha del hecho{node.eventGroup?" (declarada)":""}</dt><dd>{node.eventDate??"Desconocida"}</dd></>}
                {node.publishedAt&&<><dt>Publicación de la nota</dt><dd>{new Date(node.publishedAt).toLocaleString("es-AR",{timeZone:"America/Argentina/Buenos_Aires"})} ART</dd></>}
                <dt>Vigencia</dt><dd>{node.validFrom??"Desconocida"} — {node.validTo??"Desconocida"}</dd>
                {node.topic && <><dt>Tema</dt><dd>{NEWS_TOPICS[node.topic]||node.topic}</dd></>}
                <dt>Confirmación</dt><dd>{node.confirmation??"No determinada"}</dd>
                <dt>Incorporado</dt><dd>{node.incorporatedAt ? new Date(node.incorporatedAt*1000).toLocaleString("es-AR",{timeZone:"America/Argentina/Buenos_Aires"})+" ART" : "Desconocida"}</dd>
              </dl>
            </section>
            <section><h5>Fuentes ({node.sources.length})</h5>
              {node.sources.length ? <ul className="graph-sources">{node.sources.map(i=>{const src=g.sources[i];return <li key={i}><a href={src?.url} target="_blank" rel="noreferrer">{src?.title||"Fuente "+(i+1)}</a>{src?.publishedAt && <small> · {src.publishedAt}</small>}{src?.redirect && <small> · enlace de paso, destino sin verificar</small>}{src?.origin==="externa" && <small> · cargada a mano con {src.ai}{src.linkCheck!=="ok" ? ", enlace sin comprobar" : ""}</small>}{src?.origin==="gratuita" && <small> · de {src.feed}, sin interpretar: no influye en compras ni ventas</small>}</li>;})}</ul> : <p className="sub">Sin fuentes registradas.</p>}
            </section>
            {(["out","in"] as const).map(dir=>{
              const list=related.filter(e=>dir==="out"?e.from===node.id:e.to===node.id);
              return <section key={dir}><h5>{dir==="out"?"Se relaciona con":"Es afectado o referido por"} ({list.length})</h5>
                {list.length ? <ul className="graph-relations">{list.map((e,i)=>{const target=dir==="out"?e.to:e.from;return <li key={i}>
                  <button type="button" onClick={()=>select(target)}>{nodeName(target)}</button>
                  <span className="graph-rel">{dir==="out"?"→ ":"← "}{e.label}</span>
                  <small>Vigencia {e.validFrom??"desconocida"} — {e.validTo??"desconocida"} · {e.confirmation??"confirmación no determinada"}</small>
                  <div className="graph-source-links">{sourceLinks(e.sources)}</div>
                </li>;})}</ul> : <p className="sub">Ninguna.</p>}
              </section>;})}
          </> : <p className="sub">Seleccioná un nodo del grafo o buscalo por nombre para ver su detalle, relaciones y fuentes.</p>}
        </aside>
      </div>
      <details className="accordion">
        <summary><span className="accordion-title"><b>Relaciones y fuentes</b><small>Listado completo, con enlaces a cada fuente</small></span><span className="accordion-badges"><span className="pill">{g.edges.length} relaciones</span><span className="pill">{g.sources.length} fuentes</span></span></summary>
        <div className="accordion-body relations">
          <div className="scroll-box">
            <table className="mini-table"><thead><tr><th>Desde</th><th>Relación</th><th>Hacia</th><th>Fuentes</th></tr></thead>
              <tbody>{g.edges.map((e,i)=><tr key={i}><td><button type="button" className="link" onClick={()=>select(e.from)}>{nodeName(e.from)}</button></td><td className="sub">{e.label}</td><td><button type="button" className="link" onClick={()=>select(e.to)}>{nodeName(e.to)}</button></td><td><span className="graph-source-links">{sourceLinks(e.sources)}</span></td></tr>)}</tbody></table>
          </div>
          <div className="scroll-box">
            <table className="mini-table"><thead><tr><th>#</th><th>Fuente</th><th>Publicación</th></tr></thead>
              <tbody>{g.sources.map((source,i)=><tr key={i}><td className="sub">{i+1}</td><td><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a></td><td className="sub">{source.publishedAt ? source.publishedAt+(source.publishedAtBasis==="declared"?" (declarada)":"") : "Desconocida"}{source.otherPublishedAt?.length ? " · otras: "+source.otherPublishedAt.join(", ") : ""}{source.origin==="externa" ? " · a mano, "+source.ai+(source.linkCheck!=="ok"?", sin comprobar":"") : source.origin==="gratuita" ? " · "+source.feed+", sin interpretar" : ""}</td></tr>)}</tbody></table>
          </div>
        </div>
      </details>
    </> : null}
    {companyGraph && <CompanyGraph key={companyGraph.mode+":"+companyGraph.target.symbol} symbol={companyGraph.target.symbol} name={companyGraph.target.name}
      archived={companyGraph.target.modes[companyGraph.mode]} real={companyGraph.mode==="real"} context={status.accountContext} api={api} close={()=>setCompanyGraph(undefined)}/>}
  </section>;
}

// La rueda que se está mirando: la simulada o la de precios reales
// decisión 241: hoy, antes de su primer corte, va con la hora 00:00
const vista = (s: Status): Status => s.mode === "real" ? {...s, stamps: s.real.preparing ? [s.real.preparing + " 00:00"] : s.real.stamps, simulation: s.real.runId ? {runId: s.real.runId, virtualEpoch: s.realEpoch} : null}
  : {...s, real: {...s.real, strategy: s.simStrategy}};  // decisión 285: la que se simula puede no ser la de Real
const PHASE_DOT = {idle:"", running:"working", ok:"connected", warning:"incident", error:"error"};
const quien = (id: string) => ({murphy:"Murphy", aziz:"Aziz", connors:"Connors", elder:"Elder", murphy_plazo:"Murphy en su plazo", roberto_ia:"Roberto IA"} as Record<string,string>)[id] || id;
// decisión 135: cada cuenta de Broker conecta su propia cuenta de IOL, solo para consultar
function IolCard({context, refresh, open, data, setData}: {context:string; refresh:()=>Promise<void>; open:boolean; data?:IolState; setData:(d:IolState)=>void}) {
  const [user, setUser] = useState(""), [password, setPassword] = useState("");
  const [busy, setBusy] = useState(""), [error, setError] = useState("");
  async function run(what:string, path:string, body:object) {
    setBusy(what); setError("");
    try { setData(await api<IolState>("iol/"+path, body, context)); setUser(""); setPassword(""); await refresh(); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(""); }
  }
  const bad = data?.connected && !["ok","sin_probar"].includes(data.status);
  return <details className="accordion" open={open}>
    <summary>
      <span className="accordion-title"><b>Mi cuenta de IOL</b><small>Precios reales y lo que tenés comprado. Broker solo consulta: nunca envía órdenes</small></span>
      <span className="accordion-badges"><span className={"pill "+(bad?"bad":data?.connected?"ok":"")}>{!data?"…":bad?"Con problemas":data.connected?"Conectada":"Sin conectar"}</span></span>
    </summary>
    <div className="iol-card">
      {!data ? <Spinner label="Consultando…"/> : <>
        {!data.connected && <form className="iol-form" onSubmit={e=>{e.preventDefault(); void run("connect","connect",{user,password});}}>
          <label>Usuario de IOL <input autoComplete="off" value={user} onChange={e=>setUser(e.target.value)} required maxLength={200}/></label>
          <label>Clave de IOL <input type="password" autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)} required maxLength={200}/></label>
          <button type="submit" className="btn-primary" disabled={!!busy||!user||!password}>{busy==="connect"?<Spinner label="Probando…"/>:"Conectar"}</button>
        </form>}
        {/* decisión 138: una sola cuenta de IOL por cuenta de Broker; para usar otra se desconecta esta */}
        {data.connected && <div className="iol-form iol-on">
          <span>Conectado a IOL{data.user && <> con la cuenta <b>{data.user}</b></>}</span>
          <button type="button" disabled={!!busy} onClick={()=>void run("disconnect","disconnect",{})}>Desconectar</button>
        </div>}
        <small className={error||bad?"warning":""} role="status">{error || (bad ? data.detail : data.connected ? "Última consulta: "+(data.syncedAt ? artDate(data.syncedAt*1000)+" ART." : "—") : "Se guardan cifrados en esta PC. La clave no se muestra más.")}</small>
      </>}
    </div>
  </details>;
}
// decisión 147: en Real, el resumen es el de la cuenta de IOL. Se sincroniza solo; si IOL no contesta queda lo último leído, con su hora
type Iol = {data?: IolState; failed: boolean};
const IOL_EVERY = 60;  // segundos entre lecturas con la pantalla a la vista
function useIol(context: string | undefined, active: boolean, stamp: string, resting: boolean): Iol {
  const [state, setState] = useState<Iol & {context?: string}>({failed: false}), tried = useRef(0);
  useEffect(() => {
    if (!context || !active) return;
    let live = true, running = false;
    const keep = (data: IolState) => { if (live) setState({data, failed: false, context}); };
    const fail = () => { if (live) setState((old) => ({...old, failed: true})); };
    async function sync() {
      if (running || document.hidden) return;
      running = true;
      try {
        const saved = await api<IolState>("iol", undefined, context);
        keep(saved);
        // con la clave rechazada no se insiste desde acá: varios intentos podrían bloquear la cuenta. Si IOL pidió esperar, cinco minutos
        const wait = saved.status === "CREDENCIALES" || (saved.status === "LIMITE" && Date.now() - tried.current < 300000);
        if (live && saved.connected && !wait && (!saved.operations || Date.now() / 1000 - (saved.syncedAt || 0) > IOL_EVERY - 10)) { tried.current = Date.now(); keep(await api<IolState>("iol/sync", {}, context)); }
      } catch { fail(); } finally { running = false; }
    }
    void sync();
    if (resting) return () => { live = false; };  // en reposo se lee una vez, al entrar
    const timer = window.setInterval(() => void sync(), IOL_EVERY * 1000), back = () => void sync();
    document.addEventListener("visibilitychange", back);
    return () => { live = false; window.clearInterval(timer); document.removeEventListener("visibilitychange", back); };
  }, [context, active, stamp, resting]);
  return state.context === context ? state : {failed: state.failed};
}
const artToday = () => new Date().toLocaleDateString("sv-SE", {timeZone: "America/Argentina/Buenos_Aires"});
/** Hora de una lectura; si no es de hoy, también el día. */
const readAt = (at: number) => { const t = new Date(at * 1000).toLocaleString("sv-SE", {timeZone: "America/Argentina/Buenos_Aires"}); return (t.startsWith(artToday()) ? "" : shortDay(t.slice(0, 10)) + " ") + t.slice(11, 16); };
function IolStats({iol}: {iol: Iol}) {
  const {data, failed} = iol, cut = failed || (!!data && !["ok", "sin_probar"].includes(data.status)), at = data?.cash_at || data?.syncedAt;
  const stale = cut || !!data?.notice, today = artToday(), ops = data?.operations || [], known = data?.positions.filter((p) => p.state === "OK" && p.price != null && p.lots.length) || [];
  const seen = known.length || data?.syncedAt, invested = seen ? known.reduce((n, p) => n + p.lots.reduce((m, l) => m + l.costo, 0), 0) : null;
  const worth = known.reduce((n, p) => n + Math.round(p.price! * p.qty), 0), open = invested == null ? null : worth - invested;
  // decisión 203: el total usa todas las acciones que IOL valúa, también las que no tienen costo conocido
  const total = data?.cash == null || data.value == null ? null : data.cash + data.value;
  const amount = (n: number | null | undefined) => n == null ? "—" : money(n), left = (data?.positions.length || 0) - known.length;
  const cells: {title: string; n: string; sub: string; tone?: string; warn?: boolean; hint?: string}[] = [
    {title: "Saldo en IOL", n: amount(data?.cash), warn: stale, sub: stale ? (at ? "Último dato: " + readAt(at) + " · " : "") + (data?.status === "CREDENCIALES" ? "IOL rechazó la clave" : failed ? "Broker no responde" : "IOL no responde") : at ? "Leído a las " + readAt(at) : "Leyendo…",
      hint: (cut && data?.detail) || data?.notice || "Dinero en pesos disponible hoy." + (data?.cash_t1 != null ? " En 24 horas: " + money(data.cash_t1) : "")},
    {title: "Invertido", n: amount(invested), sub: left > 0 ? "Sin contar " + left + (left === 1 ? " empresa" : " empresas") : !data?.syncedAt ? "" : known.length === 1 ? "1 empresa" : known.length + " empresas",
      hint: left > 0 ? "De esas empresas falta el precio o no se sabe con seguridad cuánto pagaste" : "Lo que pagaste por las acciones que todavía tenés"},
    {title: "Si vendieras ahora", n: amount(open), tone: open ? (open < 0 ? "neg" : "pos") : "", sub: open == null ? "" : "Hoy valen " + money(worth), hint: "Lo que ganarías o perderías contra lo que pagaste, antes de los gastos de vender"},
    {title: "Tu plata hoy", n: amount(total), sub: total == null ? "" : "Saldo + acciones al precio actual",
      hint: "Saldo en IOL más todas tus acciones y CEDEARs en pesos, al precio que informa IOL, antes de los gastos de vender." + (data?.cash_t1 != null && data.cash_t1 !== data.cash ? " No incluye lo que IOL acredita en 24 horas" : "")},
  ];
  return <div className="stats panel" aria-label="Tu cuenta de IOL">{cells.map((x) => <div key={x.title} className="stat" title={x.hint}>
    <div className="sub">{x.title}</div><div className={"num " + (x.tone || "")}>{x.n}</div><div className="sub" style={x.warn ? {color: "var(--gold)"} : undefined} role={x.title === "Saldo en IOL" ? "status" : undefined}>{x.sub || "\u00a0"}</div>
  </div>)}</div>;
}
// decisión 156: el mismo resumen de Real, con la plata y las acciones de la simulación
function SimStats({data, day, simulation}: {data: Cut; day: string; simulation: Status["simulation"]}) {
  const mine = data.assets.filter((a) => a.lots.length), value = mine.reduce((n, a) => n + (a.prices.at(-1) || 0) * a.lots.reduce((m, l) => m + (l.qty ?? 1), 0), 0);
  // decisión 203: lo reservado para compras pendientes sigue siendo plata propia
  const invested = value - data.openResult, total = data.available + (data.reserved || 0) + value, gain = total - (data.initial ?? 10000000);
  // decisión 209: lo ganado con días reales no se mezcla con lo ganado al azar
  const before = simulation?.randomFrom && day >= simulation.randomFrom ? simulation.realResult ?? null : null;
  const signed = (n: number) => n > 0 ? money(n).replace("$", "$ +").replace(/\+\s+/, "+") : money(n);
  const cells: {title: string; n: string; sub: string; tone?: string; hint?: string}[] = [
    {title: "Saldo simulado", n: money(data.available), sub: "Inicio " + money(data.initial ?? 10000000) + (data.reserved ? " · Reservado " + money(data.reserved) : ""), hint: "Dinero disponible para comprar. El inicial se cambia en Parámetros"},
    {title: "Invertido", n: money(invested), sub: mine.length === 1 ? "1 empresa" : mine.length + " empresas", hint: "Lo que pagaste por las acciones que todavía tenés, con los gastos de comprar"},
    {title: "Si vendieras ahora", n: money(data.openResult), tone: data.openResult ? (data.openResult < 0 ? "neg" : "pos") : "", sub: "Hoy valen " + money(value), hint: "Lo que ganarías o perderías contra lo que pagaste, antes de los gastos de vender"},
    {title: "Tu plata hoy", n: money(total), sub: before !== null ? "Días reales " + signed(before) + " · Al azar " + signed(gain - before) : gain ? (gain > 0 ? "Ganás " : "Perdés ") + money(Math.abs(gain)) + " desde el inicio" : "Igual que al inicio",
      hint: "Saldo" + (data.reserved ? ", lo reservado para compras pendientes" : "") + " y acciones al precio actual, antes de los gastos de vender. Ventas ya hechas: " + money(data.realized) + ", descontados los gastos"},
  ];
  return <div className="stats panel" aria-label="La cuenta de la simulación">{cells.map((x) => <div key={x.title} className="stat" title={x.hint}>
    <div className="sub">{x.title}</div><div className={"num " + (x.tone || "")}>{x.n}</div><div className="sub">{x.sub}</div>
  </div>)}</div>;
}
// lo que hay comprado en la simulación, en el formato de las tenencias de IOL
function simHoldings(data: Cut): Holding[] {
  return data.assets.filter((a) => a.lots.length).map((a) => {
    const own = [...(data.decisions || [])].filter((d) => d.symbol === a.symbol && d.intencion === "VENTA"), d = own.find((x) => x.accion === "VENDER") || own[0];
    const order = data.orders.find((o) => o.symbol === a.symbol && o.side === "Venta" && isPending(o)), left = order ? (order.qty ?? 1) - (order.filled ?? 0) : 0;
    return {symbol: a.symbol, name: a.name, kind: a.kind, state: "OK", price: a.prices.at(-1) ?? null, qty: a.lots.reduce((n, l) => n + (l.qty ?? 1), 0), cost: a.lots.reduce((n, l) => n + l.cost * (l.qty ?? 1), 0),
      lots: a.lots.map((l) => ({id: l.id, cantidad: l.qty ?? 1, costo: l.cost * (l.qty ?? 1), abierto: l.day || "", origen: "simulación"})),
      opinion: order ? {estado: "ORDEN", accion: "VENDER", motivo: order.reason, limite: order.target, cantidad: left} : d ? {estado: d.estado, accion: d.accion, motivo: d.motivo, limite: d.limite, cantidad: d.cantidad} : null};
  });
}
function IolOrders({iol: {data}}: {iol: Iol}) {
  const ops = data?.operations || [], aside = Object.entries(data?.aside || {}).map(([k, n]) => n + " " + k).join(" · ");
  return <section className="panel pad sep" aria-label="Tus órdenes en IOL">
    {!ops.length ? <p className="sub">{data?.operations ? "IOL no informa compras ni ventas en el último año." : "Leyendo tus órdenes de IOL…"}</p> :
    <div className="table-scroll"><table className="mini-table"><thead><tr><th>Fecha</th><th>Empresa</th><th>Operación</th><th>Cantidad</th><th>Precio</th><th>Estado</th></tr></thead>
      <tbody>{ops.map((o) => <tr key={o.id + o.stamp}><td>{shortDay(o.stamp.slice(0, 10))} {o.stamp.slice(11)}</td><td><b>{o.symbol}</b></td><td>{o.side}</td><td>{o.qty ?? "—"}</td><td>{o.price === null ? "—" : o.currency === "ARS" ? money(o.price) : o.currency + " " + (o.price / 100).toLocaleString("es-AR")}</td><td>{o.state}</td></tr>)}</tbody></table></div>}
    {aside && <p className="sub">IOL también informa, y Broker no sigue: {aside}.</p>}
  </section>;
}
function Holdings({items: seen, positions, simulated}: {items: Holding[]; positions?: IolPosition[]; simulated?: boolean}) {
  // lo que hay, de la última lectura de la cuenta; la opinión, del último corte
  const items: Holding[] = positions ? positions.map((p) => { const old = seen.find((x) => x.symbol === p.symbol);
    return {...p, cost: p.lots.reduce((n, l) => n + l.costo, 0), price: p.price ?? old?.price ?? null, opinion: old?.opinion ?? null}; }) : seen;
  return <section className="panel pad">
    <h3>{simulated ? "Lo que tenés en la simulación" : "Lo que tenés en IOL"}</h3>
    {!items.length ? <p className="sub">{simulated ? "Sin acciones ni CEDEARs. Aparecen cuando Broker compra." : "Sin acciones ni CEDEARs en pesos. Si comprás a mano, aparece en el corte siguiente."}</p> :
    <div className="table-scroll"><table className="mini-table"><thead><tr><th>Empresa</th><th>Cantidad</th><th>Costo</th><th>Vale ahora</th><th>Qué haría Broker</th></tr></thead>
      <tbody>{items.map(h=>{
        const value = h.price == null ? null : h.price * h.qty;
        const sell = h.opinion?.accion === "VENDER";
        return <tr key={h.symbol}><td><b>{h.symbol}</b><small className="sub"> {h.lots.length>1 ? h.lots.length+" lotes" : ""}</small></td><td>{h.qty}</td><td>{h.lots.length?money(h.cost):"—"}</td>
          <td className={value===null||!h.lots.length?"":value>=h.cost?"pos":"neg"}>{value===null?"—":money(value)}</td>
          <td title={h.opinion?.motivo || undefined}>{h.state!=="OK" ? <span className="warn" title={h.detail}>No coincide con tus operaciones: Broker no opina</span>
            : !h.opinion ? <span className="sub">{h.price==null?"Broker no sigue esta empresa":"Sin opinión en este corte"}</span>
            : sell ? <b>Vendería {h.opinion.cantidad}{h.opinion.limite?" a "+money(h.opinion.limite):""}</b> : "Esperaría"}</td></tr>;})}</tbody></table></div>}
  </section>;
}
// decisión 176: también copia donde el navegador no ofrece el portapapeles (una dirección sin https que no sea esta PC)
async function toClipboard(text: string) {
  try { await navigator.clipboard.writeText(text); return; } catch { /* sigue abajo */ }
  const area = document.createElement("textarea");
  area.value = text; area.style.cssText = "position:fixed;top:0;opacity:0"; document.body.append(area); area.select();
  const ok = document.execCommand("copy");
  area.remove();
  if (!ok) throw new Error("No se pudo copiar");
}
function saveFile(blob: Blob, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob); link.download = name; link.click();
  URL.revokeObjectURL(link.href);
}
// decisión 188: lo mismo que «Copiar», de todas las empresas. El texto se arma al abrir y no al tocar el botón: con muchas
// empresas tarda, y el navegador solo deja copiar enseguida después del clic
const PASTE_KB = 200;  // desde acá se aconseja el archivo; ESTIMADO, no frena la copia
type Calibration = {day: string; text: string; companies: number};
function CalibrationPanel({context, stamp, run, days, strategy}: {context:string; stamp:string; run?:string; days:string[]; strategy:string}) {
  const [got, setGot] = useState<Calibration & {strategy:string; stamp:string}>(), [error, setError] = useState(""), [copied, setCopied] = useState("");
  const opened = useRef(false);
  useEffect(()=>{
    let live = true;
    const timer = setTimeout(()=>{
      opened.current = true;
      const q = new URLSearchParams({strategy, day:stamp.slice(0,10), ...(run?{runId:run}:{})});
      api<Calibration>("iol/calibration?"+q, undefined, context).then(x=>{ if(live){ setGot({...x, strategy, stamp}); setError(""); } },
        ()=>{ if(live) setError("No se pudo armar la calibración. Cerrá y volvé a abrir este panel."); });
    }, opened.current ? 1500 : 0);  // con el reloj acelerado no se rearma en cada corte
    return ()=>{ live = false; clearTimeout(timer); };
  },[context, run, strategy, stamp]);
  useEffect(()=>{ if(!copied)return; const t=setTimeout(()=>setCopied(""),2500); return ()=>clearTimeout(t); },[copied]);
  const ready = got?.strategy === strategy && got.day === stamp.slice(0,10) ? got : undefined;
  const kb = ready ? Math.ceil(new Blob([ready.text]).size/1024) : 0;
  return <div className="calibration" aria-label="Calibración de todas las empresas">
    <div className="row"><div><b>Todas las empresas juntas</b>
      <div className="sub" aria-live="polite">{ready ? [ready.companies+(ready.companies===1?" empresa":" empresas"), quien(strategy), weekDay(ready.day)+" "+ready.day.slice(0,4)+", hasta las "+ready.stamp.slice(11), kb.toLocaleString("es-AR")+" KB"].join(" · ") : error || <Spinner label="Armando el texto…"/>}</div></div>
      <div className="end closing-actions">
        <button type="button" className="btn-primary copy" disabled={!ready} aria-live="polite" onClick={()=>void toClipboard(ready!.text).then(()=>setCopied("Copiado"),()=>setCopied("No se pudo"))}>{copied||"Copiar todas"}</button>
        <button type="button" disabled={!ready} title="El mismo texto, en un archivo para adjuntar en el chat" onClick={()=>saveFile(new Blob([ready!.text],{type:"text/plain;charset=utf-8"}), "broker-calibracion-"+(run?"simulacion-":"")+ready!.day+".txt")}>Descargar</button>
      </div></div>
    <small className="sub">Del día: precios cada 5 minutos, decisiones y órdenes. {!run && "Las noticias gratuitas con su tema, las que quedaron sin clasificar y las búsquedas que fallaron. "}De antes: los últimos 60 cierres diarios y los semanales y mensuales guardados. No lleva tu saldo, tus acciones ni tus datos.</small>
    {kb > PASTE_KB && <small className="sub"> <b>Es mucho texto para pegar en un chat: conviene descargarlo y adjuntar el archivo.</b></small>}
    {run && <RunAudit api={api} money={money} saveFile={saveFile} context={context} run={run} days={days}/>}
  </div>;
}
function Closing({context, stamp, done, run, view}: {context:string; stamp:string; done?:string; run?:string; view?:View}) {
  const query = "?" + new URLSearchParams({day:stamp.slice(0,10),...(run?{runId:run}:{})});
  const [review, setData] = useState<Review>();
  const data = review?.day === stamp.slice(0,10) ? review : undefined;
  useEffect(()=>{ let live=true; api<Review>("iol/review" + query, undefined, context).then(x=>{if(live)setData(x);}).catch(()=>undefined); return ()=>{live=false;}; },[context, stamp, done, query]);
  const [copied, setCopied] = useState<"Copiando…"|"Copiado"|"No se pudo">();
  useEffect(()=>{ if(!copied||copied==="Copiando…")return; const t=setTimeout(()=>setCopied(undefined),2500); return ()=>clearTimeout(t); },[copied]);
  async function copy(v: View) {
    setCopied("Copiando…");
    try {
      const q = new URLSearchParams({symbol:v.symbol, strategy:v.strategy, day:stamp.slice(0,10), ...(run?{runId:run}:{})});
      await toClipboard((await api<{text:string}>("iol/excerpt?"+q, undefined, context)).text);
      setCopied("Copiado");
    } catch { setCopied("No se pudo"); }
  }
  async function download() {
    const r = await fetch("/api/iol/export" + query + (view?.strategy ? "&strategy="+encodeURIComponent(view.strategy) : ""), {headers:{"X-Broker-Account":context},cache:"no-store"});
    if (!r.ok) {setCopied("No se pudo");return;}
    saveFile(await r.blob(), (run?"broker-simulacion-":"broker-jornada-")+stamp.slice(0,10)+(view?.strategy?"-"+view.strategy:"")+".json");
  }
  const c = data?.comparison, num = (n:number|null, tail="") => n===null ? "—" : n.toLocaleString("es-AR",{maximumFractionDigits:2})+tail;
  const rows: [string, Medida][] = [...(data?.live ? [[(run ? "En la simulación · " : "En vivo · ")+quien(data.live.estrategia), data.live] as [string, Medida]] : []), ...(c?.estrategias||[]).map(x=>[quien(x.estrategia), x] as [string, Medida])];
  return <section className="panel pad">
    <div className="row"><h3>Calibración{" del "+weekDay(stamp.slice(0,10))+" "+stamp.slice(0,4)}</h3>{data?.live && <div className="end closing-actions">{view && <button type="button" className="copy" aria-live="polite" disabled={copied==="Copiando…"||view.available===false} title={"Copia la jornada de "+view.symbol+" según "+quien(view.strategy)+", la que estás viendo, para pegarla en el chat con Claude. No lleva tu saldo, tus acciones ni tus datos"} onClick={()=>void copy(view)}>{copied||"Copiar "+view.symbol}</button>}<button type="button" title="Todas las empresas: precios del día y decisiones de Broker, para revisarlos con Claude. No lleva tu saldo, tus acciones ni tus datos" disabled={view?.available===false} onClick={()=>void download()}>Descargar jornada</button></div>}</div>
    {view && <small className="sub">{run?"Simulación":"Real"} · {quien(view.strategy)} · {weekDay(stamp.slice(0,10))}</small>}
    {!rows.length ? <p className="sub">Sin datos guardados para esta jornada.</p> :
    <div className="table-scroll"><table className="mini-table"><thead><tr><th>Estrategia</th><th>Habría comprado / vendido</th><th title="Ganado o perdido en el día si se hubieran hecho las propuestas, ya con comisiones; lo no vendido, al último precio">Habría ganado</th>{c && <th title={"Sumando las últimas ruedas guardadas ("+c.ruedas.length+"), con las acciones pasando de un día al otro"}>Acumulado</th>}<th title="Cuánto se equivocó en el precio de la hora siguiente. Entre paréntesis, lo que se habría equivocado quien dijera «no cambia»: Broker tiene que ser menor">Error de precio</th><th title="De cada 100 veces, cuántas acertó si subía o bajaba">Dirección</th><th title="Cuánto se alejaron el mínimo y el máximo previstos de los que hubo desde cada corte hasta el cierre. Entre paréntesis, con el cálculo anterior de Murphy">Error del mínimo / máximo</th><th title="100 es comprar en el mínimo del día o vender en el máximo; 0, lo contrario">Momento compra / venta</th></tr></thead>
      <tbody>{rows.map(([name,m])=><tr key={name}><td>{name}</td><td>{m.compras} / {m.ventas}</td><td className={m.del_dia<0?"neg":m.del_dia>0?"pos":""}>{money(m.del_dia)}</td>{c && <td>{money(m.total)}</td>}<td>{num(m.error_pct," %")}{m.error_sin_cambio_pct!==null&&<small className="sub"> ({num(m.error_sin_cambio_pct," %")})</small>}</td><td>{num(m.direccion_pct," %")}</td><td>{num(m.error_minimo_pct??null)} / {num(m.error_maximo_pct??null)}{m.error_minimo_pct!=null||m.error_maximo_pct!=null?" %":""}{(m.anterior_minimo_pct!=null||m.anterior_maximo_pct!=null)&&<small className="sub"> (antes {num(m.anterior_minimo_pct??null)} / {num(m.anterior_maximo_pct??null)} %)</small>}</td><td>{num(m.calidad_compra===null?null:Math.round(m.calidad_compra))} / {num(m.calidad_venta===null?null:Math.round(m.calidad_venta))}</td></tr>)}</tbody></table></div>}
    <small className="sub">{c ? "Todas las estrategias se recorrieron con los mismos precios, cada una con su proyección, con el motor mecánico."+(Object.keys(c.faltantes).length?" Faltaron precios en algunos momentos del día.":"") : run ? "La comparación aparece sola cuando cada estrategia tiene su primer corte del día." : "La comparación entre estrategias se hace sola a las 18:10."}</small>
  </section>;
}

function App() {
  const [status, setStatus] = useState<Status>(),
    [stamp, setStamp] = useState(""),
    [data, save] = useState<Cut>(),
    [loadedStamp, setLoadedStamp] = useState(""),
    [message, msg] = useState(""),
    [busy, lock] = useState(false);
  const [pendingPause, setPendingPause] = useState<{accountContext: string; revision: number}>();
  const [pendingRandom, setPendingRandom] = useState(false);
  const mode = status?.mode ?? "simulation";
  const [expanded, setExpanded] = useState<"clock"|"agenda"|"news"|"settings"|"calibration"|null>(null);
  const [focusAI, setFocusAI] = useState(false);
  const [page, setPage] = useState(0), [view, setView] = useState<View>();
  const [historyDay,setHistoryDay] = useState("");
  const [journeys,setJourneys] = useState<JourneyDay[]>([]);
  const [archived,setArchived] = useState<SavedJourney>();
  const [historyError,setHistoryError] = useState("");
  const historyRun = mode==="simulation" ? status?.simulation?.runId || "" : "";
  const scope = status?.accountContext || "";
  const currentDay = loadedStamp.slice(0,10);
  const historyEnabled = !!scope && (mode==="real" || !!historyRun);
  useEffect(()=>{
    setHistoryDay("");setJourneys([]);setArchived(undefined);setHistoryError("");
  },[scope,mode,historyRun]);
  useEffect(()=>{
    if(!historyEnabled||!currentDay)return;
    let active=true;
    const q=new URLSearchParams(historyRun?{runId:historyRun}:{});
    api<JourneyDay[]>("iol/journeys?"+q,undefined,scope).then(x=>{if(active)setJourneys(x);},()=>{if(active)setHistoryError("No se pudieron listar las jornadas.");});
    return ()=>{active=false;};
  },[scope,mode,historyRun,historyEnabled,currentDay]);
  useEffect(()=>{
    setArchived(undefined);setHistoryError("");
    if(!historyEnabled||!historyDay)return;
    let active=true;
    const q=new URLSearchParams({day:historyDay,...(historyRun?{runId:historyRun}:{})});
    api<SavedJourney>("iol/journey?"+q,undefined,scope).then(x=>{if(active)setArchived(x);},()=>{if(active)setHistoryError("No hay datos guardados para esa jornada.");});
    return ()=>{active=false;};
  },[scope,mode,historyRun,historyEnabled,historyDay]);
  const pastDay = historyDay && historyDay!==currentDay ? historyDay : "";
  const historical = pastDay && archived?.day===pastDay ? archived : undefined;
  const viewData = pastDay ? historical?.data : data;
  const viewStamp = pastDay ? historical?.stamp || "" : loadedStamp;
  const viewStatus = status && historical ? {...vista(status), stamps:historical.stamps, real:{...status.real,strategy:historical.data.strategy||status.real.strategy}} : status ? vista(status) : undefined;
  const preparing = mode==="real" && !!data?.assets.some(x=>x.waiting);  // decisión 241: hoy todavía no tiene datos y el calendario no lo ofrece
  const days = [...new Set([currentDay,...journeys.map(j=>j.day)].filter(Boolean))].sort().reverse();
  const savedDays = preparing ? days.filter(d=>d!==currentDay) : days;
  const selectedDay=pastDay||currentDay, dayIndex=days.indexOf(selectedDay);
  function selectDay(d:string){setHistoryDay(d===currentDay?"":d);setPage(0);}

  const [focusIol, setFocusIol] = useState(false);
  const [startTime, setStartTime] = useState(enHora(HORA_MINIMA));
  const [repeatCurve, setRepeatCurve] = useState(false);  // decisión 126: por defecto, cada rueda nueva trae otra curva
  const [pace, setSpeed] = useState<number>();  // decisión 122: velocidad del reloj de la rueda nueva. Sin tocarla, la de la actual o la rápida
  const speed = pace ?? ((status?.simulation?.speed || 1) > 1 ? status!.simulation!.speed! : 600);
  const [ending, setEnding] = useState<Ending>();  // decisiones 157 y 210: sin tocarlo, lo mismo que la simulación actual
  const [source, setSource] = useState<Source>("todos");  // decisión 209: de dónde salen los precios de la simulación nueva
  const [day, setDay] = useState("");
  const recorded = useRecordedDays(status?.accountContext, expanded === "clock" && mode === "simulation");
  const sinDias = !!recorded.days && !recorded.days.length, precios: Source = sinDias ? "azar" : source, conDiaReal = precios !== "azar";
  const repetible = !!status?.simulation && !status.simulation.replay, repite = repeatCurve && repetible && !conDiaReal;
  const elDia = !conDiaReal ? "" : precios === "todos" ? recorded.days?.at(-1)?.day || "" : recorded.days?.some(d=>d.day===day) ? day : recorded.days?.[0]?.day || "";
  const pedido: Ending = ending ?? (status?.simulation?.oneDay ? "dia" : status?.simulation?.thenRandom ? "azar" : "fin"), final: Ending = !conDiaReal && pedido === "azar" ? "fin" : pedido;
  const latest = useRef("");
  const runContext = useRef("");
  const generation = useRef(0);
  const context = useRef("");
  const authenticating = useRef(false);
  const checkingStatus = useRef(0);
  function clear() {
    generation.current++;
    context.current = "";
    latest.current = "";
    runContext.current = "";
    setExpanded(null);
    setPendingPause(undefined);
    setStatus(undefined);
    save(undefined);
    setLoadedStamp("");
    setStamp("");
  }
  // Una vez por sesión: informar en la consola qué versión se está ejecutando.
  const versionContext = status?.accountContext;
  const resting = !!status && !status.working;  // decisión 270: fuera de la línea de tiempo de Real, o sin una simulación andando
  const iol = useIol(versionContext, status?.mode === "real" && status.real.connected, status?.real.stamps[0] || "", !status?.real.open);
  useEffect(() => {
    if (!versionContext) return;
    api<ServerVersion>("version").then(server => {
      const web = __BROKER_BUILD__, fmt = (c:CodeInfo) => c.commit + (c.dirty ? "+cambios" : "");
      console.info("[Broker] Panel compilado:", fmt(web), "·", web.builtAt, "\n[Broker] Servidor en ejecución:", fmt(server.running), "·", server.running.branch, "· iniciado", new Date(server.running.startedAt*1000).toLocaleString("es-AR"), "\n[Broker] Código en disco:", fmt(server.disk));
      if (server.restartNeeded) console.warn("[Broker] El código en disco es posterior al servidor en ejecución: reiniciá Broker.");
      if (web.commit !== "desconocida" && server.running.commit !== "desconocida" && web.commit !== server.running.commit) console.warn("[Broker] El panel compilado no coincide con el servidor: compilá el frontend (npm run build) y recargá.");
    }).catch(() => console.warn("[Broker] No se pudo consultar la versión del servidor."));
  }, [versionContext]);
  function applyStatus(s:Status) {
    const shown = vista(s);
    const run = shown.simulation?.runId || "";
    const changed = context.current !== s.accountContext || runContext.current !== run;
    latest.current = shown.stamps[0] || "";
    runContext.current = run;
    context.current = s.accountContext;
    if (changed) { save(undefined); setLoadedStamp(""); setPendingPause(undefined); setHistoryDay(""); setView(undefined); }
    setStatus(s);
    setStamp(shown.stamps[0] || "");
    msg("");
  }
  async function refresh(background=false) {
    if (authenticating.current || (background && checkingStatus.current>0)) return;
    const token = ++generation.current;
    checkingStatus.current++;
    try {
      const s = await api<Status>("status");
      if (token === generation.current) applyStatus(s);
    } catch(e) {
      if (token === generation.current) {
        const prior = !!context.current;
        clear();
        msg(e instanceof ApiFailure && e.status===401
          ? prior ? "Tu sesión venció. Volvé a ingresar con Google." : ""
          : e instanceof Error && !(e instanceof TypeError) ? e.message : "Estado desconocido. Comprobá la conexión.");
      }
    } finally {checkingStatus.current--;}
  }
  async function confirmSession(credential?:string, checking?:()=>void) {
    if (authenticating.current) throw Error("Ya se está comprobando el acceso.");
    authenticating.current=true;
    // Una respuesta 401 iniciada ANTES del nuevo ingreso no puede borrar la sesión nueva.
    const token=++generation.current;
    try {
      if(credential!==undefined) {
        await api("auth/google",{credential});
        checking?.();
      }
      let s:Status;
      try {s=await api<Status>("status");}
      catch(e) {
        if(e instanceof ApiFailure && e.status===401) throw Error(credential!==undefined
          ? "Google validó el ingreso, pero Broker no confirmó la sesión. Volvé a ingresar o comprobá la sesión."
          : "No hay una sesión activa. Ingresá con Google.");
        throw e;
      }
      if(token!==generation.current) throw Error("La comprobación fue interrumpida. Volvé a intentar.");
      applyStatus(s);
    } finally {authenticating.current=false;}
  }
  useEffect(() => {
    const sync=()=>void refresh(true);
    const visible=()=>{if(document.visibilityState==="visible")sync();};
    sync();
    window.addEventListener("pageshow", sync);
    window.addEventListener("pagehide", clear);
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange",visible);
    return () => {
      window.removeEventListener("pageshow", sync);
      window.removeEventListener("pagehide", clear);
      window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange",visible);
    };
  }, []);
  const viewingGraphWork = expanded==="agenda" && (mode==="real"?status?.realAgenda:status?.agenda)?.some(s=>s.key==="company_graphs"&&s.status==="running");
  useEffect(() => {
    if (status) {
      const i = setInterval(()=>void refresh(true), resting && !viewingGraphWork ? 60000 : (status.simulation?.speed || 1) > 1 ? 1000 : 5000);  // decisiones 122, 270 y 290
      return () => clearInterval(i);
    }
  }, [!!status, (status?.simulation?.speed || 1) > 1, resting, viewingGraphWork]);
  useEffect(() => {
    if (!stamp || !status) return;
    let live = true;
    const runId = vista(status).simulation?.runId || "";
    api<Cut>("cut?stamp=" + encodeURIComponent(stamp) + "&runId=" + encodeURIComponent(runId), undefined, status.accountContext)
      .then((x) => {
        if (live && context.current === status.accountContext && runContext.current === runId) { save(x); setLoadedStamp(stamp); }
      })
      .catch(() => {
        if (live) {
          clear();
          msg("No se pudo recuperar el corte.");
        }
      });
    return () => {
      live = false;
    };
  }, [stamp, status?.accountContext, status && vista(status).simulation?.runId]);
  async function changeMode(next:"simulation"|"real") {
    if (!status || busy || next===mode) return;
    lock(true);
    try {
      await api("mode", {mode:next}, status.accountContext);
      setExpanded(null);
      await refresh();
    } catch {
      await refresh();
      msg("No se pudo cambiar el modo. Volvé a intentar.");
    } finally { lock(false); }
  }
  async function pauseReal() {
    if (!status || busy) return;
    lock(true);
    try { await api("iol/pause", {paused: !status.real.paused}, status.accountContext); await refresh(); }
    catch (e) { msg((e as Error).message); }
    finally { lock(false); }
  }
  async function updateGraphs() {
    if (!status || busy) return;
    lock(true);
    try {
      const result=await api<{queued:number;scope:number}>("companies/graph/batch?mode="+mode,{},status.accountContext);
      await refresh();
      msg(result.queued ? result.queued+" grafos de empresas encolados. Se procesan en segundo plano." : "No hay otros grafos para encolar.");
    } catch (e) { msg((e as Error).message); }
    finally { lock(false); }
  }
  async function calibrate() {
    if (!status || busy) return;
    lock(true);
    try { await api("calibration/now", {}, status.accountContext); }
    catch (e) { msg((e as Error).message); }
    finally { await refresh(); lock(false); }
  }
  async function startSimulation(e: React.FormEvent) {
    e.preventDefault();
    if (!status || busy || (conDiaReal && !elDia)) return;
    lock(true);
    try {
      await api("simulation/start", {clock:startTime, revision:status.revision, speed, repeatCurve:repite, oneDay:final==="dia", thenRandom:conDiaReal && final==="azar", day:elDia}, status.accountContext);
      // decisión 210: empieza a andar. Con noticias por confirmar queda en pausa
      if (status.paused) await api("control", {paused:false, revision:status.revision + 1}, status.accountContext).catch(() => msg("La simulación quedó en pausa: falta responder el aviso de Noticias."));
      await refresh();
    } catch {
      await refresh();
      msg("No se pudo iniciar la rueda ficticia. Verificá la hora y volvé a intentar.");
    } finally { lock(false); }
  }
  async function action(exit = false, confirmedPause = false, random = false) {
    if (!status || busy) return;
    if (!exit && !status.paused && !confirmedPause) {
      setPendingPause({accountContext: status.accountContext, revision: status.revision});
      return;
    }
    lock(true);
    try {
      if (exit) {
        await api("logout", {}, status.accountContext);
        clear();
      } else {
        if (status.paused && status.simulation && status.news.startup && !status.news.startup.authorized) {
          msg("Faltan las noticias del día anterior. Respondé el aviso en Noticias para reanudar.");
          return;
        }
        if (status.paused && mode === "simulation" && status.simulation?.noMoreDays && !random) {
          setPendingRandom(true);  // decisión 209: se avisa antes de pasar a precios inventados
          return;
        }
        await api("control", {
          paused: !status.paused,
          random,
          revision: status.revision,
        }, status.accountContext);
        await refresh();
      }
    } catch {
      await refresh();
      msg("No se confirmó la acción. Verificá el estado actual.");
    } finally {
      lock(false);
    }
  }
  const agendaSteps = status ? (mode==="real"?status.realAgenda:status.agenda) : [];
  const journeyControl = historyEnabled && currentDay && <div className="panel pad journey-selector">
              <label htmlFor="journey-day"><b>Jornada del gráfico</b><small className="sub">{mode==="real"?"Real":"Simulación"} · {pastDay?"Consulta histórica; el reloj sigue su curso":preparing?"Hoy, a la espera de los primeros precios":"Última jornada guardada"}</small></label>
              <div className="row"><button type="button" disabled={dayIndex<0||dayIndex>=days.length-1} onClick={()=>selectDay(days[dayIndex+1])} aria-label="Jornada anterior">‹</button>
              <DayCalendar key={scope+":"+mode+":"+historyRun} id="journey-day" purpose="Elegir jornada del gráfico" available="con historia guardada" days={savedDays} selectedDay={selectedDay} currentDay={currentDay} label={weekDay(selectedDay)+" "+selectedDay.slice(0,4)+" · "+(selectedDay!==currentDay?"Histórica":preparing?"Sin datos todavía":"Actual")} selectDay={selectDay}/>
              <button type="button" disabled={dayIndex<=0} onClick={()=>selectDay(days[dayIndex-1])} aria-label="Jornada siguiente">›</button>
              {pastDay&&<button type="button" onClick={()=>selectDay(currentDay)}>Volver a actual</button>}</div>
              {historyError&&<small role="alert" className="neg">{historyError}</small>}
            </div>;
  const calibrable = !!viewData && (!preparing || !!pastDay) && !!viewStamp && !!viewData.assets.length && (mode==="real" ? !!status?.real.stamps.length : !!status?.simulation);
  function confirmPause() {
    if (!pendingPause || busy) return;
    setPendingPause(undefined);
    if (!status || status.paused || status.accountContext !== pendingPause.accountContext
        || status.revision !== pendingPause.revision) {
      msg("La agenda cambió. Revisá el estado antes de continuar.");
      return;
    }
    void action(false, true);
  }
  return (
    <div id="bkr">
      {pendingPause && status && <PauseDialog cancel={() => setPendingPause(undefined)} confirmPause={confirmPause} busy={busy}/>}
      {pendingRandom && status?.simulation?.noMoreDays && <RandomDialog last={status.stamps[0] || ""} cancel={() => setPendingRandom(false)} go={() => { setPendingRandom(false); void action(false, false, true); }} busy={busy}/>}
      {message && (
        <div role="alert" className="warn pad">
          {message}
        </div>
      )}
      {!status ? (
        <Login authenticate={(credential,checking)=>confirmSession(credential,checking)} retrySession={()=>confirmSession()} />
      ) : (
        <>
          <header className="bar">
            <Brand />
            <div className="mode-switch" aria-label="Modo de Broker">
              <button type="button" aria-pressed={mode === "simulation"} disabled={busy} onClick={()=>void changeMode("simulation")}>Simulación</button>
              <button type="button" aria-pressed={mode === "real"} disabled={busy} onClick={()=>void changeMode("real")}>Real</button>
            </div>
            <span className="demo" title={status.email}>{mode === "simulation" ? (status.simulation?.replay ? status.simulation.randomFrom ? "Precios al azar" : "Precios reales" : "Datos ficticios") : "Sin envío de órdenes"}</span>
            <span className="user-chip end" title={status.news.canManage ? "Dueño de la aplicación" : "Usuario"}>
              <span className="user-avatar" aria-hidden="true">{(status.email || "?").slice(0,1).toUpperCase()}</span>
              <span className="user-mail">{status.email}</span>
              {status.news.canManage && <span className="user-role">Dueño</span>}
            </span>
            <button
              disabled={busy}
              onClick={() => action(true)}
            >
              Cerrar sesión
            </button>
          </header>
          <div className="wrap">
            <div className="session-toolbar panel">
              <div className="toolbar-line">
                {data && (mode === "simulation" || status.real.stamps.length>0) && <Views page={page} go={(n)=>{setExpanded(null);setPage(n);}} alerts={data.alerts.length+(status.dataAlerts?.length||0)} real={mode==="real"}/>}
                {mode === "simulation" ? <button aria-expanded={expanded==="clock"} onClick={()=>setExpanded(expanded==="clock"?null:"clock")}><span>Hora simulada</span> <SimulationClock simulation={status.simulation}/> <span>⌄</span></button> : <RealClock epoch={status.realEpoch}/>}
                {mode === "simulation" && <button type="button" disabled={busy} className="status broker-control" data-state={status.paused?"paused":status.online?"enabled":"offline"}
                  aria-label={status.paused?"Reanudar Broker":"Pausar Broker"} aria-describedby="broker-control-state" onClick={()=>{setExpanded(null);action();}}>
                  <span id="broker-control-state" className="broker-control-state"><span className="state-dot" aria-hidden="true"/>{status.paused?(status.simulation?.dayDone?"Día terminado":"En pausa"):status.online?"Habilitado":"Habilitado · Sin señal"}</span>
                  <span className="broker-control-action"><span aria-hidden="true" className={status.paused?"control-play":"control-pause"}/>{status.paused?"Reanudar":"Pausar"}</span>
                </button>}
                {mode === "simulation" && <PendingCut status={status}/>}
                {(()=>{const ind=agendaIndicator(agendaSteps, status, mode==="real"); return <button aria-expanded={expanded==="agenda"} title={ind.text} onClick={()=>setExpanded(expanded==="agenda"?null:"agenda")}>Línea de tiempo <span className={"state-dot "+ind.cls} role="img" aria-label={ind.text}/> ⌄</button>;})()}
                <button aria-expanded={expanded==="settings"} onClick={()=>{setFocusAI(false);setFocusIol(false);setExpanded(expanded==="settings"?null:"settings");}}>Parámetros ⌄</button>
                {calibrable && <button aria-expanded={expanded==="calibration"} title="Copiar o descargar la jornada de todas las empresas juntas" onClick={()=>setExpanded(expanded==="calibration"?null:"calibration")}>Calibración ⌄</button>}
                <button aria-expanded={expanded==="news"} onClick={()=>setExpanded(expanded==="news"?null:"news")}>Noticias <span className={"state-dot "+newsIndicator(status.news).cls} title={newsIndicator(status.news).text} role="img" aria-label={newsIndicator(status.news).text}/> ⌄</button>
              </div>
              {expanded==="clock" && mode==="simulation" && <form className="toolbar-content clock-controls" onSubmit={startSimulation}>
                <div className="clock-fields">
                <PriceField recorded={recorded} source={precios} setSource={setSource} day={elDia} setDay={setDay} repeat={repite} setRepeat={setRepeatCurve} repeatable={repetible} busy={busy}/>
                <div className="clock-field"><label htmlFor="start-hour">Hora inicial</label><div className="start-hour">
                  <button type="button" aria-label="Media hora antes" title="Media hora antes" disabled={busy || startTime <= enHora(HORA_MINIMA)} onClick={()=>setStartTime(mediaHora(startTime, -1))}>◀</button>
                  <input id="start-hour" type="time" required value={startTime} onChange={e=>setStartTime(e.target.value)} disabled={busy}/>
                  <button type="button" aria-label="Media hora después" title="Media hora después" disabled={busy || startTime >= enHora(HORA_MAXIMA)} onClick={()=>setStartTime(mediaHora(startTime, 1))}>▶</button></div></div>
                <label className="clock-field" title="Velocidad del reloj simulado. Con «1 s = 10 min», cada segundo real son diez minutos de rueda; con «1 s = 15 min», un día entero dura unos 30 segundos si tu PC llega a analizarlo a ese ritmo. Con IA, el reloj espera a que termine cada corte: el día tarda lo que tarden las consultas."><span>Velocidad</span><select value={speed} onChange={e=>setSpeed(Number(e.target.value))} disabled={busy}>{VELOCIDADES.map(([n,t])=><option key={n} value={n}>{t}</option>)}</select></label>
                <label className="clock-field ending" title={conDiaReal ? "«Seguir al azar» conserva el saldo y las acciones. Lo ganado al azar se muestra aparte" : undefined}><span>Al terminar</span><select value={final} onChange={e=>setEnding(e.target.value as Ending)} disabled={busy}>
                  <option value="dia">Parar al final de cada día</option><option value="fin">{conDiaReal ? "Parar después del último día" : "Seguir hasta que la pares"}</option>
                  {conDiaReal && <option value="azar">Seguir al azar después del último día</option>}</select></label>
                <div className="clock-field clock-go"><BringDay recorded={recorded} busy={busy} done={(d)=>{setSource("fecha");setDay(d);}}/>
                  <button type="submit" className="btn-primary" title={status.simulation ? "Reemplaza la simulación actual" : undefined} disabled={busy || (conDiaReal && !elDia)}>{busy ? <Spinner label="Iniciando…"/> : status.simulation?"Nueva simulación":"Iniciar simulación"}</button></div>
                </div>
                <small className="clock-note" role="status">{recorded.note || planText(recorded.days, precios, elDia, final)}</small>
              </form>}
              {expanded==="agenda" && <div className="toolbar-content"><Agenda key={mode} steps={agendaSteps} real={mode==="real"} busy={busy} calibrate={()=>void calibrate()} updateGraphs={()=>void updateGraphs()}/></div>}
              {expanded==="settings" && <div className="toolbar-content"><SettingsPanel key={status.accountContext+(focusAI?":ia":focusIol?":iol":"")} context={status.accountContext} refresh={refresh} focusAI={focusAI} focusIol={focusIol}/></div>}
              {expanded==="calibration" && calibrable && <div className="toolbar-content"><CalibrationPanel key={status.accountContext+":"+mode+(status.simulation?.runId||"")+":"+selectedDay} context={status.accountContext} stamp={viewStamp} run={mode==="simulation"?status.simulation?.runId:undefined} days={savedDays} strategy={view?.strategy||viewStatus?.real.strategy||status.real.strategy}/></div>}
              {expanded==="news" && <div className="toolbar-content"><NewsPanel key={status.accountContext} status={status} refresh={refresh} openSettings={()=>{setFocusIol(false);setFocusAI(true);setExpanded("settings");}}/></div>}
            </div>
            {mode === "real" && <div className="real-status panel" role="status">
              <span className={"state-dot "+PHASE_DOT[status.real.phase]} aria-hidden="true"/>
              <span>{resting && status.real.connected && status.real.phase !== "error" ? "En reposo hasta el próximo día de bolsa, a las 8:00." : status.real.text}</span>
              {status.real.connected && <span className="pill">{quien(status.real.strategy)}</span>}
              {status.real.connected
                ? <button type="button" className="end" disabled={busy} title="La pausa detiene los análisis con precios reales de tu cuenta. Los precios se siguen guardando" onClick={()=>void pauseReal()}>{status.real.paused?"Reanudar":"Pausar"}</button>
                : <button type="button" className="end btn-primary" onClick={()=>{setFocusAI(false);setFocusIol(true);setExpanded("settings");}}>Conectar mi cuenta</button>}
            </div>}
            {mode === "real" && status.real.connected && !status.real.stamps.length && <>{!!status.dataAlerts?.length && <DataAlerts items={status.dataAlerts}/>}<IolStats iol={iol}/><CompaniesAlone key={status.accountContext} context={status.accountContext} account={iol.data}/></>}
            {(mode === "simulation" || status.real.stamps.length>0) && <>
            {(!viewData?.assets.length || page!==0) && journeyControl}
            {pastDay && !historical && !historyError && <div className="panel pad"><Spinner label="Recuperando jornada guardada…"/></div>}
            {viewData?.iaAlert && <div role="alert" className={"ia-alert "+viewData.iaAlert.kind}><b>{viewData.iaAlert.kind==="cuota"?"Sin cuota de Gemini":"Corte interrumpido"}</b> {viewData.iaAlert.text}</div>}
            {viewData && !viewData.assets.length && <p className="panel pad">Ninguna de las empresas que seguís tiene precios grabados ese día.</p>}
            {viewData && viewStatus && !!viewData.assets.length && <Proposals.Provider value={mode === "real"}><Panel key={status.accountContext + (vista(status).simulation?.runId || "preview") + ":" + (pastDay || "actual")} data={viewData} status={viewStatus} loaded={viewStamp} iol={iol} page={page} go={setPage} onView={setView} initialView={view} archived={!!pastDay} savedStamps={historical?.storedStamps} journeyControl={journeyControl} /></Proposals.Provider>}
            {viewData && mode === "simulation" && status.simulation && <div className="real-tables">
              <Closing key={status.simulation.runId+":"+selectedDay} context={status.accountContext} stamp={viewStamp} done={status.agenda.find(x=>x.key==="calibration")?.status} run={status.simulation.runId} view={view}/>
              <Holdings items={simHoldings(viewData)} simulated/>
            </div>}
            {viewData && mode === "real" && <div className="real-tables">
              {(!preparing || pastDay) && <Closing key={status.accountContext+":"+selectedDay} context={status.accountContext} stamp={viewStamp} done={status.realAgenda.find(x=>x.key==="calibration")?.status} view={view}/>}
              <Holdings items={viewData.holdings || []} positions={!pastDay&&iol.data?.syncedAt ? iol.data.positions : undefined}/>
            </div>}
            <div className="foot">
              {mode === "real" ? "Importes en ARS · Saldo, tenencias y órdenes de tu cuenta de IOL · Broker no envía órdenes a IOL"
                : "Importes en ARS · Escenarios independientes · Sin conexión a IOL · La pausa corresponde a tu cuenta"}
            </div>
            </>}
          </div>
        </>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
