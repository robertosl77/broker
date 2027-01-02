// Copiar y descargar usan la misma exportación completa de la cuenta.
export async function newsExport(context: string): Promise<Blob> {
  const response = await fetch("/api/news/export?full=true", {
    headers: {"X-Broker-Account": context}, credentials: "same-origin", cache: "no-store",
  });
  if (!response.ok) throw new Error("No se pudo exportar el grafo.");
  return response.blob();
}
