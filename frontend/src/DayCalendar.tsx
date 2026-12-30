import {useEffect, useId, useLayoutEffect, useRef, useState} from "react";
import {calendarDays, monthBounds, monthOf, shiftMonth} from "./calendarioJornadas";

const monthFormatter = new Intl.DateTimeFormat("es-AR", {month: "long", year: "numeric", timeZone: "UTC"});
const dateFormatter = new Intl.DateTimeFormat("es-AR", {weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC"});
const dateOf = (day: string) => new Date(day + "T12:00:00Z");

type Props = {
  days: readonly string[];
  selectedDay: string;
  label: string;
  /** Para qué se elige el día: «Elegir jornada del gráfico». */
  purpose: string;
  /** Qué tienen los días habilitados: «con historia guardada». */
  available: string;
  selectDay: (day: string) => void;
  id?: string;
  currentDay?: string;
  disabled?: boolean;
  /** Botón para dejar la fecha sin elegir. */
  clear?: string;
};

/** El único selector de fechas de Broker (decisiones 224 y 233). Solo deja elegir los días recibidos. */
export function DayCalendar({days, selectedDay, label, purpose, available, selectDay, id: triggerId, currentDay, disabled, clear}: Props) {
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState(monthOf(selectedDay));
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const calendar = useRef<HTMLDivElement>(null);
  const id = useId();
  const {first, last} = monthBounds(days);
  // Si el historial cambia, se mantiene el mes abierto dentro del rango disponible.
  const visible = first && month < first ? first : last && month > last ? last : month;
  const cells = calendarDays(visible, days);

  function close(restoreFocus = false) {
    setOpen(false);
    if (restoreFocus) trigger.current?.focus();
  }

  // Se dibuja por encima de todo: ni un recuadro ni una ventana lo recortan.
  useLayoutEffect(() => {
    const box = calendar.current;
    if (!open || !box) return;
    box.showPopover();
    const place = () => {
      const at = trigger.current?.getBoundingClientRect();
      if (!at) return;
      const width = document.documentElement.clientWidth, height = document.documentElement.clientHeight;
      const below = at.bottom + 5, above = at.top - 5 - box.offsetHeight;
      box.style.left = scrollX + Math.max(8, Math.min(at.left, width - box.offsetWidth - 8)) + "px";
      box.style.top = scrollY + (below + box.offsetHeight > height && above >= 0 ? above : below) + "px";
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const selected = calendar.current?.querySelector<HTMLButtonElement>("button[aria-pressed='true']");
    (selected || calendar.current?.querySelector<HTMLButtonElement>("button[data-day]:enabled") || calendar.current)?.focus({preventScroll: true});
    const outside = (event: PointerEvent | FocusEvent) => {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        trigger.current?.focus();
      }
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return <div className="day-calendar" ref={root}>
    <button className="day-calendar-trigger" id={triggerId} ref={trigger} type="button" disabled={disabled || !days.length}
      aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? id : undefined}
      aria-label={purpose + ": " + label}
      onClick={() => {
        if (open) close();
        else { setMonth(selectedDay ? monthOf(selectedDay) : last); setOpen(true); }
      }}>
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>
      </svg>
      <span>{label}</span><span aria-hidden="true" className="day-calendar-caret">⌄</span>
    </button>
    {open && <div className="day-calendar-popover" ref={calendar} id={id} role="dialog" popover="manual"
      aria-label={purpose} tabIndex={-1}>
      <div className="day-calendar-heading">
        <button type="button" disabled={!first || visible <= first} aria-label="Mes anterior"
          onClick={() => setMonth(shiftMonth(visible, -1))}>‹</button>
        <b aria-live="polite">{monthFormatter.format(dateOf(visible + "-01"))}</b>
        <button type="button" disabled={!last || visible >= last} aria-label="Mes siguiente"
          onClick={() => setMonth(shiftMonth(visible, 1))}>›</button>
      </div>
      <div className="day-calendar-grid" role="group" aria-label="Días del mes">
        {["Lu","Ma","Mi","Ju","Vi","Sá","Do"].map(d => <span key={d} className="day-calendar-weekday" aria-hidden="true">{d}</span>)}
        {cells.map((cell, i) => cell ? <button type="button" key={cell.day} data-day={cell.day}
          disabled={!cell.available} className={cell.day === selectedDay ? "on" : ""}
          aria-pressed={cell.day === selectedDay} aria-current={cell.day === currentDay ? "date" : undefined}
          aria-label={dateFormatter.format(dateOf(cell.day)) + (cell.available ? "" : " · No disponible")}
          title={cell.available ? undefined : "No disponible"}
          onClick={() => {
            if (!cell.available) return;
            close(true);
            selectDay(cell.day);
          }}>{cell.number}</button> : <span key={"empty-"+i} aria-hidden="true"/>)}
      </div>
      {clear && <button type="button" className="day-calendar-clear" disabled={!selectedDay}
        onClick={() => { close(true); selectDay(""); }}>{clear}</button>}
      <small className="day-calendar-note">Solo están habilitados los días {available}.</small>
    </div>}
  </div>;
}
