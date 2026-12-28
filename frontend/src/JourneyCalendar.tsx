import {useEffect, useId, useRef, useState} from "react";
import {calendarDays, monthBounds, monthOf, shiftMonth} from "./calendarioJornadas";

const monthFormatter = new Intl.DateTimeFormat("es-AR", {month: "long", year: "numeric", timeZone: "UTC"});
const dateFormatter = new Intl.DateTimeFormat("es-AR", {weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC"});
const dateOf = (day: string) => new Date(day + "T12:00:00Z");

type Props = {
  days: readonly string[];
  selectedDay: string;
  currentDay: string;
  label: string;
  selectDay: (day: string) => void;
};

export function JourneyCalendar({days, selectedDay, currentDay, label, selectDay}: Props) {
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

  useEffect(() => {
    if (!open) return;
    const selected = calendar.current?.querySelector<HTMLButtonElement>("button[aria-pressed='true']");
    (selected || calendar.current?.querySelector<HTMLButtonElement>("button[data-day]:enabled") || calendar.current)?.focus();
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

  return <div className="journey-calendar" ref={root}>
    <button className="journey-calendar-trigger" id="journey-day" ref={trigger} type="button"
      aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? id : undefined}
      aria-label={"Elegir jornada del gráfico: " + label}
      onClick={() => {
        if (open) close();
        else { setMonth(monthOf(selectedDay)); setOpen(true); }
      }}>
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>
      </svg>
      <span>{label}</span><span aria-hidden="true" className="journey-calendar-caret">⌄</span>
    </button>
    {open && <div className="journey-calendar-popover" ref={calendar} id={id} role="dialog"
      aria-label="Calendario de jornadas guardadas" tabIndex={-1}>
      <div className="journey-calendar-heading">
        <button type="button" disabled={!first || visible <= first} aria-label="Mes anterior"
          onClick={() => setMonth(shiftMonth(visible, -1))}>‹</button>
        <b aria-live="polite">{monthFormatter.format(dateOf(visible + "-01"))}</b>
        <button type="button" disabled={!last || visible >= last} aria-label="Mes siguiente"
          onClick={() => setMonth(shiftMonth(visible, 1))}>›</button>
      </div>
      <div className="journey-calendar-grid" role="group" aria-label="Días del mes">
        {["Lu","Ma","Mi","Ju","Vi","Sá","Do"].map(d => <span key={d} className="journey-calendar-weekday" aria-hidden="true">{d}</span>)}
        {cells.map((cell, i) => cell ? <button type="button" key={cell.day} data-day={cell.day}
          disabled={!cell.available} className={cell.day === selectedDay ? "on" : ""}
          aria-pressed={cell.day === selectedDay} aria-current={cell.day === currentDay ? "date" : undefined}
          aria-label={dateFormatter.format(dateOf(cell.day)) + (cell.available ? " · Con historia" : " · Sin historia guardada")}
          title={cell.available ? "Consultar jornada" : "Sin historia guardada"}
          onClick={() => {
            if (!cell.available) return;
            close(true);
            selectDay(cell.day);
          }}>{cell.number}</button> : <span key={"empty-"+i} aria-hidden="true"/>)}
      </div>
      <small className="journey-calendar-note">Solo están habilitados los días con historia guardada.</small>
    </div>}
  </div>;
}
