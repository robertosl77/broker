# Noticias nacionales e internacionales

[Mapa de ideas](../ideas.md#registro-de-ideas) · [ADI](ADI.md) · [REA](REA.md)

## Propuesta I-007 · 2026-12-19

Buscar en medios argentinos e internacionales novedades relacionadas con las empresas en cartera y las que están en seguimiento como posibles compras. El propósito es aportar contexto al ADI y al resumen de noticias del REA.

Se propone usar Gemini mediante una clave de API para el barrido. La frecuencia de búsqueda se configura en minutos, independientemente del intervalo de análisis de precios. El valor inicial propuesto es 60 minutos. Si se cambia a 30, el barrido pasaría a realizarse cada media hora.

## Entrada del nivel dos

El nivel superior selecciona para cada empresa las noticias directas y las de su rubro, incluidas las sectoriales que afectan a la empresa aunque no la mencionen. Las entrega al nivel dos mediante un grafo de noticias como contexto para proyectar el precio junto con las señales técnicas.

La búsqueda de noticias y el análisis de precios tienen frecuencias independientes. Por ejemplo, si se analiza cada cinco minutos y se buscan noticias cada hora, los análisis intermedios reutilizan las últimas noticias disponibles. Para reproducir un corte histórico, usar únicamente las que estaban disponibles entonces.

## Grafo de noticias

[I-008](../ideas.md#registro-de-ideas) · Requisito aprobado el 19/12/2026. El nivel dos debe recibir un grafo que permita identificar acontecimientos que beneficien o perjudiquen a la empresa, directamente o mediante relaciones con empresas, sectores, proveedores, clientes, competidores o países, incluso si la noticia no menciona a la empresa. El impacto puede ser positivo, negativo o incierto. Las relaciones pueden ser comerciales, sectoriales, económicas, políticas o geográficas.

Quedan pendientes el diseño, construcción, actualización y almacenamiento del grafo. No se define todavía su formato ni el mecanismo de generación.

## Pendientes y alcance

- Validar la disponibilidad de búsqueda web y las cuotas gratuitas del modelo antes de implementar. Mantener credenciales y datos privados fuera del repositorio.
- I-006 asigna a la [IA local mediante Ollama](estrategias.md) la interpretación de resultados técnicos. La búsqueda de noticias con Gemini sigue siendo una propuesta aparte.

Las propuestas siguen sin priorizar. No se activaron consultas ni alertas.
