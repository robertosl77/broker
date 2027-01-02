import assert from "node:assert/strict";
import test from "node:test";
import { newsExport } from "../src/newsExport.ts";

test("la exportación para copiar o descargar mantiene todo el JSON y la cuenta", async (t) => {
  const json = JSON.stringify({ graph: { nodes: [{ label: "Energía" }], edges: [], sources: [] }, acquisition: { stored: 1 } });
  const request = t.mock.method(globalThis, "fetch", async () => new Response(json, { headers: { "Content-Type": "application/json" } }));
  const copied = await (await newsExport("cuenta-prueba")).text();
  const downloaded = await newsExport("cuenta-prueba");
  assert.equal(copied, await downloaded.text());
  assert.equal(copied, json);
  assert.equal(downloaded.type, "application/json");
  for (const call of request.mock.calls) {
    assert.deepEqual(call.arguments, ["/api/news/export?full=true", {
      headers: {"X-Broker-Account": "cuenta-prueba"}, credentials: "same-origin", cache: "no-store",
    }]);
  }
});

test("una sesión vencida no exporta ni copia el mensaje de error", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response('{"detail":"Unauthorized"}', { status: 401 }));
  await assert.rejects(newsExport("cuenta-prueba"), /No se pudo exportar/);
});
