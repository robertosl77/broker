import {useEffect, useMemo, useRef, useState} from "react";

type Node = {id:string; label:string; kind:string};
type Evidence = {url:string|null; detail:string; status:string; observedAt:number};
type Edge = {from:string; to:string; type:string; evidence:Evidence[]; validFrom:string|null; validTo:string|null; origins?:{symbol:string;version:number;updatedAt:number|null;archived?:boolean}[]};
type Graph = {instrument:string; entity:string; identityVerified:boolean; identifiers:{cik?:string|null; wikidata?:string|null}; aliases:string[]; identityAliases?:{name:string;source:string;url?:string}[];
  nodes:Node[]; edges:Edge[]; filings:{form:string; date:string; url:string}[]; warnings:string[]; coverage:string; detail:string};
type SourceDiagnostic = {source:string;step:string;status:string;detail:string;query?:string;httpStatus?:number};
type LastAttempt = {at:number;status:string;sources:SourceDiagnostic[]};
type Profile = {lastAttempt?:LastAttempt|null;symbol:string; status:string; version:number; updatedAt:number|null; stale:boolean; data:Graph|null; detail:string};
export type Api = <T>(path:string, body?:object, context?:string)=>Promise<T>;
const TYPES:Record<string,string> = {represents:"Representa", classified_as:"Clasificación", produces:"Produce", distributes:"Distribuye", buys:"Compra", uses:"Utiliza",
  offers:"Ofrece producto/servicio", sells:"Vende", operates:"Actividad", regulated_by:"Regulada por", operates_in:"Opera en",
  country:"País", parent:"Matriz", subsidiary:"Subsidiaria", depends_on:"Depende de", depends_on_technology:"Depende de tecnología"};
const STATE:Record<string,string> = {missing:"Sin grafo", pending:"En cola", running:"Consultando fuentes", partial:"Perfil inicial vigente", incomplete:"Perfil incompleto", error:"Error de actualización"};
const date = (n:number) => new Intl.DateTimeFormat("es-AR",{dateStyle:"short",timeStyle:"short",timeZone:"America/Argentina/Buenos_Aires"}).format(new Date(n*1000));
const profileState=(status:string,stale:boolean)=>status==="partial"&&stale?"Perfil inicial desactualizado":
  (STATE[status]||status)+(stale?" · Desactualizado":"");
const DIAG_STATE:Record<string,string> = {ok:"Correcto",skipped:"No corresponde",no_match:"Sin coincidencia",ambiguous:"Coincidencias ambiguas",
  candidate:"Identidad candidata",http_error:"Error HTTP",timeout:"Tiempo agotado",connection_error:"Error de conexión",tls_error:"Error TLS",
  invalid_response:"Respuesta inválida",api_error:"Error de API",unavailable:"Error de procesamiento"};
function AttemptReport({symbol,attempt}:{symbol:string;attempt:LastAttempt}) {
  const [copied,setCopied]=useState("");
  const lines=[symbol+" · Último intento: "+date(attempt.at)+" ART · "+(STATE[attempt.status]||attempt.status),
    ...attempt.sources.map(d=>d.source+" / "+d.step+" · "+(DIAG_STATE[d.status]||d.status)+": "+d.detail+(d.query?" · Consulta: "+d.query:""))];
  async function copy() {
    try {await navigator.clipboard.writeText(lines.join("\n"));setCopied("Copiado");}
    catch {setCopied("No se pudo copiar; seleccioná el texto del diagnóstico.");}
  }
  return <details className="cg-diagnostics" open={attempt.status==="error"||attempt.status==="incomplete"}>
    <summary>Diagnóstico de fuentes · {date(attempt.at)} ART</summary>
    <p className="sub">Último intento finalizado, independiente de la versión guardada. No contiene claves ni datos de cartera.</p>
    {attempt.sources.length?<ul>{attempt.sources.map((d,i)=><li key={i}>
      <b>{d.source} · {d.step}</b><small className={["ok","skipped"].includes(d.status)?"sub":"warn"}>{DIAG_STATE[d.status]||d.status}</small>
      <div>{d.detail}{d.query&&<small>Consulta: {d.query}</small>}</div>
    </li>)}</ul>:<p className="sub">No hay detalles de fuente para este intento.</p>}
    <button type="button" onClick={()=>void copy()}>Copiar diagnóstico</button> <small role="status">{copied}</small>
  </details>;
}
const validLink=(url:string|null) => !!url && /^https:\/\//i.test(url);
export function GraphIcon() {
  return <svg viewBox="0 0 16 16" height="16" width="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.25"><path d="M5 5l6 2M5 5l1 6m5-4-5 4"/><circle cx="4" cy="4.5" r="2"/><circle cx="12" cy="7" r="2"/><circle cx="6" cy="12" r="2"/></svg>;
}

