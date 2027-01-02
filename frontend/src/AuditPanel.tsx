import { DayCalendar } from "./DayCalendar";
import { useEffect, useState } from "react";

// Vista de lectura del log, no vuelve a calcular técnicas ni emite órdenes.
type Json = Record<string, unknown>;
type Api = <T>(path: string, body?: object, context?: string) => Promise<T>;
type Money = (n: number) => string;
type Rule = Json & {estado?: string};
type Technique = {tecnica: string; marco: string; version: string; estado: string; motivo?: string; parametros?: Json; resultado?: Json; cobertura?: Json};
type Order = {id: number; side: string; kind: string; state: string; qty: number; filled: number; limit_price: number | null; fills: {id:number; stamp:string; qty:number; price:number; fee:number}[]};
type AuditDecision = {
  origen: string; registro_id?: number; intencion: string; estado: string; accion?: string; motivo?: string;
  estrategia?: {id:string; version?:string}; proponente?: {nombre:string; version:string; precalculada?:boolean};
  precio_observado?: {precio?:number; hora?:string}; propuesta_original?: Json & {auditoria_reglas?: Record<string, Rule | number>};
  precio_limite?: number; equilibrio_informativo?:number; cantidad_propuesta?: number; cantidad_validada?: number; validacion?: string;
  vetos?: {codigo:string; motivo?:string}[]; calculos?: Json;
  nivel1?: Technique[] | null; nivel2?: {registro_id?:number; estado:string; motivo?:string; interprete?: {nombre:string; version:string}; escenario?: Json; insumos?: Json} | null;
  comparacion_elder?: {motor?:string; seleccionada:string|null; referencia:string; motivo:string; minimo_muestras:number; horizonte_min:number; alternativas: (Json & {oscilador:string; escenario?:Json; propuesta?:Json; plan?:Json; resolucion:string; resultado_posterior?:Json})[]; decision_final?:Json};
  cartera?: {saldo_disponible?: number; tope?: number[]; lotes?: unknown[]; ordenes_pendientes?: unknown[]};
  parametros?: Json; parametros_autor?: Json; ordenes?: Order[];
};
type AuditCutData = { stamp:string; symbol:string; strategy:string; cobertura:string; decisiones:AuditDecision[];
  hasta_ordenes:string; otros_autores:string[]; resumen_corte?: {resultado:string; evaluadas:number; previstas:number} };
const estado = (s?: string) => ({CUMPLE:"Cumple",NO_CUMPLE:"No cumple",NO_EVALUADO:"No evaluado",NO_APLICA:"No aplica",
  VALIDO:"Válida",OMITIDO:"Omitida",FALLIDO:"Fallida",APROBADA:"Aprobada",AJUSTADA:"Ajustada",VETADA:"Vetada"}[s || ""] || s || "Sin dato");
