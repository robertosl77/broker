import assert from "node:assert/strict";
import test from "node:test";
import {onLine} from "../src/enLaLinea.ts";

// CSCO 14/12: 41.660 hasta las 11:35 (posición 13) y 42.580 a las 11:36 (13,2)
const csco = [[[12, 41660], [12.8, 41660], [13, 41660], [13.2, 42580], [13.4, 42580]]];
const near = (a, b) => a.forEach((x, k) => assert.ok(Math.abs(x - b[k]) < 1e-6, a + " ≠ " + b));

test("la compra que se cumplió con un salto queda donde la línea llega a ese precio", () => {
  near(onLine(csco, 13, 42580, 0.2), [13.2, 42580]);
});
test("si la línea cruza el precio dentro del minuto, queda en el cruce", () => {
  near(onLine(csco, 13, 42120, 0.2), [13.1, 42120]);
  near(onLine([[[5, 1100], [5.2, 1000]]], 5, 1050, 0.2), [5.1, 1050]);  // una venta con el precio bajando
});
test("si no lo toca, queda en el punto más cercano, siempre sobre la línea y sin salir del minuto", () => {
  near(onLine(csco, 12, 42580, 0.2), [12, 41660]);
  near(onLine(csco, 13, 50000, 0.2), [13.2, 42580]);
});
test("sin precio, el de la línea en ese momento", () => {
  near(onLine(csco, 13), [13, 41660]);
  near(onLine(csco, 13.1), [13.1, 42120]);
});
test("en un tramo sin precios no se inventa un lugar, y un salto en el mismo instante cuenta", () => {
  assert.equal(onLine([[[0, 10], [1, 10]], [[4, 20], [5, 20]]], 2, 15, 0.2), undefined);
  near(onLine([[[1, 10], [2, 10], [2, 30]]], 2, 30, 0.2), [2, 30]);
});