type GraphTarget = {symbol:string; name:string; archived:boolean; status:string; version:number; stale:boolean; linked:boolean; root:string|null; match:"identifier"|"name"};
type Neighborhood = {target?:GraphTarget|null;focus:string; nodes:Node[]; edges:Edge[]; profiles:number; scope:number; archivedScope?:number; archivedProfiles?:number};
const localNeighbors=(graph:{nodes:Node[];edges:Edge[]},node:Node):Neighborhood=>{
  const edges=graph.edges.filter(e=>e.from===node.id||e.to===node.id), ids=new Set([node.id,...edges.flatMap(e=>[e.from,e.to])]);
  return {focus:node.id,nodes:[node,...graph.nodes.filter(n=>n.id!==node.id&&ids.has(n.id))],edges,profiles:0,scope:0};
};
function historical(end:string|null) {
  if(!end||!/^\d{4}-\d{2}-\d{2}$/.test(end))return false;
  const [y,m,d]=end.split("-").map(Number);
  const latest=m===0?`${y}-12-31`:d===0?`${y}-${String(m).padStart(2,"0")}-${new Date(Date.UTC(y,m,0)).getUTCDate()}`:end;
  return latest<new Intl.DateTimeFormat("sv-SE",{timeZone:"America/Argentina/Buenos_Aires"}).format(new Date());
}

function NodeGraphAction({target,mode,context,api,onRequest,open}: {
  target:GraphTarget;mode:string;context:string;api:Api;onRequest:(p:Profile)=>void;open:()=>void
}) {
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const pending=target.status==="pending"||target.status==="running";
  async function request() {
    if(busy||pending)return;
    setBusy(true);setError("");
    try{onRequest(await api<Profile>("companies/graph?mode="+mode,{symbol:target.symbol},context));}
    catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  }
  return <div className="cg-status cg-node-action">
    <div><b>{target.name} ({target.symbol}) · {target.archived?"Archivada":"En seguimiento"}</b>
      <small>{profileState(target.status,target.stale)}{target.version?" · Versión "+target.version:""}</small>
      {target.match==="name"&&<small>Coincidencia por nombre en tu catálogo; no confirma identidad compartida.</small>}
      {target.root&&!target.linked&&<small>Perfil disponible por separado: todavía no se pudo vincular por identidad.</small>}
      {pending&&<small role="status">Se ampliará el grafo al terminar, si coincide la identidad.</small>}
      {error&&<small role="alert" className="warn">{error}</small>}
    </div>
    <div className="cg-node-actions">
      <button type="button" disabled={busy||pending} onClick={()=>void request()}>{busy||pending?"En proceso…":["error","incomplete"].includes(target.status)?"Reintentar":target.root?"Actualizar grafo":"Obtener grafo"}</button>
      {target.root&&!target.linked&&<button type="button" onClick={open}>Explorar perfil propio</button>}
    </div>
  </div>;
}