const labels: Record<string,string> = {pendiente:"Sin otra compra pendiente",D1:"Tres pantallas (señal de entrada)",horario:"Tiempo de rueda",G1:"Protección de lotes previos (G1)",saldo:"Saldo para cantidad",R1:"Riesgo máximo por operación (R1)",R2:"Pérdida mensual (R2)",cantidad_maxima:"Cantidad máxima configurada",marea:"Marea de una hora",onda:"Oscilador de diez minutos"};
const amount = (x: unknown, money: Money) => typeof x === "number" ? money(x) : "Sin dato";
const literal = (x: unknown) => x == null ? "Sin dato" : typeof x === "boolean" ? x ? "Sí" : "No" : typeof x === "object" ? JSON.stringify(x) : String(x);
function Fields({data}: {data: Json | undefined | null}) {
  if (!data || !Object.keys(data).length) return <p className="sub">Sin datos guardados.</p>;
  return <dl className="audit-fields">{Object.entries(data).map(([k,v])=><div key={k}><dt>{k.replaceAll("_"," ")}</dt><dd>{literal(v)}</dd></div>)}</dl>;
}
function Trace({d, money, until}: {d:AuditDecision; money:Money; until:string}) {
  const e = d.nivel2?.escenario, trace = d.propuesta_original?.auditoria_reglas;
  const elder = d.estrategia?.id === "elder";
  const stats = d.calculos;
  const original = d.origen === "original", vinculado = d.origen === "log_vinculado";
  const known = elder && d.intencion === "COMPRA" && e && "onda_activa" in e;
  return <div className="audit-trace">
    <div className="row"><b>{d.intencion === "COMPRA" ? "Compra" : "Venta"} · {d.accion || d.estado}</b><span className="chip">{original ? "Evidencia original" : vinculado ? "Log original vinculado" : "Resumen histórico"}</span></div>
    <p>{d.motivo || "Sin motivo guardado."}</p>
    <div className="sub">Autor: {d.estrategia?.id || "sin dato"} {d.estrategia?.version && "v"+d.estrategia.version}
      {d.proponente && " · N3 "+d.proponente.nombre+" v"+d.proponente.version+(d.proponente.precalculada ? " (precalculada)" : "")}
      {d.registro_id != null && " · Log #"+d.registro_id}</div>
    {!original && <p className="sub">{vinculado ? "Se recuperó el log mediante la orden vinculada. N1 u otros registros pueden faltar." : "No se conservaron los valores originales de N1/N2 para esta decisión."} No se reconstruyen con parámetros de hoy.</p>}
    {known && <div className="audit-checks">
      <div><span>1. Marea horaria</span><b>{literal(e.marea)} · {e.marea == null ? "Sin dato" : e.marea === "SUBE" ? "Cumple" : "No cumple"}</b></div>
      <div><span>2. Oscilador ({literal(e.oscilador_principal)})</span><b>{e.onda_activa === true ? "Señal válida" : e.onda_activa === false ? "Sin señal válida o dato ausente" : "Sin dato"}</b></div>
      <div><span>3. Gatillo calculado</span><b>{amount(e.gatillo,money)} · {e.gatillo == null ? "Sin dato" : "Condición, no ejecución"}</b></div>
    </div>}
    <div className="audit-checks">
      <div><span>Precio observado</span><b>{amount(d.precio_observado?.precio,money)}</b></div>
      <div><span>Precio propuesto</span><b>{amount(d.propuesta_original?.precio ?? d.precio_limite,money)}</b></div>
      <div><span>Stop propuesto</span><b>{amount(d.propuesta_original?.stop ?? e?.stop,money)}</b></div>
      <div><span>Saldo antes de decidir</span><b>{amount(d.cartera?.saldo_disponible,money)}</b></div>
      {d.cartera?.tope && <div><span>Capital en la empresa / tope</span><b>{amount(d.cartera.tope[1],money)} / {amount(d.cartera.tope[0],money)}</b></div>}
      {d.equilibrio_informativo != null && <div><span>Precio de venta de equilibrio (informativo)</span><b>{money(d.equilibrio_informativo)}</b></div>}
      <div><span>Cantidad propuesta / validada</span><b>{literal(d.cantidad_propuesta ?? d.propuesta_original?.cantidad)} / {literal(d.cantidad_validada)}</b></div>
      <div><span>Control común</span><b>{d.accion === "ESPERAR" && !d.vetos?.length && !d.propuesta_original?.precio ? "Sin orden para validar" : estado(d.validacion)}</b></div>
      <div><span>Neto esperado (informativo al comprar)</span><b className={typeof stats?.neto_esperado === "number" && stats.neto_esperado < 0 ? "neg" : ""}>{amount(stats?.neto_esperado,money)}</b></div>
      {stats?.perdida_maxima != null && <div><span>Pérdida máxima de este lote</span><b>{amount(stats.perdida_maxima,money)}</b></div>}
      {stats?.perdido_si_vende != null && <div><span>Pérdida del día si vende</span><b>{amount(stats.perdido_si_vende,money)}</b></div>}
      {stats?.balance_si_vende != null && <div><span>Balance diario si vende</span><b>{amount(stats.balance_si_vende,money)}</b></div>}
    </div>
    {!!d.vetos?.length && <div className="veto-box">{d.vetos.map((v,i)=><div key={i}><b>{v.codigo}</b> {v.motivo}</div>)}</div>}
    {trace && <details className="audit-details"><summary>Reglas de compra realmente evaluadas</summary>
      {Object.entries(trace).map(([k,v])=><div className="audit-rule" key={k}><div className="row"><b>{labels[k] || k}</b><span>{typeof v==="number" ? v : estado(v.estado)}</span></div>{typeof v !== "number" && v.estado !== "NO_EVALUADO" && <Fields data={Object.fromEntries(Object.entries(v).filter(([key])=>key!=="estado"))}/>}</div>)}
      <small className="sub">Los importes del detalle técnico están en centavos. G1 muestra el umbral que aplicó el motor, no una certificación de protección neta.</small>
    </details>}
    <details className="audit-details"><summary>Nivel 1 · técnicas y parámetros originales</summary>
      {d.nivel1 == null ? <p className="sub">{original && !d.nivel2 ? "N2 no intervino o no dejó evidencia; puede tratarse de una salida obligada." : "Evidencia original no disponible."}</p> : d.nivel1.map((t,i)=><details key={i}><summary>{t.tecnica} · {t.marco} · {estado(t.estado)}{t.version && " · v"+t.version}</summary>
        {t.motivo && <p className="sub">{t.motivo}</p>}<b>Resultado</b><Fields data={t.resultado}/><b>Parámetros</b><Fields data={t.parametros}/><b>Cobertura</b><Fields data={t.cobertura}/></details>)}
      <small className="sub">Los precios y costos del resultado técnico se expresan en centavos; los indicadores conservan su unidad original.</small>
    </details>
    <details className="audit-details"><summary>Nivel 2 · interpretación original{d.nivel2?.interprete ? " · "+d.nivel2.interprete.nombre+" v"+d.nivel2.interprete.version : ""}</summary>
      {d.nivel2 ? <><p>{d.nivel2.estado} {d.nivel2.motivo} {d.nivel2.registro_id != null && " · Log #"+d.nivel2.registro_id}</p><Fields data={d.nivel2.escenario}/><b>Insumos</b><Fields data={d.nivel2.insumos}/></> : <p className="sub">No consta una interpretación original en esta decisión.</p>}
    </details>
    {d.comparacion_elder && <details className="audit-details"><summary>Elder · comparación de las cuatro alternativas</summary>
      <p>{d.comparacion_elder.motivo} · Selección: {d.comparacion_elder.seleccionada || "ninguna"}{d.comparacion_elder.motor && " · Motor: "+d.comparacion_elder.motor}</p>
      <p className="sub">Evidencia de {d.comparacion_elder.horizonte_min} min; mínimo {d.comparacion_elder.minimo_muestras} muestras por alternativa para calcular esperanza neta. Resultados hipotéticos, no ejecuciones.</p>
      {d.comparacion_elder.alternativas.map(f=><details key={f.oscilador} className="audit-rule"><summary>{f.oscilador.replaceAll("_"," ")} · {literal(f.propuesta?.accion)} · esperanza {amount(f.esperanza_neta,money)}{f.seleccionada ? " · Seleccionada" : ""}</summary>
        <p>{f.resolucion}</p><Fields data={Object.fromEntries(Object.entries(f).filter(([k])=>!["escenario","propuesta","plan","resultado_posterior","resolucion","oscilador"].includes(k)))}/>
        <b>Propuesta</b><Fields data={f.propuesta}/><b>Plan económico (centavos)</b><Fields data={f.plan}/><b>Proyección N2</b><Fields data={f.escenario}/>
        {f.resultado_posterior && <><b>Resultado posterior · no conocido al decidir</b><Fields data={f.resultado_posterior}/></>}
      </details>)}<b>Resolución final del Nivel 4</b><Fields data={d.comparacion_elder.decision_final}/>
    </details>}
    <details className="audit-details"><summary>Nivel 3 · propuesta, controles, configuración y cartera</summary>
      <Fields data={d.propuesta_original && Object.fromEntries(Object.entries(d.propuesta_original).filter(([k])=>k!=="auditoria_reglas"))}/>
      <b>Control económico (centavos)</b><Fields data={stats}/><b>Cartera anterior a la decisión</b><Fields data={d.cartera}/>
      <b>Parámetros registrados</b><Fields data={d.parametros}/><b>Parámetros del autor</b><Fields data={d.parametros_autor}/>
    </details>
    {!!d.ordenes?.length && <details className="audit-details"><summary>Órdenes vinculadas y ejecuciones · hasta {until.slice(11)}</summary>
      <p className="sub">Desenlace al último corte guardado de esta jornada; no era información conocida al programar.</p>
      {d.ordenes.map(o=><div key={o.id} className="audit-rule"><b>Orden #{o.id} · {o.side} · {o.kind}</b><div className="sub">{o.state.replaceAll("_"," ").toLowerCase()} · ejecutada {o.filled} de {o.qty} · límite {amount(o.limit_price,money)}</div>
        {o.fills.map(f=><div key={f.id} className="sub">{f.stamp} · {f.qty} a {money(f.price)} · comisión {money(f.fee)}</div>)}</div>)}
    </details>}
  </div>;
}

