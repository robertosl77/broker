import {test} from "node:test";
import assert from "node:assert/strict";
import {calendarDays, monthBounds, shiftMonth} from "../src/calendarioJornadas.ts";

test("el calendario tiene un tamaño fijo y solo habilita fechas guardadas", () => {
  const days = calendarDays("2026-09", ["2026-09-28","2026-09-30","2026-10-01"]);
  assert.equal(days.length, 42);
  assert.equal(days[0], null); // 1 de septiembre de 2026: martes
  assert.equal(days[1].day, "2026-09-01");
  assert.deepEqual(days.filter(d=>d?.available).map(d=>d.day), ["2026-09-28","2026-09-30"]);
  assert.equal(days.find(d=>d?.day==="2026-09-29").available, false);
  assert.equal(days.filter(Boolean).length, 30);
});

test("meses sin historia no habilitan días, aunque existan meses anteriores y posteriores", () => {
  const saved=["2026-08-31","2026-10-02"];
  assert.deepEqual(monthBounds(saved), {first:"2026-08",last:"2026-10"});
  assert.equal(calendarDays("2026-09",saved).some(d=>d?.available),false);
});

test("al crecer el historial se habilitan exactamente las nuevas fechas", () => {
  const first = ["2026-09-28"];
  assert.equal(calendarDays("2026-09",first).filter(d=>d?.available).length,1);
  assert.equal(calendarDays("2026-09",[...first,"2026-09-29"]).filter(d=>d?.available).length,2);
});

test("navegación por año, febrero bisiesto y límites de días", () => {
  assert.equal(shiftMonth("2026-12",1),"2027-01");
  assert.equal(shiftMonth("2027-01",-1),"2026-12");
  assert.equal(calendarDays("2024-02",[]).filter(Boolean).length,29);
  assert.equal(calendarDays("2026-02",[]).filter(Boolean).length,28);
});