function GraphView({graph,symbol,mode,context,api}: {graph:Graph;symbol:string;mode:string;context:string;api:Api}) {
  const root=graph.nodes.find(n=>n.id===graph.entity)!;
  const [trail,setTrail]=useState<Node[]>([root]);
  const [view,setView]=useState(()=>localNeighbors(graph,root));
  const [query,search]=useState(""),[pending,setPending]=useState(true),[error,setError]=useState(""),[retry,setRetry]=useState(0);
  const focus=trail[trail.length-1];
  useEffect(()=>{
    let live=true;
    setPending(true);setError("");
    const params=new URLSearchParams({mode,symbol,node:focus.id});
    api<Neighborhood>("companies/graph/neighbors?"+params,undefined,context)
      .then(data=>{if(live){setView(data);setPending(false);}})
      .catch(()=>{if(live){setError("No se pudo ampliar con otros perfiles guardados.");setPending(false);}});
    return ()=>{live=false;};
  },[focus.id,mode,symbol,context,api,retry]);
  useEffect(()=>{
    if(pending||!view.target||!["pending","running"].includes(view.target.status))return;
    const t=setTimeout(()=>setRetry(n=>n+1),3000);
    return ()=>clearTimeout(t);
  },[view,pending,focus.id,retry]);
  function choose(node:Node) {
    if(node.id===view.focus)return;
    const idx=trail.findIndex(n=>n.id===node.id);
    setTrail(idx>=0?trail.slice(0,idx+1):[...trail,node]);search("");
    setView(localNeighbors({nodes:[...view.nodes,...graph.nodes.filter(n=>!view.nodes.some(v=>v.id===n.id))],edges:[...view.edges,...graph.edges.filter(e=>!view.edges.some(v=>v.from===e.from&&v.to===e.to&&v.type===e.type&&v.validFrom===e.validFrom&&v.validTo===e.validTo))]},node));
  }
  function goTo(index:number) {
    const node=trail[index];
    setTrail(trail.slice(0,index+1));search("");
    setView(localNeighbors(node.id===root.id?graph:view,node));
  }
  const nodes=useMemo(()=>new Map(view.nodes.map(n=>[n.id,n])),[view]);
  const picked=nodes.get(view.focus)||focus, relations=view.edges;
  const others=view.nodes.filter(n=>n.id!==view.focus&&(n.label+" "+n.kind).toLocaleLowerCase().includes(query.toLocaleLowerCase()))
    .sort((a,b)=>a.kind.localeCompare(b.kind)||a.label.localeCompare(b.label));
  const incoming=new Set(relations.filter(e=>e.to===view.focus).map(e=>e.from));
  const outgoing=new Set(relations.filter(e=>e.from===view.focus).map(e=>e.to));
  const left=others.filter(n=>incoming.has(n.id)&&!outgoing.has(n.id)), right=others.filter(n=>!left.includes(n));
  const width=820,height=Math.max(250,Math.max(left.length,right.length)*52+48),cy=Math.min(height/2,125);
  const coords=new Map<string,{x:number;y:number;w:number}>([[view.focus,{x:312,y:cy,w:196}],
    ...left.map((n,i)=>[n.id,{x:16,y:Math.max(30,cy-(left.length-1)/2*52)+i*52,w:220}] as const),
    ...right.map((n,i)=>[n.id,{x:584,y:Math.max(30,cy-(right.length-1)/2*52)+i*52,w:220}] as const)]);
  const connected=relations.filter(e=>coords.has(e.from)&&coords.has(e.to));
  const path=(e:Edge)=>{
    const a=coords.get(e.from)!,b=coords.get(e.to)!;
    if(e.from===e.to)return `M${a.x+60} ${a.y-19} C${a.x+54} ${a.y-65},${a.x+142} ${a.y-65},${a.x+136} ${a.y-19}`;
    const forward=b.x>a.x, x1=forward?a.x+a.w:a.x, x2=forward?b.x:b.x+b.w;
    const parallel=connected.filter(v=>v.from===e.from&&v.to===e.to),off=(parallel.indexOf(e)-(parallel.length-1)/2)*5;
    const reverse=connected.some(v=>v.from===e.to&&v.to===e.from);
    const dy=off+(reverse?(forward?-5:5):0), bend=(x2-x1)*.45;
    return `M${x1} ${a.y+dy} C${x1+bend} ${a.y+dy},${x2-bend} ${b.y+dy},${x2} ${b.y+dy}`;
  };
  return <>
    <div className="cg-navigation">
      <button type="button" disabled={trail.length===1} onClick={()=>goTo(trail.length-2)}>← Atrás</button>
      <button type="button" disabled={trail.length===1} onClick={()=>goTo(0)}>Inicio</button>
      <nav aria-label="Recorrido del grafo">{trail.map((n,i)=><span key={n.id}>{i>0&&" › "}{i===trail.length-1?<b>{picked.label}</b>:<button type="button" onClick={()=>goTo(i)}>{n.label}</button>}</span>)}</nav>
    </div>
    <label className="cg-search">Filtrar nodos<input type="search" placeholder="Rubro, producto, empresa…" value={query} onChange={e=>search(e.target.value)}/></label>
    <div className="cg-legend"><span><i className="cg-line"/> Documentada</span><span><i className="cg-line candidate"/> Candidata por contrastar</span><span><i className="cg-line historical"/> Histórica (fin informado)</span><small>Las flechas indican la dirección. Seleccioná un nodo para explorar su vecindad.</small></div>
    {pending?<p role="status" className="sub">Buscando relaciones guardadas…</p>:error?<p role="alert" className="warn">{error} <button type="button" onClick={()=>setRetry(n=>n+1)}>Reintentar</button></p>:<p className="sub">{view.profiles}/{view.scope} perfiles disponibles en seguimiento y archivo{view.archivedScope?` (${view.archivedProfiles||0}/${view.archivedScope} archivadas)`:""} · {relations.length} relaciones registradas. Sin consultas externas.</p>}
    <div className="cg-diagram" tabIndex={0} aria-label="Grafo dirigido; desplazá para ver todas las relaciones">
      <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="group" aria-label="Relaciones empresariales">
        <defs><marker id="cg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10Z" fill="context-stroke"/></marker></defs>
        {connected.map((e,i)=>{const docs=e.evidence.some(v=>v.status!=="candidate");return <path key={i} d={path(e)} className={(docs?"cg-edge":"cg-edge candidate")+(historical(e.validTo)?" historical":"")} fill="none" markerEnd="url(#cg-arrow)"><title>{TYPES[e.type]||e.type}{historical(e.validTo)?" · Histórica":""}</title></path>;})}
        {[picked,...left,...right].map(n=>{const p=coords.get(n.id)!;return <g key={n.id} role="button" tabIndex={0} aria-label={n.label+" · "+n.kind} aria-pressed={n.id===view.focus} className={"cg-node "+(n.id===view.focus?"selected ":"")+(n.id===root.id?"root":"")} onClick={()=>choose(n)} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();choose(n);}}}>
          <title>{n.label}</title><rect x={p.x} y={p.y-19} width={p.w} height="38" rx="7"/><text x={p.x+8} y={p.y-1} className="cg-node-name">{n.label.length>(p.w<200?23:27)?n.label.slice(0,p.w<200?21:25)+"…":n.label}</text><text x={p.x+8} y={p.y+12} className="cg-node-kind">{n.kind}</text></g>;})}
      </svg>
    </div>
    <section className="cg-detail" aria-label="Detalle de nodo">
      <h3>{picked.label} <small>{picked.kind}</small></h3>
      {view.target&&view.target.symbol!==symbol&&<NodeGraphAction key={view.focus+":"+view.target.symbol}
        target={view.target} mode={mode} context={context} api={api}
        onRequest={p=>{setView(old=>old.focus===view.focus&&old.target?.symbol===p.symbol?
          {...old,target:{...old.target,status:p.status,version:p.version,stale:p.stale}}:old);setRetry(n=>n+1);}}
        open={()=>{const t=view.target;if(t?.root)choose({id:t.root,label:t.name+" (perfil propio)",kind:"empresa"});}}/>}
      {!pending&&others.length===0&&<p className="sub">{query?"No hay nodos que coincidan con el filtro.":"No hay otros nodos vinculados en los perfiles consultados. No significa que no existan en el mundo real."}</p>}
      {relations.length===0 && <p className="sub">Sin relaciones registradas.</p>}
      <ul>{relations.map((e,i)=><li key={i}>
        <b>{nodes.get(e.from)?.label} → {TYPES[e.type]||e.type} → {nodes.get(e.to)?.label}</b>
        {historical(e.validTo)&&<small className="cg-history-label">Histórica · finalizó según la fecha informada</small>}
        {(e.validFrom||e.validTo)&&<small>Vigencia informada: {e.validFrom||"desconocida"} a {e.validTo||"sin fin informado"} (00 = precisión parcial)</small>}
        {!e.validTo&&<small>Sin fin informado; no confirma vigencia actual.</small>}
        {!!e.origins?.length&&<small>Perfiles: {e.origins.map(o=>o.symbol+(o.archived?" (archivada)":"")+" v"+o.version+(o.updatedAt?" · "+date(o.updatedAt):"")).join(" / ")}</small>}
        {e.evidence.map((v,j)=><div key={j}><span className={v.status==="candidate"?"warn":"sub"}>{v.status==="candidate"?"Candidata":"Documentada"}</span> · {v.detail} {v.observedAt>0&&<small>Consultada: {date(v.observedAt)}</small>} {validLink(v.url)&&<a href={v.url!} target="_blank" rel="noopener noreferrer">Fuente ↗</a>}</div>)}
      </li>)}</ul>
    </section>
    <details className="cg-meta"><summary>Identificadores y documentos de {root.label}</summary><p>CIK: {graph.identifiers.cik||"No disponible"} · Wikidata: {graph.identifiers.wikidata||"No disponible"}</p><p>Alias: {Array.from(new Set([...graph.aliases,...(graph.identityAliases||[]).map(a=>a.name)])).join(", ")}</p>{graph.identityAliases?.map((a,i)=><p key={i}>{a.name} · {a.source} {validLink(a.url??null)&&<a href={a.url!} target="_blank" rel="noopener noreferrer">Fuente ↗</a>}</p>)}{graph.filings.map(f=><p key={f.url}>{f.form} · {f.date} {validLink(f.url)&&<a href={f.url!} target="_blank" rel="noopener noreferrer">Informe ↗</a>}</p>)}</details>
  </>;
}

