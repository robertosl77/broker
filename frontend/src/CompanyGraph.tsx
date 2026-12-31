import {useEffect, useMemo, useRef, useState} from "react";

type Node = {id:string; label:string; kind:string};
type Evidence = {url:string|null; detail:string; status:string; observedAt:number};
type Edge = {from:string; to:string; type:string; evidence:Evidence[]; validFrom:string|null; validTo:string|null};
type Graph = {instrument:string; entity:string; identityVerified:boolean; identifiers:{cik?:string|null; wikidata?:string|null}; aliases:string[];
  nodes:Node[]; edges:Edge[]; filings:{form:string; date:string; url:string}[]; warnings:string[]; coverage:string; detail:string};
type Profile = {symbol:string; status:string; version:number; updatedAt:number|null; stale:boolean; data:Graph|null; detail:string};
export type Api = <T>(path:string, body?:object, context?:string)=>Promise<T>;
const TYPES:Record<string,string> = {represents:"Representa", classified_as:"Clasificación", produces:"Produce", distributes:"Distribuye", buys:"Compra", uses:"Utiliza",
  offers:"Ofrece producto/servicio", sells:"Vende", operates:"Actividad", regulated_by:"Regulada por", operates_in:"Opera en",
  country:"País", parent:"Matriz", subsidiary:"Subsidiaria", depends_on:"Depende de", depends_on_technology:"Depende de tecnología"};
const STATE:Record<string,string> = {missing:"Sin grafo", pending:"En cola", running:"Consultando fuentes", partial:"Perfil inicial", error:"Error de actualización"};
const date = (n:number) => new Intl.DateTimeFormat("es-AR",{dateStyle:"short",timeStyle:"short",timeZone:"America/Argentina/Buenos_Aires"}).format(new Date(n*1000));
const validLink=(url:string|null) => !!url && /^https:\/\//i.test(url);
export function GraphIcon() {
  return <svg viewBox="0 0 16 16" height="16" width="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.25"><path d="M5 5l6 2M5 5l1 6m5-4-5 4"/><circle cx="4" cy="4.5" r="2"/><circle cx="12" cy="7" r="2"/><circle cx="6" cy="12" r="2"/></svg>;
}

