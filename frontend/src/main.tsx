import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Asset = {
  symbol: string;
  name: string;
  kind: string;
  lots: { id: string; cost: number }[];
  prices: number[];
  volume: number[];
  average: (number | null)[];
  annual: number[];
  changes: (number | null)[];
};
type Order = {
  symbol: string;
  at: string;
  kind: string;
  side: string;
  lot: string;
  fill: string | null;
  target: number;
  reason: string;
  net: number | null;
};
type Cut = {
  assets: Asset[];
  orders: Order[];
  alerts: string[];
  available: number;
  cash: number;
  fees: number;
  reserved: number;
  realized: number;
  openResult: number;
};
type Status = {
  stamps: string[];
  revision: number;
  paused: boolean;
  online: boolean;
  inWindow: boolean;
  events: { at: number; id: number; source: string; text: string }[];
};
type Google = {
  accounts: {
    id: {
      initialize: (o: {
        client_id: string;
        nonce?: string;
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
async function api<T>(path: string, body?: object): Promise<T> {
  const r = await fetch("/api/" + path, {
    cache: "no-store",
    ...(body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Broker": "panel" },
          body: JSON.stringify(body),
        }
      : {}),
  });
  if (!r.ok) throw Error(String(r.status));
  return r.json();
}
const Brand = () => (
  <div className="brand">
    <span className="logo" />
    Broker
  </div>
);
type SetupConfig = { clientId: string; setupAvailable?: boolean; suggestedClientId?: string };
type SetupForm = { code: string; clientId: string; email: string };
let googleLoading: Promise<void> | undefined;
function loadGoogle(): Promise<void> {
  if (window.google) return Promise.resolve();
  if (!googleLoading) googleLoading = new Promise<void>((resolve,reject) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.onload = () => resolve();
    script.onerror = () => { script.remove(); googleLoading = undefined; reject(Error("Google no disponible")); };
    document.head.appendChild(script);
  });
  return googleLoading;
}
function Login({ refresh }: { refresh: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [config, setConfig] = useState<SetupConfig>();
  const [form, setForm] = useState<SetupForm>({code:"",clientId:"",email:""});
  const [challenge, setChallenge] = useState<{nonce:string; form:SetupForm}>();
  const [message, msg] = useState("Acceso privado · Solo titular habilitado");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true;
    api<SetupConfig>("auth/config").then(c => {
      if (!live) return;
      setConfig(c);
      setForm(f => ({...f, clientId:c.suggestedClientId || ""}));
      if (!c.clientId && !c.setupAvailable) msg("Acceso cerrado. Si falta configurar el titular, reiniciá Broker con iniciar.bat.");
    }).catch(() => msg("Sin conexión con el servidor."));
    return () => { live = false; };
  }, []);
  useEffect(() => {
    const client = config?.clientId || challenge?.form.clientId;
    if (!client) return;
    let live = true;
    loadGoogle().then(() => {
      if (!live || !ref.current || !window.google) return;
      const google = window.google.accounts.id;
      ref.current.replaceChildren();
      google.initialize({
        client_id: client,
        ...(challenge ? {nonce:challenge.nonce}:{}),
        callback: async c => {
          if (!live) return;
          setBusy(true);
          try {
            if (challenge) {
              await api("auth/setup/finish",{...challenge.form,credential:c.credential});
              // La primera autenticación usa el flujo normal, con el titular ya persistido.
              setChallenge(undefined);
              setForm({code:"",clientId:"",email:""});
              setConfig({clientId:client,setupAvailable:false});
              msg("Titular registrado. Continuá con Google para ingresar.");
            } else {
              await api("auth/google",{credential:c.credential});
              refresh();
            }
          } catch(e) {
            msg(String(e).includes("410") ? "Código vencido. Reiniciá Broker para obtener otro." :
                String(e).includes("409") ? "El titular ya está registrado. Recargá la página." :
                challenge ? "No se pudo registrar. Verificá que elegiste el correo indicado y que el Client ID es correcto." :
                String(e).includes("403") ? "Esta cuenta no tiene acceso a Broker. Probá con otra." : "No se pudo validar el acceso.");
          } finally { setBusy(false); }
        }
      });
      google.renderButton(ref.current,{theme:"outline",size:"large",text:"continue_with",locale:"es"});
    }).catch(() => msg("No se pudo conectar con Google. Recargá la página."));
    return () => { live=false; };
  },[config?.clientId,challenge]);
  async function start(e:React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const values = {code:form.code.trim(),clientId:form.clientId.trim(),email:form.email.trim()};
    try {
      const {nonce} = await api<{nonce:string}>("auth/setup/start",values);
      setChallenge({nonce,form:values});
      msg("Elegí en Google la misma cuenta que indicaste como titular.");
    } catch(e) {
      msg(String(e).includes("410") ? "Código vencido. Reiniciá Broker." :
          String(e).includes("409") ? "El titular ya está registrado. Recargá la página." :
          "Verificá el código de la consola, el Client ID web y el correo.");
    } finally {setBusy(false);}
  }
  const setup = !!config?.setupAvailable && !config.clientId;
  return <div className="wrap"><div className="login panel">
    <Brand/><h2>{setup ? "Configurá tu acceso" : "Ingresá a tu panel"}</h2>
    {setup && !challenge && <form className="setup-form" onSubmit={start}>
      <p>Creá un cliente OAuth de tipo web en <a href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noreferrer">Google Cloud</a>. Autorizá http://localhost y http://localhost:8000 como orígenes JavaScript.</p>
      <label>Client ID web<input required value={form.clientId} onChange={e=>setForm({...form,clientId:e.target.value})} placeholder="…apps.googleusercontent.com"/></label>
      <label>Correo del titular<input required type="email" value={form.email} onChange={e=>setForm({...form,email:e.target.value})}/></label>
      <label>Código de alta de la consola<input required type="password" autoComplete="off" value={form.code} onChange={e=>setForm({...form,code:e.target.value})}/></label>
      <button className="status" disabled={busy}>Vincular cuenta</button>
    </form>}
    {setup && challenge && <button disabled={busy} onClick={()=>{setChallenge(undefined);msg("Revisá los datos de alta.");}}>Cambiar datos</button>}
    <div ref={ref}/><p role="status">{message}</p>
  </div></div>;
}
function Marker({ o }: { o: Order }) {
  return (
    <span
      style={
        {
          "--c": o.side === "Compra" ? "var(--teal)" : "var(--blue)",
        } as React.CSSProperties
      }
      className={"mark " + (o.fill ? "" : "pending")}
    >
      {o.side[0]}
    </span>
  );
}
function Chart({
  a,
  orders,
  picked,
  pick,
}: {
  a: Asset;
  orders: Order[];
  picked?: Order;
  pick: (o: Order) => void;
}) {
  const [year, setYear] = useState(false),
    [avg, setAvg] = useState(true),
    [volume, setVolume] = useState(true),
    [w, width] = useState(400);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const r = new ResizeObserver(([e]) =>
      width(Math.max(200, e.contentRect.width)),
    );
    r.observe(ref.current!);
    return () => r.disconnect();
  }, []);
  const v = year ? a.annual : a.prices,
    targets = year ? [] : orders.filter((o) => !o.fill).map((o) => o.target);
  const showVolume = !year && volume;
  const floor = showVolume ? 176 : 212;
  const lo = Math.min(...v, ...targets),
    hi = Math.max(...v, ...targets);
  const x = (i: number) => 22 + (i * (w - 112)) / Math.max(1, v.length - 1),
    y = (n: number) => floor - ((floor - 32) * (n - lo)) / Math.max(1, hi - lo);
  const at = (o: Order) =>
    (Number(o.at.slice(0, 2)) * 60 + Number(o.at.slice(3)) - 630) / 5;
  const points = (p: (number | null)[]) =>
    p.map((n, i) => (n === null ? "" : x(i) + "," + y(n))).join(" ");
  const ticks =
    v.length === 1 ? [0] : [0, Math.floor((v.length - 1) / 2), v.length - 1];
  return (
    <>
      <div className="row">
        <div>
          <div className="sub">
            ADI · {a.symbol} / {a.kind}
          </div>
          <h2>
            {a.name}　{money(v[v.length - 1])}
          </h2>
        </div>
        <div className="tabs end">
          <button className={!year ? "on" : ""} onClick={() => setYear(false)}>
            Intradiaria
          </button>
          <button className={year ? "on" : ""} onClick={() => setYear(true)}>
            Anual
          </button>
        </div>
      </div>
      <div className="chart" ref={ref}>
        <svg
          className="plot"
          viewBox={"0 0 " + w + " 255"}
          role="img"
          aria-label={"Precios ficticios en pesos de " + a.name}
        >
          <defs>
            <linearGradient id="area" x2="0" y2="1">
              <stop stopColor="var(--teal)" stopOpacity=".21" />
              <stop offset="1" stopColor="var(--teal)" stopOpacity="0" />
            </linearGradient>
          </defs>
          {(hi === lo
            ? [lo]
            : [0, 1, 2, 3, 4].map((i) => lo + ((hi - lo) * i) / 4)
          ).map((n) => (
            <g key={n}>
              <path stroke="var(--edge)" d={"M10 " + y(n) + " H" + (w - 80)} />
              <text textAnchor="end" x={w - 2} y={y(n) + 4}>
                {money(n)}
              </text>
            </g>
          ))}
          <polygon
            fill="url(#area)"
            points={
              "22," +
              floor +
              " " +
              points(v) +
              " " +
              x(v.length - 1) +
              "," +
              floor
            }
          />
          <polyline
            points={points(v)}
            fill="none"
            stroke="var(--teal)"
            strokeWidth="2.3"
          />
          <circle
            cx={x(v.length - 1)}
            cy={y(v[v.length - 1])}
            r="3"
            fill="var(--teal)"
          />
          {!year && avg && (
            <polyline
              points={points(a.average)}
              stroke="var(--blue)"
              strokeDasharray="5 3"
              strokeWidth="1.6"
              fill="none"
            />
          )}
          {!year &&
            orders
              .filter((o) => !o.fill)
              .map((o) => (
                <path
                  key={o.at}
                  d={
                    "M" +
                    x(at(o)) +
                    " " +
                    y(v[at(o)]) +
                    " V" +
                    y(o.target) +
                    " H" +
                    (w - 80)
                  }
                  stroke="var(--gold)"
                  strokeDasharray="5 4"
                  fill="none"
                />
              ))}
          {showVolume &&
            a.volume.map((qty, i) => {
              const height = (32 * qty) / Math.max(...a.volume);
              return (
                <rect
                  key={i}
                  x={x(i) - 1}
                  width={Math.max(1, Math.min(7, (x(1) - x(0)) * 0.7))}
                  y={222 - height}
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
          {ticks.map((i, j) => (
            <text key={i} x={x(i)} y={246} textAnchor="middle">
              {year
                ? ["−1 año", "−6 m", "Corte"][j]
                : new Date((630 + i * 5) * 60000).toISOString().slice(11, 16)}
            </text>
          ))}
        </svg>
        {!year &&
          orders.map((o) => (
            <button
              key={o.at}
              className={"marker " + (o === picked ? "chosen" : "")}
              style={{ left: x(at(o)), top: y(v[at(o)]) }}
              aria-label={o.side + " " + o.at}
              onClick={() => pick(o)}
            >
              <Marker o={o} />
            </button>
          ))}
      </div>
      <div className="labels">
        <span className="pos">━ Precio</span>
        {!year && (
          <>
            <button
              className={avg ? "" : "off"}
              aria-pressed={avg}
              onClick={() => setAvg(!avg)}
            >
              ┄ Media de 5 barras
            </button>
            <button
              className={volume ? "" : "off"}
              aria-pressed={volume}
              onClick={() => setVolume(!volume)}
            >
              ▥ Volumen
            </button>
            {targets.map((t) => (
              <span key={t} className="warn">
                Objetivo {money(t)}
              </span>
            ))}
          </>
        )}
      </div>
      {!year && (
        <div className="row sub sep">
          Variación{" "}
          {a.changes.map((n, i) => (
            <span key={i}>
              {[15, 30, 60][i]} min{" "}
              <b className={n === null ? "" : n >= 0 ? "pos" : "neg"}>
                {percent(n)}
              </b>
            </span>
          ))}
        </div>
      )}
    </>
  );
}
function Panel({ data, status }: { data: Cut; status: Status }) {
  const [page, go] = useState(0),
    [symbol, choose] = useState("EDN"),
    [filter, setFilter] = useState(0),
    [q, search] = useState(""),
    [orderFilter, of] = useState(0),
    [selection, pick] = useState<Order>();
  const a = data.assets.find((x) => x.symbol === symbol)!;
  const orders = data.orders.slice().reverse(),
    specific = orders.filter((o) => o.symbol === symbol),
    selected = selection || specific[0];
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
  const companies = data.assets.filter(
    (x) =>
      (x.symbol + " " + x.name + " " + x.kind)
        .toLowerCase()
        .includes(q.trim().toLowerCase()) &&
      (!filter ||
        (filter === 1 && x.lots.length) ||
        (filter === 2 && !x.lots.length) ||
        (filter === 3 &&
          orders.some(
            (o) => o.symbol === x.symbol && !o.fill && o.side === "Compra",
          ))),
  );
  const counts = (side: string) =>
    orders.filter((o) => o.fill && o.side === side).length;
  function open(o: Order) {
    choose(o.symbol);
    pick(o);
    setFilter(0);
    search("");
    go(0);
  }
  function rows(items: Order[]) {
    return items.length ? (
      items.map((o) => (
        <button
          key={o.at}
          className={"event " + (!page && selected === o ? "on" : "")}
          onClick={() => open(o)}
        >
          <span>{o.at}</span>
          <Marker o={o} />
          <span>
            {page === 1
              ? o.symbol +
                " · " +
                data.assets.find((x) => x.symbol === o.symbol)?.kind +
                " · "
              : ""}
            {o.side} {o.kind.toLowerCase()} · {money(o.target)}
          </span>
          <span className={"state " + (o.fill ? "pos" : "warn")}>
            {o.fill ? "Ejecutada" : "Pendiente"}
          </span>
          {!page && selected === o && (
            <span className="detail">
              {o.reason}
              <small>
                Lote {o.lot} · 1 unidad ·{" "}
                {o.fill ? "Ejecución simulada " + o.fill : "Sin ejecución"}{" "}
                {o.net !== null ? "· Neto " + money(o.net) : ""}
              </small>
            </span>
          )}
        </button>
      ))
    ) : (
      <p className="sub pad">Sin órdenes para esta selección.</p>
    );
  }
  return (
    <>
      <nav className="row">
        {tabs(
          ["Jornada", "Órdenes", "Alertas · " + data.alerts.length, "Registro"],
          page,
          go,
        )}
      </nav>
      {page === 0 && (
        <>
          <div className="stats panel">
            {[
              [
                "Saldo disponible",
                money(data.available),
                "Inicio " + money(10000000),
              ],
              [
                "Neto realizado",
                money(data.realized),
                "Gastos " + money(data.fees),
              ],
              [
                "Resultado abierto",
                money(data.openResult),
                "Antes de gastos de salida",
              ],
              [
                "Órdenes ejecutadas",
                counts("Compra") + " C · " + counts("Venta") + " V",
                orders.filter((o) => !o.fill).length + " pendientes",
              ],
            ].map(([title, n, sub], i) => (
              <div key={title} className="stat">
                <div className="sub">{title}</div>
                <div
                  className={
                    "num " +
                    (i === 1 || i === 2
                      ? Number(i === 1 ? data.realized : data.openResult) < 0
                        ? "neg"
                        : "pos"
                      : "")
                  }
                >
                  {n}
                </div>
                <div className="sub">{sub}</div>
              </div>
            ))}
          </div>
          <div className="main">
            <aside className="panel">
              <div className="pad">
                <h3>Empresas</h3>
                <input
                  type="search"
                  value={q}
                  aria-label="Buscar empresa"
                  placeholder="Empresa, símbolo o tipo"
                  onChange={(e) => search(e.target.value)}
                />
                <div className="tabs" style={{ marginTop: 8 }}>
                  {tabs(
                    ["Todas", "Cartera", "Sin posición", "Compras pendientes"],
                    filter,
                    setFilter,
                  )}
                </div>
              </div>
              {companies.map((x) => (
                <button
                  key={x.symbol}
                  className={"company " + (symbol === x.symbol ? "on" : "")}
                  onClick={() => {
                    choose(x.symbol);
                    pick(undefined);
                  }}
                >
                  <span>
                    <b>{x.symbol}</b> <small>{x.kind}</small>
                    <span className="sub">
                      {x.lots.length
                        ? "En cartera · " + x.lots.length
                        : "Sin posición"}
                    </span>
                  </span>
                  <span className="end right">{money(x.prices.at(-1)!)}</span>
                </button>
              ))}
              {!companies.length && (
                <div className="pad sub">Sin coincidencias</div>
              )}
              <div className="pad sub">
                Saldo {money(data.cash)}
                <br />
                Reservado {money(data.reserved)}
              </div>
            </aside>
            <section className="panel pad">
              <Chart
                key={symbol}
                a={a}
                orders={specific}
                picked={selected}
                pick={pick}
              />
              <div className="sep">
                <h3>Decisiones del día</h3>
                <div className="sub">
                  {a.lots
                    .map((l) => "Lote " + l.id + " · Costo " + money(l.cost))
                    .join(" / ") || "Sin lotes abiertos"}
                </div>
                {rows(specific)}
              </div>
            </section>
          </div>
        </>
      )}
      {page === 1 && (
        <div className="panel pad sep">
          <div className="tabs">
            {tabs(
              ["Todas", "Ejecutadas", "Pendientes", "Compras", "Ventas"],
              orderFilter,
              of,
            )}
          </div>
          {rows(
            orders.filter(
              (o) =>
                [
                  true,
                  !!o.fill,
                  !o.fill,
                  o.side === "Compra",
                  o.side === "Venta",
                ][orderFilter],
            ),
          )}
        </div>
      )}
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
            <p>Sin incidencias simuladas.</p>
          )}
        </div>
      )}
      {page === 3 && (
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
function App() {
  const [status, setStatus] = useState<Status>(),
    [stamp, setStamp] = useState(""),
    [data, save] = useState<Cut>(),
    [message, msg] = useState(""),
    [busy, lock] = useState(false);
  const generation = useRef(0);
  function clear() {
    generation.current++;
    setStatus(undefined);
    save(undefined);
    setStamp("");
  }
  async function refresh() {
    const token = ++generation.current;
    try {
      const s = await api<Status>("status");
      if (token !== generation.current) return;
      setStatus(s);
      setStamp((old) => old || s.stamps[0]);
      msg("");
    } catch (e) {
      if (token === generation.current) {
        clear();
        msg(
          String(e).includes("401")
            ? ""
            : "Estado desconocido. Comprobá la conexión.",
        );
      }
    }
  }
  useEffect(() => {
    refresh();
    window.addEventListener("pageshow", refresh);
    window.addEventListener("pagehide", clear);
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener("pageshow", refresh);
      window.removeEventListener("pagehide", clear);
      window.removeEventListener("focus", refresh);
    };
  }, []);
  useEffect(() => {
    if (status) {
      const i = setInterval(refresh, 15000);
      return () => clearInterval(i);
    }
  }, [!!status]);
  useEffect(() => {
    if (!stamp) return;
    let live = true;
    save(undefined);
    api<Cut>("cut?stamp=" + encodeURIComponent(stamp))
      .then((x) => {
        if (live) save(x);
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
  }, [stamp]);
  async function action(exit = false) {
    if (!status || busy) return;
    if (
      !exit &&
      !status.paused &&
      !confirm(
        "¿Pausar Broker para todas las empresas? Las órdenes externas ya enviadas podrían seguir activas.",
      )
    )
      return;
    lock(true);
    try {
      if (exit) {
        await api("logout", {});
        clear();
      } else {
        await api("control", {
          paused: !status.paused,
          revision: status.revision,
        });
        await refresh();
      }
    } catch {
      await refresh();
      msg("No se confirmó la acción. Verificá el estado actual.");
    } finally {
      lock(false);
    }
  }
  return (
    <div id="bkr">
      {message && (
        <div role="alert" className="warn pad">
          {message}
        </div>
      )}
      {!status ? (
        <Login refresh={refresh} />
      ) : (
        <>
          <header className="bar">
            <Brand />
            <span className="demo">SIMULACIÓN · Datos ficticios</span>
            <button
              disabled={busy}
              className="end"
              onClick={() => action(true)}
            >
              Cerrar sesión
            </button>
          </header>
          <div className="wrap">
            <div className="row appstate">
              <b>{status.paused ? "En pausa" : "Agenda habilitada"}</b>
              <span className="sub">
                {status.online ? "Motor conectado" : "Sin señal del motor"} ·{" "}
                {status.inWindow ? "En horario de prueba" : "Fuera de horario"}
              </span>
              <button
                disabled={busy}
                className="end status"
                onClick={() => action()}
              >
                {status.paused ? "Reanudar Broker" : "Pausar Broker"}
              </button>
            </div>
            <div className="row" style={{ margin: "10px 0" }}>
              <h2>Resumen de la jornada</h2>
              <select
                className="end"
                aria-label="Consultar corte"
                value={stamp}
                onChange={(e) => setStamp(e.target.value)}
              >
                {status.stamps.map((s) => (
                  <option key={s} value={s}>
                    {human(s)}
                  </option>
                ))}
              </select>
            </div>
            {status.stamps[0] !== stamp && (
              <button
                className="flag"
                onClick={() => setStamp(status.stamps[0])}
              >
                Histórico · Ver último corte
              </button>
            )}
            {data && <Panel key={stamp} data={data} status={status} />}
            <div className="foot">
              Importes en ARS · Escenarios independientes · Sin conexión a IOL ·
              La pausa corresponde a la agenda actual
            </div>
          </div>
        </>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