export function CompanyGraph({symbol,name,real,context,api,close,archived=false}:{symbol:string;name:string;real:boolean;context:string;api:Api;close:()=>void;archived?:boolean}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const [profile,setProfile]=useState<Profile>(),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const mode=real?"real":"simulation";
  const load=()=>api<Profile>("companies/graph?mode="+mode+"&symbol="+encodeURIComponent(symbol),undefined,context).then(p=>{setProfile(p);setError("");}).catch(e=>setError((e as Error).message));
  useEffect(()=>{const d=dialog.current;d?.showModal();void load();return()=>d?.close();},[]);
  const pending=profile?.status==="pending"||profile?.status==="running";
  useEffect(()=>{if(!pending)return;const t=setTimeout(()=>void load(),3000);return()=>clearTimeout(t);},[profile,pending,error]);
  async function request() {
    setBusy(true);setError("");
    try{setProfile(await api<Profile>("companies/graph?mode="+mode,{symbol},context));}
    catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  return <dialog ref={dialog} className="past-days cg-modal" aria-labelledby="cg-title" onCancel={e=>{e.preventDefault();close();}} onClick={e=>{if(e.target===dialog.current)close();}}>
    <div className="past-box">
      <header><h2 id="cg-title">{name} ({symbol}) · Grafo empresarial</h2><button type="button" aria-label="Cerrar grafo" onClick={close}>✕</button></header>
      {archived&&<p className="sub">Archivada · su grafo se conserva como conocimiento; no se reactiva su seguimiento bursátil.</p>}
      {error&&<p role="alert" className="warn">{error} <button type="button" onClick={()=>void load()}>Releer</button></p>}
      {!profile&&!error&&<p role="status">Cargando perfil…</p>}
      {profile&&<>
        <div className="cg-status"><div><b>{profileState(profile.status,profile.stale)}</b><small>{profile.updatedAt? "Versión "+profile.version+" · "+date(profile.updatedAt)+" ART":"Todavía sin versión guardada"}</small></div>
          <button type="button" disabled={busy||pending} onClick={()=>void request()}>{pending?"En proceso…":["error","incomplete"].includes(profile.status)?"Reintentar":profile.data?"Actualizar grafo":"Crear grafo"}</button></div>
        <p role="status" className={["error","incomplete"].includes(profile.status)?"warn":"sub"}>{profile.detail}</p>
        {profile.lastAttempt&&<AttemptReport key={profile.lastAttempt.at} symbol={symbol} attempt={profile.lastAttempt}/>}
        {!profile.lastAttempt&&["error","incomplete"].includes(profile.status)&&<p className="sub">No hay diagnóstico del intento anterior. Reintentá para registrarlo.</p>}
        {profile.data&&<><p className="sub">{profile.data.identityVerified?"Identidad contrastada":"Identidad candidata: no usar para inferir impactos"} · Cobertura económica parcial. No influye en operaciones.</p>
          {profile.data.warnings.map(w=><p key={w} className="warn">Versión guardada: {w}</p>)}
          <GraphView key={profile.version} graph={profile.data} symbol={symbol} mode={mode} context={context} api={api}/>
        </>}
      </>}
    </div>
  </dialog>;
}
type Source = {id:string;name:string;state:string;key:boolean|null;credential:{name:string;ending:string}|null};
function SourceKey({source,api,context,reload}:{source:Source;api:Api;context:string;reload:()=>Promise<void>}) {
  const [editing,edit]=useState(false),[name,setName]=useState(""),[key,setKey]=useState(""),[replace,setReplace]=useState(false),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const saved=source.credential;
  const ending=saved?.ending?" · termina en …"+saved.ending:"";
  const open=()=>{setName(saved?.name||source.name);setKey("");setReplace(!saved);setConfirm(false);setError("");edit(true);};
  async function save(erase=false) {
    setBusy(true);setError("");
    try {
      await api("companies/graph/sources/key"+(erase?"/delete":""),erase?{provider:source.id}:{provider:source.id,name,key:replace?key:null},context);
      setKey("");edit(false);setConfirm(false);await reload();
    } catch(e){setError((e as Error).message);}
    finally {setBusy(false);}
  }
  return <div className="ai-manager">
    {!editing&&<div className="ai-connection"><div className="ai-connection-info"><b>{saved?.name||"Sin clave"}</b><small>{saved?source.name+ending+" · sin comprobación de conexión":source.name}</small></div>
      <div className="ai-connection-actions"><button type="button" disabled={busy} onClick={open}>{saved?"Cambiar":"Cargar API key"}</button>{saved&&<button type="button" className="ai-danger" disabled={busy} onClick={()=>setConfirm(true)}>Eliminar</button>}</div>
      {confirm&&<div className="ai-delete"><span>¿Eliminar esta clave?</span><button type="button" disabled={busy} onClick={()=>setConfirm(false)}>Cancelar</button><button type="button" disabled={busy} className="ai-danger" onClick={()=>void save(true)}>Confirmar</button></div>}</div>}
    {editing&&<form className="ai-form" onSubmit={e=>{e.preventDefault();void save();}}>
      <div className="ai-form-grid"><label>Nombre<input required maxLength={60} value={name} disabled={busy} onChange={e=>setName(e.target.value)}/></label>
        {!replace&&saved?<div className="ai-saved-key"><span>API key</span><div><span>Guardada{ending}</span><button type="button" disabled={busy} onClick={()=>setReplace(true)}>Reemplazar</button></div></div>:<label>API key<input type="password" autoComplete="new-password" required value={key} disabled={busy} onChange={e=>setKey(e.target.value)}/>{saved&&<button type="button" disabled={busy} onClick={()=>{setReplace(false);setKey("");}}>Conservar clave guardada</button>}</label>}
      </div><div className="ai-form-actions"><button type="button" disabled={busy} onClick={()=>{edit(false);setKey("");}}>Cancelar</button><button type="submit" className="ai-primary" disabled={busy}>Guardar</button></div>
    </form>}
    {error&&<p role="alert" className="warn">{error}</p>}
  </div>;
}
export function CompanyGraphSources({context,api}:{context:string;api:Api}) {
  const [sources,setSources]=useState<Source[]>();
  const [error,setError]=useState("");
  const load=()=>api<{sources:Source[]}>("companies/graph/sources",undefined,context).then(r=>{setSources(r.sources);setError("");}).catch(()=>setError("No se pudieron leer las fuentes."));
  useEffect(()=>{void load();},[context]);
  return <details className="accordion owner"><summary><span className="accordion-title"><b>Fuentes empresariales</b><small>Identificación y grafo de empresas</small></span></summary>
    {error&&<p className="warn">{error}</p>}
    <ul className="cg-sources">{sources?.map(s=><li key={s.id}><b>{s.name}</b><span>{s.state==="active"?"Activa":s.state==="reference"?"Referencia documental":"Pendiente de integrar"} · {s.key===false?"Sin API key":s.key===true?"API key":"Acceso por verificar"}</span>{s.key===true&&s.state==="active"&&<SourceKey source={s} api={api} context={context} reload={load}/>}</li>)}</ul>
    <p className="sub">Las fuentes iniciales son públicas. Las claves de fuentes autenticadas se guardan cifradas y solo se muestra su terminación, como en GNews.</p>
  </details>;
}
