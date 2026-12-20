# Noticias nacionales e internacionales

> **Auditoría V1 (19/12/2026):** consultar [revisión del grafo de noticias](revision_grafo_noticias_v1.md) para las brechas comprobadas entre I-011 y el código actual, el orden de implementación y las pruebas de aceptación.

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

[Mapa de ideas](../ideas.md#registro-de-ideas) · [ADI](ADI.md) · [REA](REA.md)

## Propuesta I-007 · 2026-12-19

Buscar en medios argentinos e internacionales novedades relacionadas con las empresas en cartera y las que están en seguimiento como posibles compras. El propósito es aportar contexto al ADI y al resumen de noticias del REA.

Se propone usar Gemini mediante una clave de API para el barrido. La frecuencia de búsqueda se configura en minutos, independientemente del intervalo de análisis de precios. El valor inicial propuesto es 60 minutos. Si se cambia a 30, el barrido pasaría a realizarse cada media hora.

## Entrada del nivel dos

El nivel superior selecciona para cada empresa las noticias directas y las de su rubro, incluidas las sectoriales que afectan a la empresa aunque no la mencionen. Las entrega al nivel dos mediante un grafo de noticias como contexto para proyectar el precio junto con las señales técnicas.

La búsqueda de noticias y el análisis de precios tienen frecuencias independientes. Por ejemplo, si se analiza cada cinco minutos y se buscan noticias cada hora, los análisis intermedios reutilizan las últimas noticias disponibles. Para reproducir un corte histórico, usar únicamente las que estaban disponibles entonces.

## Grafo de noticias

[I-008](../ideas.md#registro-de-ideas) · Requisito aprobado el 19/12/2026. El nivel dos debe recibir un grafo que permita identificar acontecimientos que beneficien o perjudiquen a la empresa, directamente o mediante relaciones con empresas, sectores, proveedores, clientes, competidores o países, incluso si la noticia no menciona a la empresa. El impacto puede ser positivo, negativo o incierto. Las relaciones pueden ser comerciales, sectoriales, económicas, políticas o geográficas.

## Componente transversal de conocimiento financiero (Python)

I-011 · El nivel de noticias es independiente y paralelo a la jerarquía de análisis de precios. Mantiene un grafo persistente de conocimiento financiero, no un árbol estricto ni una lista de artículos. Python coordina la investigación mediante Gemini, la validación, deduplicación, persistencia y consulta. El ejecutor y la tecnología de almacenamiento quedan pendientes. El nivel tres consulta el grafo disponible y su cobertura sin disparar actualizaciones. El componente de históricos anuales consume los eventos corporativos verificados antes de normalizar las curvas; ver [ADI](ADI.md#componente-python-de-históricos-anuales-i-012). Quedan explícitamente pendientes el disparador de la primera generación y quién programa las actualizaciones posteriores.

### Entradas y contenido

- Último grafo persistido, incluso de días anteriores; si no existe, iniciar la carga histórica.
- Empresas en cartera y seguimiento, altas y bajas de interés, contexto sectorial, económico y político; configuración de frecuencia y cuotas.
- Información estructural: empresas e instrumentos, sectores, países, proveedores, clientes, competidores y relaciones vigentes, incluidas las indirectas.
- Información temporal: noticias, cambios directivos, restricciones comerciales, acontecimientos económicos, políticos y sociales, expectativas del mercado, balances y calendario de eventos futuros.
- Eventos corporativos: instrumento, tipo, fecha efectiva, factor de ajuste y fuentes verificadas; distinguir anuncios de eventos efectivos. No inferir splits a partir de caídas de precios.
- Cada acontecimiento conserva fuentes, estado de confirmación (hecho, rumor, estimación o declaración), fecha del hecho, publicación, incorporación al sistema y vigencia; empresas afectadas, dirección, intensidad y duración probable del impacto, distinguiendo estimaciones de hechos.

### Inicialización histórica progresiva

Al primer arranque y al incorporar empresas nuevas, planificar investigaciones históricas por empresa, sector, tema y período. Como referencia inicial propuesta, cubrir doce meses de eventos corporativos y noticias relevantes, y relaciones estructurales vigentes sin límite de antigüedad. Priorizar eventos necesarios para normalizar precios, cartera, seguimiento y contexto general. No recuperar indiscriminadamente todos los artículos.

Python administra una cola interna persistente con tareas pendientes, en curso, completadas y fallidas, reanudable tras reinicios o agotamiento de cuota. Respetar límites de solicitudes y tokens de Gemini y retomar al restablecerse el cupo. **Decisión 96:** completar el histórico de todos los ámbitos activos antes de habilitar el incremental; el histórico puede avanzar a cualquier hora. La propuesta anterior de distribuir carga histórica y novedades simultáneamente queda reemplazada. Registrar cobertura general, por empresa y categoría, calculada sobre tareas planificadas y completadas, no sobre todas las noticias existentes. Exponer avance y faltantes para futura interfaz y consumidores; permitir funcionamiento parcial con advertencias explícitas y sin dar por verificados ajustes desconocidos.

### Actualización y conservación

Tras completar el histórico, actualizar incrementalmente todos los días, incluidos sábados, domingos y feriados, dentro del rango configurable Desde/Hasta en hora ART (inicial 09:30–16:30, frecuencia inicial 60 minutos). Investigar empresas en seguimiento o con tenencias, rubros y relaciones relevantes. Continuar la ronda pendiente antes de comenzar otra; al vencer el intervalo recuperar desde el último corte registrado, sin huecos, sin acumular rondas fuera de horario ni mientras haya pendientes. El servicio es independiente de la bolsa y la pausa operativa. Según la decisión 98, el horario se evalúa con el reloj virtual en Simulación con una rueda iniciada y con el reloj real ART en Real (o sin rueda). Los cortes de cobertura, las fechas de los hechos y las fuentes siempre son reales. La frecuencia transcurrida se proyecta al reloj elegido, sin reiniciar las rondas al cambiar de hora. Si Broker estuvo apagado, reanuda dentro del horario. El indicador distingue consulta histórica, incremental, pendiente y fallida (decisiones 96–97). Propuesta adicional: revisión semanal de vigencia y relaciones. No reconstruir el grafo cada cinco minutos. Incorporar hechos nuevos, actualizar los existentes, vincular múltiples fuentes al mismo evento y conservar versiones y fechas para reconstruir cualquier corte sin información futura.

Distinguir seguimiento activo de conservación histórica. Cuando una empresa deja cartera y seguimiento, desactivar su investigación específica sin borrar nodos, eventos ni relaciones; mantener su relevancia indirecta para otras empresas activas y permitir reactivación. Archivar información temporal vencida sin perder trazabilidad; conservar relaciones estructurales mientras sean válidas. No fijar un límite arbitrario de noticias: seleccionar por relevancia y vigencia.

### Salidas y consumidores

- Subgrafo relevante por empresa y corte para el nivel dos, con noticias directas e indirectas, contexto histórico, expectativas, eventos futuros, cobertura y faltantes. El nivel superior puede solicitarlo sin regenerar el grafo completo.
- Eventos corporativos verificados para el normalizador Python: fecha, instrumento y factor. Contrastar con el proveedor de cotizaciones y evitar ajustes duplicados; validar si IOL entrega series ajustadas correctamente. Gemini no es fuente suficiente para aplicar un ajuste financiero.
- Estado de carga histórica, última actualización exitosa y cobertura para seguimiento operativo y futura interfaz.
- Contexto para REA y versiones históricas para calibración.

Quedan pendientes los contratos de entrada y salida, esquema de grafo, persistencia, fuentes verificadas, política concreta de vigencia, cuotas reales, validación de frecuencias y tratamiento de nuevas oportunidades. La programación diaria del grafo queda definida por la decisión 96. No se implementa código en esta etapa.

## Pendientes y alcance

- Validar la disponibilidad de búsqueda web y las cuotas gratuitas del modelo antes de implementar. Mantener credenciales y datos privados fuera del repositorio.
- I-006 asigna a la [IA local mediante Ollama](estrategias.md) la interpretación de resultados técnicos. La búsqueda de noticias con Gemini sigue siendo una propuesta aparte.

Las propuestas siguen sin priorizar. No se activaron consultas ni alertas.