function GraphView({graph}: {graph:Graph}) {
  const [selected, choose] = useState(graph.entity);
  const [query, search] = useState("");
  const nodes = useMemo(()=>new Map(graph.nodes.map(n=>[n.id,n])),[graph]);
  const other = useMemo(()=>graph.nodes.filter(n=>n.id!==graph.entity&&n.id!==graph.instrument).sort((a,b)=>a.kind.localeCompare(b.kind)||a.label.localeCompare(b.label)),[graph]);
  const visible = other.filter(n=>(n.label+" "+n.kind).toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  const width=760, height=Math.max(250, visible.length*48+28), cy=Math.min(height/2,125);
  const coords=new Map<string,{x:number;y:number;w:number}>([[graph.instrument,{x:22,y:cy,w:115}],[graph.entity,{x:202,y:cy,w:185}],...visible.map((n,i)=>[n.id,{x:505,y:38+i*48,w:235}] as const)]);
  const connected=graph.edges.filter(e=>coords.has(e.from)&&coords.has(e.to));
  const picked=nodes.get(selected) || nodes.get(graph.entity);
  const relations=graph.edges.filter(e=>e.from===picked?.id||e.to===picked?.id);
  return <>
    <label className="cg-search">Filtrar nodos<input type="search" placeholder="Rubro, producto, empresa…" value={query} onChange={e=>search(e.target.value)}/></label>
    <div className="cg-diagram" tabIndex={0} aria-label="Grafo dirigido; desplazá para ver todas las relaciones">
      <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="group" aria-label="Relaciones empresariales">
        <defs><marker id="cg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10Z" fill="currentColor"/></marker></defs>
        {connected.map((e,i)=>{const a=coords.get(e.from)!,b=coords.get(e.to)!;const docs=e.evidence.some(v=>v.status!=="candidate");
          return <path key={i} d={`M${a.x+a.w} ${a.y} C${a.x+a.w+55} ${a.y},${b.x-55} ${b.y},${b.x} ${b.y}`} className={(docs?"cg-edge":"cg-edge candidate")+(e.from===selected||e.to===selected?" chosen":"")} fill="none" markerEnd="url(#cg-arrow)"><title>{TYPES[e.type]||e.type}</title></path>;})}
        {[nodes.get(graph.instrument),nodes.get(graph.entity),...visible].filter((n):n is Node=>!!n).map(n=>{const p=coords.get(n.id)!;return <g key={n.id} role="button" tabIndex={0} aria-label={n.label+" · "+n.kind} aria-pressed={selected===n.id} className={"cg-node "+(selected===n.id?"selected ":"")+(n.id===graph.entity?"root":"")} onClick={()=>choose(n.id)} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();choose(n.id);}}}>
          <title>{n.label}</title><rect x={p.x} y={p.y-19} width={p.w} height="38" rx="7"/><text x={p.x+8} y={p.y-1} className="cg-node-name">{n.label.length>(p.w<150?17:31)?n.label.slice(0,p.w<150?15:29)+"…":n.label}</text><text x={p.x+8} y={p.y+12} className="cg-node-kind">{n.kind}</text></g>;})}
      </svg>
    </div>
    <p className="sub cg-legend">Línea continua: relación documentada. Línea punteada: candidata por contrastar. Seleccioná un nodo para ver sus relaciones y fuentes.</p>
    <section className="cg-detail" aria-label="Detalle de nodo">
      <h3>{picked?.label} <small>{picked?.kind}</small></h3>
      {relations.length===0 && <p className="sub">Sin relaciones registradas.</p>}
      <ul>{relations.map((e,i)=><li key={i}>
        <b>{nodes.get(e.from)?.label} → {TYPES[e.type]||e.type} → {nodes.get(e.to)?.label}</b>
        {(e.validFrom||e.validTo)&&<small>Vigencia informada: {e.validFrom||"desconocida"} a {e.validTo||"sin fin informado"} (00 = precisión parcial)</small>}
        {e.evidence.map((v,j)=><div key={j}><span className={v.status==="candidate"?"warn":"sub"}>{v.status==="candidate"?"Candidata":"Documentada"}</span> · {v.detail} {validLink(v.url)&&<a href={v.url!} target="_blank" rel="noopener noreferrer">Fuente ↗</a>}</div>)}
      </li>)}</ul>
    </section>
    <details className="cg-meta"><summary>Identificadores y documentos</summary><p>CIK: {graph.identifiers.cik||"No disponible"} · Wikidata: {graph.identifiers.wikidata||"No disponible"}</p><p>Alias: {graph.aliases.join(", ")}</p>{graph.filings.map(f=><p key={f.url}>{f.form} · {f.date} {validLink(f.url)&&<a href={f.url} target="_blank" rel="noopener noreferrer">Informe ↗</a>}</p>)}</details>
  </>;
}

export function CompanyGraph({symbol,name,real,context,api,close}:{symbol:string;name:string;real:boolean;context:string;api:Api;close:()=>void}) {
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
      {error&&<p role="alert" className="warn">{error} <button type="button" onClick={()=>void load()}>Releer</button></p>}
      {!profile&&!error&&<p role="status">Cargando perfil…</p>}
      {profile&&<>
        <div className="cg-status"><div><b>{STATE[profile.status]||profile.status}{profile.stale?" · Desactualizado":""}</b><small>{profile.updatedAt? "Versión "+profile.version+" · "+date(profile.updatedAt)+" ART":"Todavía sin versión guardada"}</small></div>
          <button type="button" disabled={busy||pending} onClick={()=>void request()}>{pending?"En proceso…":profile.data?"Actualizar grafo":profile.status==="error"?"Reintentar":"Crear grafo"}</button></div>
        <p role="status" className={profile.status==="error"?"warn":"sub"}>{profile.detail}</p>
        {profile.data&&<><p className="sub">{profile.data.identityVerified?"Identidad contrastada":"Identidad candidata: no usar para inferir impactos"} · Cobertura económica parcial. No influye en operaciones.</p>
          {profile.data.warnings.map(w=><p key={w} className="warn">{w}</p>)}
          <GraphView key={profile.version} graph={profile.data}/>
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
