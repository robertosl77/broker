# Noticias nacionales e internacionales

[Mapa de ideas](../ideas.md#registro-de-ideas) · [ADI](ADI.md) · [REA](REA.md)

## Propuesta I-007 · 2026-12-19

Buscar en medios argentinos e internacionales novedades relacionadas con las empresas en cartera y las que están en seguimiento como posibles compras. El propósito es aportar contexto al ADI y al resumen de noticias del REA.

Se propone usar Gemini mediante una clave de API para el barrido. La frecuencia de búsqueda se configura en minutos, independientemente del intervalo de análisis de precios. El valor inicial propuesto es 60 minutos. Si se cambia a 30, el barrido pasaría a realizarse cada media hora.

## Pendientes y alcance

- Validar la disponibilidad de búsqueda web y las cuotas gratuitas del modelo antes de implementar. Mantener credenciales y datos privados fuera del repositorio.
- I-006 asigna a la [IA local mediante Ollama](estrategias.md) la interpretación de resultados técnicos. La búsqueda de noticias con Gemini sigue siendo una propuesta aparte.

Las propuestas siguen sin priorizar. No se activaron consultas ni alertas.
