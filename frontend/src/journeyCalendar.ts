// Las fechas de las jornadas son días civiles ISO (sin conversión a zona horaria).
export type CalendarDay = {day: string; number: number; available: boolean};

export const monthOf = (day: string) => day.slice(0, 7);

export function shiftMonth(month: string, delta: number): string {
  const [year, number] = month.split("-").map(Number);
  const index = year * 12 + number - 1 + delta;
  return String(Math.floor(index / 12)).padStart(4, "0") + "-" + String(index % 12 + 1).padStart(2, "0");
}

export function monthBounds(days: readonly string[]) {
  const months = days.map(monthOf).sort();
  return {first: months[0] || "", last: months.at(-1) || ""};
}

export function calendarDays(month: string, days: readonly string[]): (CalendarDay | null)[] {
  const [year, number] = month.split("-").map(Number);
  // La grilla comienza el lunes, como el calendario comercial local.
  const offset = (new Date(Date.UTC(year, number - 1, 1)).getUTCDay() + 6) % 7;
  const length = new Date(Date.UTC(year, number, 0)).getUTCDate();
  const available = new Set(days);
  return Array.from({length: 42}, (_, i) => {
    const n = i - offset + 1;
    if (n < 1 || n > length) return null;
    const day = month + "-" + String(n).padStart(2, "0");
    return {day, number: n, available: available.has(day)};
  });
}