export function AuditCut({api, money, context, run, symbol, stamp, strategy}: {api:Api; money:Money; context:string; run?:string; symbol:string; stamp:string; strategy:string}) {
  const key=[context,run,symbol,stamp,strategy].join("|");
  const [result,setResult]=useState<{key:string; data?:AuditCutData; error?:string}>();
  useEffect(()=>{
    let live=true;
    const q=new URLSearchParams({symbol,stamp,day:stamp.slice(0,10),strategy,...(run ? {runId:run} : {})});
    api<AuditCutData>("iol/decision-audit?"+q,undefined,context).then(data=>{if(live)setResult({key,data});},
      (error:Error)=>{if(live)setResult({key,error:error.message});});
    return ()=>{live=false;};
  },[key,api,context,run,symbol,stamp,strategy]);
  const current=result?.key===key ? result : undefined, d=current?.data;
  return <details className="audit-section" open>
    <summary><b>Auditoría de la decisión</b></summary>
    {!current ? <p className="sub">Consultando la evidencia guardada…</p> : current.error ? <p className="sub">{current.error}</p> : d && <>
      {d.resumen_corte && d.resumen_corte.resultado === "INTERRUMPIDO" && <p className="sub neg">Corte interrumpido: {d.resumen_corte.evaluadas} de {d.resumen_corte.previstas} evaluaciones registradas.</p>}
      {!d.decisiones.length ? <p className="sub">{d.otros_autores.length ? "Este corte tiene decisiones originales de otro autor; la comparación no es una operación de la corrida." :
        d.cobertura === "original" ? "No hay decisión registrada para esta empresa en este corte." : "No se conserva una decisión original para esta selección; su ausencia no certifica que no se haya evaluado."}</p> :
        d.decisiones.map((x,i)=><Trace key={i} d={x} money={money} until={d.hasta_ordenes}/>)}
    </>}
  </details>;
}
type Report = {
  desde:string; hasta:string; ultimo_corte:string;
  cobertura:{originales:number;solo_resumen:number;advertencia:string};
  resumen:{evaluaciones:number; acciones:Record<string,number>; motivos:Record<string,number>; ordenes_nuevas:number; ordenes_con_ejecucion:number; ejecuciones:number;
    saldo_final:{available:number; realized:number; openResult:number; fees:number; patrimonio_estimado:number}};
  dias:{day:string; evaluaciones:number; ejecuciones:number; patrimonio_variacion:number|null; cortes_originales:number;cortes_guardados:number}[];
};
const shown = (day: string) => day.split("-").reverse().join("/");
export function RunAudit({api, money, saveFile, context, run, days}: {api:Api; money:Money; saveFile:(blob:Blob,name:string)=>void; context:string; run:string; days:string[]}) {
  const [desde,setDesde]=useState(""), [hasta,setHasta]=useState(""), [result,setResult]=useState<Report>(), [busy,setBusy]=useState(false), [error,setError]=useState("");
  async function load() {
    setBusy(true); setError(""); setResult(undefined);
    try { const q=new URLSearchParams({runId:run,desde,hasta}); setResult(await api<Report>("simulation/audit?"+q,undefined,context)); }
    catch(e) { setError(e instanceof Error ? e.message : "No se pudo preparar el informe."); }
    finally {setBusy(false);}
  }
  const r=result?.resumen;
  return <section className="audit-section">
    <b>Informe de la simulación</b>
    <p className="sub">Todas las empresas y autores que realmente operaron. Si no elegís fechas, abarca toda la corrida guardada.</p>
    <div className="audit-range">
      <div><label htmlFor="audit-from">Desde</label><DayCalendar id="audit-from" days={days.filter(d=>!hasta || d<=hasta)} selectedDay={desde} label={desde ? shown(desde) : "Primera jornada"} purpose="Informe desde" available="guardados de esta corrida" clear="Desde la primera jornada" selectDay={d=>{setDesde(d);setResult(undefined);}} disabled={busy}/></div>
      <div><label htmlFor="audit-to">Hasta</label><DayCalendar id="audit-to" days={days.filter(d=>!desde || d>=desde)} selectedDay={hasta} label={hasta ? shown(hasta) : "Última jornada"} purpose="Informe hasta" available="guardados de esta corrida" clear="Hasta la última jornada" selectDay={d=>{setHasta(d);setResult(undefined);}} disabled={busy}/></div>
      <button type="button" className="btn-primary" disabled={busy || !!(desde && hasta && desde>hasta)} onClick={()=>void load()}>{busy?"Preparando…":"Preparar informe"}</button>
    </div>
    {error && <p className="sub neg">{error}</p>}
    {result && r && <>
      <p className="sub">Hasta {result.ultimo_corte} · {result.dias.length} jornadas · {result.cobertura.originales} decisiones con evidencia original y {result.cobertura.solo_resumen} solo con resumen.</p>
      <div className="audit-checks">
        <div><span>Evaluaciones</span><b>{r.evaluaciones}</b></div><div><span>Esperas</span><b>{r.acciones.ESPERAR || 0}</b></div>
        <div><span>Órdenes nuevas</span><b>{r.ordenes_nuevas}</b></div><div><span>Órdenes con ejecución</span><b>{r.ordenes_con_ejecucion}</b></div>
        <div><span>Ejecuciones (incluye parciales)</span><b>{r.ejecuciones}</b></div><div><span>Saldo disponible final</span><b>{amount(r.saldo_final.available,money)}</b></div>
        <div><span>Neto realizado acumulado</span><b>{amount(r.saldo_final.realized,money)}</b></div><div><span>Resultado de lotes abiertos</span><b>{amount(r.saldo_final.openResult,money)}</b></div>
        <div><span>Patrimonio final estimado</span><b>{amount(r.saldo_final.patrimonio_estimado,money)}</b></div><div><span>Comisiones acumuladas</span><b>{amount(r.saldo_final.fees,money)}</b></div>
      </div>
      <details className="audit-details"><summary>Motivos más frecuentes</summary>{Object.entries(r.motivos).slice(0,10).map(([motivo,n])=><div className="audit-rule" key={motivo}><b>{n}</b> · {motivo}</div>)}</details>
      <details className="audit-details"><summary>Por jornada</summary><div className="audit-day-list">{result.dias.map(d=><div className="audit-rule" key={d.day}><b>{d.day}</b><div className="sub">{d.evaluaciones} evaluaciones · {d.ejecuciones} ejecuciones · variación patrimonial {amount(d.patrimonio_variacion,money)} · evidencia original en {d.cortes_originales} de {d.cortes_guardados} cortes</div></div>)}</div></details>
      <p className="sub">{result.cobertura.advertencia} El resultado abierto no descuenta futuras comisiones de salida.</p>
      <button type="button" onClick={()=>saveFile(new Blob([JSON.stringify(result,null,2)],{type:"application/json;charset=utf-8"}),"broker-auditoria-"+result.desde+"-"+result.hasta+".json")}>Descargar informe integral</button>
      <small className="sub"> Incluye montos, órdenes y lotes simulados. No contiene datos de la cuenta real de IOL.</small>
    </>}
  </section>;
}
