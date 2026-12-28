import assert from "node:assert/strict";
import test from "node:test";
import {acceptResult, visibleResult} from "../src/graficoTecnicas.ts";

const data = (stamp) => ({techniques: [], missing: ["x"], savedConfig: false, stamp,
  overlays: [{id: "stop", label: "Stop", points: [[0, 100]]}],
  oscillators: [{id: "est", label: "Estocástico", thresholds: [30, 70], series: [{label: "%K", points: [[0, 50]]}]}]});
const ok = (seq, scope = "GEV", strategy = "elder") => ({scope, strategy, seq, data: data(String(seq))});

test("al cambiar solo el corte se sigue viendo lo anterior", () => {
  assert.equal(visibleResult(ok(1), "GEV", "elder").data.stamp, "1");
});
test("una respuesta atrasada no pisa a la nueva", () => {
  assert.equal(acceptResult(ok(2), ok(1)).data.stamp, "2");
  assert.equal(acceptResult(ok(1), ok(2)).data.stamp, "2");
});
test("una falla conserva las curvas de la misma empresa y no las de otra", () => {
  const fail = {scope: "GEV", strategy: "elder", seq: 2, error: true};
  assert.equal(acceptResult(ok(1), fail).data.stamp, "1");
  assert.equal(acceptResult(ok(1), fail).error, true);
  assert.equal(acceptResult(ok(1, "AMAT"), fail).data, undefined);
});
test("otra empresa reserva el lugar sin curvas; otro autor empieza vacío", () => {
  const r = visibleResult(ok(1), "AMAT", "elder");
  assert.deepEqual(r.data.overlays[0].points, []);
  assert.deepEqual(r.data.oscillators[0].series[0].points, []);
  assert.equal(visibleResult(ok(1), "GEV-murphy", "murphy"), undefined);
});
