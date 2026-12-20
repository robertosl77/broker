# Decisiones de Broker

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](fichas/informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-039:** [contrato de estrategia global](fichas/estrategia_global.md). Una estrategia operativa para toda la aplicación; ninguna asignación por empresa o lote. Las referencias históricas incompatibles quedan superadas.

> **Vigencia I-038:** la coexistencia de objetivos de compra y venta está aprobada; la emisión simultánea depende de IOL y controles comunes. Ver decisión I-038 al final.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](fichas/contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

[Reglas vigentes](../AGENTS.md) · [Issue inicial](https://github.com/robertosl77/broker/issues/1)

## 2026-12-19 | Registro del trabajo

Se aprueba la distribución de información definida en AGENTS.md para poder retomar una tarea sin depender de una conversación. Cada cambio de método debe actualizar también el índice y conservar la decisión anterior. Los registros privados quedan en Drive.

## 2026-12-19 | Control de producción

> Antecedente histórico. I-047 reemplaza las aprobaciones previas para integrar en `develop`.

El titular conserva el control exclusivo de main. Toda tarea parte de develop en una rama propia y se prueba allí. El titular revisa la rama antes del PR. Solo su aprobación expresa de la rama habilita abrir o reabrir un PR a develop, incluso en borrador. Así el titular puede pedir ajustes antes de iniciar la integración. Esto incluye la documentación. Solo el titular fusiona a producción. La protección técnica de main se verifica por separado.

Para nuevas decisiones, agregá fecha, acuerdo, motivo, referencias y decisión reemplazada, si corresponde.

## 2026-12-19 | Agrupar ideas antes de definir objetivos

Para conservar aportes en cualquier orden se adopta un [mapa de afinidad con fichas por bloque](ideas.md). El asistente agrupa los aportes y señala dependencias y dudas. El titular valida las prioridades y los objetivos. Las tareas se derivan según el [procedimiento de ideas](procedimientos/ideas.md). La planilla sigue siendo la fuente operativa. Su eventual reemplazo queda abierto. El desarrollo de la aplicación requiere una confirmación posterior.

## 2026-12-19 | Proyectar antes de elegir la modalidad

El ADI debe [estimar el recorrido y su horizonte](fichas/proyeccion.md) antes de comparar alternativas de operación. El precio final por sí solo omite los posibles rebotes intermedios. Conservar la estimación para la [calibración diaria](fichas/calibracion.md).

## 2026-12-19 | Técnicas de análisis en Python y selección por configuración

Todas las técnicas seleccionadas para fundamentar decisiones se implementarán en Python. Cada técnica tendrá su propio archivo y clase. El cálculo técnico queda a cargo de Python, sin delegarlo en la IA. Esto permite reproducir y auditar cada resultado por separado.

El componente que invocará las técnicas debe permitir incorporar nuevos módulos compatibles y habilitar o deshabilitar cada técnica por configuración, sin editar las demás. Si los registros y la auditoría muestran que una técnica aporta poco, se podrá desactivar sin eliminar el código ni los resultados históricos. El diseño del componente queda pendiente.

Ver [funcionamiento de las técnicas en el ADI](fichas/ADI.md#técnicas-en-python).

## 2026-12-19 | Análisis en vivo y revisión histórica

Todas las técnicas Python deben poder analizar tanto un intervalo en curso hasta el corte actual como uno ya cerrado. El [ADI](fichas/ADI.md#análisis-por-intervalo) debe permitir revisar al cierre las cuatro modalidades de decisión, sus horas y precios sobre la curva intradiaria, distinguiendo decisiones y ejecuciones. Esto permite calibrar con el contexto que existía al decidir.

## 2026-12-19 | Estrategias intercambiables (comparación por empresa; vigencia global según I-039)

Se define el papel del componente pendiente. Python coordina las técnicas y el modelo local mediante Ollama interpreta sus JSON según la [estrategia configurada](fichas/estrategias.md). El objetivo de esta capa es estimar el próximo precio y su horizonte para una empresa. La [calibración](fichas/calibracion.md) permite comparar la estrategia Roberto–ChatGPT, la basada en Murphy y las futuras sobre el mismo corte, sin alterar el registro original.

## 2026-12-19 | Orden permanente de trabajo

Se conserva el [orden de análisis](fichas/controles.md#orden-permanente-de-análisis) de la planilla para la futura aplicación: primero ventas, después compras y por último búsqueda de nuevas oportunidades. La frecuencia se define por separado. El nivel superior conserva la identificación de la empresa para vincular cada proyección con su instrumento.

## 2026-12-19 | Noticias para la proyección individual

El nivel dos recibe [noticias de la empresa y de su sector](fichas/noticias.md) seleccionadas por el nivel superior. Ollama las interpreta junto con los resultados técnicos. La frecuencia de búsqueda se configura por separado de los cortes de análisis. Al comparar estrategias, todas reciben las mismas noticias disponibles al corte.

## 2026-12-19 | Grafo de noticias como entrada del nivel dos

Se amplía la decisión anterior sobre noticias para la proyección individual: el nivel dos deberá recibir un [grafo de noticias](fichas/noticias.md#grafo-de-noticias) y no una mera lista de artículos. Su propósito es identificar impactos positivos, negativos o inciertos sobre la empresa, directos o indirectos a través de relaciones. El diseño, construcción, actualización y almacenamiento del grafo quedan pendientes del bloque Noticias. Se conserva la disponibilidad al corte y la igualdad de entradas entre estrategias. Ver I-008.

## 2026-12-19 | Contexto histórico configurable y normalización de precios

El nivel dos podrá considerar la curva de los últimos doce meses junto con la intradiaria, las técnicas Python y el grafo de noticias, aunque el horizonte de proyección siga siendo intradiario. El análisis anual se habilita o deshabilita por configuración, independientemente de las técnicas. Para comparar estrategias se conserva la configuración de cada corte. La curva histórica utilizada debe estar previamente normalizada por eventos corporativos para ser comparable con la cotización de referencia. La normalización no es opcional para los datos utilizados. Se conservan datos originales y ajustados, factores y fechas de ajuste, evitando ajustes duplicados. Quedan pendientes las técnicas por horizonte, el proveedor y la ubicación jerárquica del componente normalizador. Ver [ADI](fichas/ADI.md#contexto-histórico-y-normalización), [Estrategias](fichas/estrategias.md) e I-009 e I-010. Esta decisión corresponde a la futura aplicación y no modifica la planilla vigente.

## 2026-12-19 | Grafo persistente transversal de conocimiento financiero

Se amplía I-008 mediante I-011: el [componente Python de noticias](fichas/noticias.md#componente-transversal-de-conocimiento-financiero-python) opera en paralelo a la jerarquía de precios, conserva el grafo entre días y lo actualiza incrementalmente con Gemini. Inicializa el histórico progresivamente mediante cola persistente y límites de cuota, reservando capacidad para novedades y exponiendo cobertura. Distingue información estructural y temporal, seguimiento activo y archivo histórico; desactivar una empresa no elimina sus relaciones ni su utilidad indirecta. Proporciona subgrafos por empresa y corte para proyección y eventos corporativos verificados para normalización, con trazabilidad temporal y fuentes. Las frecuencias y períodos propuestos, cuotas, ejecutor, almacenamiento y contratos quedan pendientes de definición técnica. No modifica la planilla vigente ni autoriza implementación.

## 2026-12-19 | Históricos anuales independientes y orden de dependencias

I-012 amplía I-010 e I-011. El [componente Python de históricos anuales](fichas/ADI.md#componente-python-de-históricos-anuales-i-012) obtiene de IOL, normaliza con eventos corporativos verificados del grafo y persiste curvas anuales una vez por rueda. El nivel tres consume las curvas y el subgrafo disponibles, y obtiene intradiaria y último precio de IOL para entregar al nivel dos; no dispara actualizaciones de noticias ni reprocesa anuales en cada corte. Orden de dependencias: grafo disponible con cobertura conocida, históricos normalizados, nivel tres, nivel dos. Se propone ejecución anual después del cierre y excepciones por empresa nueva o evento corporativo relevante. Quedan pendientes disparador inicial del grafo, responsables de planificación, horarios definitivos y validación técnica de IOL. No se modifica la planilla ni se autoriza implementación.

## 2026-12-19 | Pauta de agenda centralizada por mercado

I-013 registra una pauta crucial no definitiva: aplicación disponible 24 h, análisis intensivo durante las ruedas y calibración fuera de ellas con datos persistidos. Se propone una [agenda independiente por mercado](fichas/controles.md#agenda-centralizada-por-mercado-i-013), noticias antes de apertura (una hora como ejemplo), históricos anuales por demanda en la primera consulta de cada instrumento de la rueda y análisis intradiario por intervalo. Esta pauta revisa la propuesta horaria de I-012 sin cambiar sus responsabilidades ni dependencias; la preparación anticipada queda como alternativa. Pendientes disponibilidad de históricos IOL fuera de rueda, calendarios, horarios, diseño de agenda y disparador inicial del grafo. No se autoriza implementación ni se cambia la planilla.

## 2026-12-19 | Apertura del estudio del motor de decisiones

Se registra I-014 como estudio crucial, no como arquitectura cerrada. Ver [ficha del motor de decisiones](fichas/motor_decisiones.md): separación conceptual entre proyección y decisión, horizontes múltiples, lotes con objetivos distintos, monitoreo de posiciones no intradiarias, acceso lógico compartido a IOL y evidencia de proyecciones. Quedan pendientes reglas, contratos, ubicación y ejecución. No se modifica la planilla ni se autoriza implementación.

## 2026-12-19 | I-015 — Jerarquía aprobada

Jerarquía aprobada (I-015): nivel 2, proyector de precios; nivel 3, motor de decisiones (puede contener varios módulos Python especializados); nivel 4, barrido de empresas y coordinación de los niveles inferiores. Grafo de noticias y normalizador histórico permanecen transversales e independientes. El diseño interno del motor, contratos y ejecución de órdenes siguen pendientes.
Esta decisión sustituye la numeración anterior del barrido (nivel tres) registrada en I-012 e I-014. No modifica la planilla vigente ni autoriza implementación.


## I-016 · Arranque intradiario y doble calibración

Ver [motor de decisiones](fichas/motor_decisiones.md). Horizonte intradiario inicialmente único habilitado; otros previstos y deshabilitados. Memoria persistente de proyecciones y objetivos independiente de órdenes IOL. Propuesta de Ollama en nivel 3 con validaciones Python, comparación de estrategias y calibraciones separadas de proyección y decisión. Simulación inicial propuesta; ejecución real y criterios pendientes.


## I-017 · Flujo funcional del nivel 3

Se acuerda el flujo de ocho etapas y los pendientes registrados en [motor de decisiones](fichas/motor_decisiones.md). Próximo estudio: estrategias de decisión. No autoriza implementación ni órdenes reales.


## I-018 · 2026-12-19 · Estrategias configurables, operación real y evidencia

Decisión explícita del usuario: operación real desde el inicio, sin etapa de simulación operativa. Sustituye la propuesta de simulación inicial de I-016. No constituye autorización para enviar órdenes ahora; límites, controles y habilitación de ejecución pendientes. Comparación retrospectiva de estrategias durante calibración sí requerida, sin órdenes adicionales.

Registrar toda decisión, incluso esperar/no operar, con motivos, entradas al corte, versiones, configuración, proyecciones, órdenes, estados, ejecuciones y resultados reales. Visualizar al cierre para calibrar nivel 2 y nivel 3 por separado. Reejecutar estrategia alternativa con información disponible al corte original, sin datos futuros; comparar precio proyectado y decisión, distinguiendo resultados contrafactuales de ejecuciones reales.

Idea propuesta por usuario: componente Python generador de estrategias a partir de libros/documentación/metodologías mediante IA. Extraer principios, técnicas, reglas de proyección y decisión, invalidación e instrucciones Ollama; conservar referencias a fuente y distinguir inferencias/adaptaciones propias. Propuesta de nombre generador_estrategias.py. Resultado estructurado (JSON candidato, formato pendiente), revisión y validación antes de habilitar para operación real. No ejecutar código o instrucciones arbitrarias extraídas de documentos.

Propuesta complementaria: administrador_estrategias.py transversal a niveles 2 y 3 para registrar, configurar, versionar, habilitar y seleccionar estrategias, incluyendo Murphy y alternativas. Separar reglas comunes obligatorias de reglas particulares. Definir contrato, incorporación de nuevas estrategias, compatibilidad de técnicas, validación y selección por nivel; no asumir que un libro proporciona reglas completas o inequívocas. Diseño pendiente, sin implementación.


## I-019 · 2026-12-19 · Organización física por niveles

Requisito aprobado: la estructura de directorios y módulos Python debe reflejar explícitamente la jerarquía funcional. Nivel 1: módulos individuales de técnicas de análisis. Nivel 2: proyección de precios. Nivel 3: motor de decisiones y sus módulos especializados. Nivel 4: barrido de empresas y coordinación. Los componentes transversales (grafo de noticias, históricos/normalización, agenda y gestión de estrategias) se organizan separadamente, sin asignarles un nivel artificial. Propuesta ilustrativa de carpetas: nivel_1/, nivel_2/, nivel_3/, nivel_4/ y transversales/. Los nombres exactos, raíz y estructura interna se definirán al diseñar la aplicación. Mantener responsabilidades y dependencias explícitas; no duplicar componentes compartidos. Aplicar este requisito al generar las futuras Issues y durante la implementación. No se crean directorios de código todavía.


## I-020 · Template universal de estrategias

Referencia inicial propuesta: John J. Murphy, Análisis técnico de los mercados financieros. No se ha consultado el texto íntegro ni validado una estrategia operativa contra capítulos/páginas; se requiere obtener una fuente autorizada antes de atribuir reglas específicas. Template preliminar universal, no exclusivo de Murphy.

Bloques: identificación (id, autor, versión, fuentes y estado de validación); principios; configuración (horizontes y parámetros); nivel 1 (técnicas requeridas, identificadores y parámetros); nivel 2 (interpretación, proyección, horizonte, incertidumbre, invalidación); nivel 3 (compra, venta, espera, objetivos, lotes, modalidades, reglas de decisión); riesgo particular; instrucciones Ollama separadas por nivel; calibración (métricas y evidencias). Diferenciar reglas originales documentadas, adaptaciones propias e hipótesis pendientes. Cada regla debe poder vincularse a evidencia, fuente y versión.

Propuesta JSON declarativo versionado, validable por esquema; referenciar módulos Python registrados, no ejecutar código arbitrario. Reglas generales obligatorias del motor prevalecen sobre estrategias. Estrategia incompleta o incompatible no se habilita para órdenes reales. Comparación retrospectiva con entradas al corte original. Horizonte inicial intradiario, operación real según I-018, sin autorización de órdenes en esta etapa documental. Generador de estrategias y administrador consumirán el mismo contrato. Pendiente estudiar el libro, definir esquema formal, reglas concretas, pruebas y validación.

## I-021 · 2026-12-19 · Template y estrategia de referencia

Se guardan los borradores JSON v0.1.0. Murphy será la única estrategia elaborada manualmente como referencia inicial. Elder (Trading for a Living), Kaufman (Trading Systems and Methods) y Davey (Algo Trading Cheat Codes) servirán para contrastar el template y probar posteriormente generador_estrategias.py; no se crean manualmente sus estrategias. Ambos JSON permanecen deshabilitados. Pendientes: contraste bibliográfico de atribuciones y parámetros, acceso textual a Kaufman, JSON Schema formal, contratos y registro de módulos, controles de riesgo y aprobación humana. No se autoriza implementación ni ejecución de órdenes.

Archivos: [template](estrategias/template_estrategia.json) y [Murphy](estrategias/murphy.json).

## I-022 · 2026-12-19 · Generación reproducible de estrategias

El usuario requiere documentar cómo transformar un libro y el template en un JSON de estrategia, sin reconstruir el método al implementar. Ver [especificación y prompt del generador](estrategias/generador_estrategias.md). Incluye extracción por secciones, trazabilidad, mapeo, validación, revisión y pruebas. Docs debe permitir construir la aplicación sin depender de conversaciones previas; revisar completitud y coherencia antes del desarrollo. Detalles técnicos pendientes en la especificación. No se inicia implementación.

## I-024 · 2026-12-19 · Diseño detallado de decisiones y lotes

Ver [especificación detallada](fichas/motor_decisiones_detalle.md). Acuerdos: lotes independientes sin fusión ni promedio entre compras, ventas parciales, cierre confirmado, historial sin borrado físico y conciliación IOL. Ollama decide; Python ajusta cantidades al límite configurable, revalida, veta incumplimientos y ejecuta; registrar todo. Delta neto obligatorio, valor pendiente de contraste con Sheets. Proyecciones simultáneas y motor único multihorizonte aprobados condicionalmente a demostrar viabilidad; inicialmente solo operación intradiaria habilitada, sin liquidación diaria obligatoria bajo diseño multihorizonte. Calibración por horizonte y decisión, patrones I-023 pendientes. Permanencia de lote aún abierta. Esta decisión actualiza propuestas anteriores incompatibles; I-018 mantiene operación real inicial sin simulación operativa. No se implementa ni se modifica la planilla.

## I-025 · 2026-12-19 · Rentabilidad global y liberación de capital

El usuario requiere evaluar ventas individuales en pérdida considerando ganancias netas realizadas de la jornada, resultado global positivo, proyección y capital liberado. No fusionar lotes ni obligar a vender. Propuesta: cálculo transversal consumido por nivel 3 y segunda revisión solicitada por nivel 4 tras barrido. Excepción al delta, controles y pendientes en [diseño detallado](fichas/motor_decisiones_detalle.md). Permanencia máxima aún abierta; no se implementa ni se autorizan órdenes.

## I-026 · 2026-12-19 · Prioridad V1 y alcance V2

Ver [detalle de acuerdos](fichas/motor_decisiones_detalle.md). V1 prioriza proyección intradiaria; nivel 2 separa proyección principal y atributo multihorizonte opcional, validado independientemente. Persistir estados consultables de calibración por proyección y decisión/operación, vencimientos y evidencia; no confundir ejecución con calibración. V2 aprobada para patrones de curvas I-023 (técnica nivel 1 consumida por nivel 2, extensibilidad y atribución propia explícita) y rentabilidad global I-025 (componente transversal, nivel 3 y segunda revisión nivel 4, antigüedad y tiempo en pérdida). No habilitar estas funciones V2 en V1. Permanencia y fallback aún pendientes; no se inicia implementación.

## I-027 · 2026-12-19 · Calibración, capital y lotes

Ver [detalle](fichas/motor_decisiones_detalle.md). Cuatro estados de calibración, métricas numéricas automáticas y carga manual solo opcional. V1 ventas primero, compras limitadas por saldo utilizable y máximo configurable por operación; detener solo barrido de compras al agotar fondos. V2 optimización global de capital y eventos corporativos. Conciliación de operaciones externas y posiciones iniciales, ventas conjuntas con identidad por lote, imputación manual por peor perspectiva sin pérdida cuando posible. Fills parciales y permanencia aún en discusión; recuperación por vencimiento propuesta V2. No se implementa.

## I-028 · 2026-12-19 · Cierre funcional de lotes

Ver [detalle](fichas/motor_decisiones_detalle.md). Una compra por orden/lote, fills confirmados, ventas conjuntas por prioridad de lote, remanentes y conciliación. API IOL documenta cantidades y estados; semántica real pendiente de prueba. Regla delegada para venta manual en pérdida: menor pérdida porcentual neta, antigüedad como desempate. Permanencia configurable sin venta automática; compensación V2. No se implementa.

## I-029 · 2026-12-19 · Ciclo de órdenes

Ver [detalle](fichas/motor_decisiones_detalle.md). Objetivo interno con vigencia máxima inicial de una semana configurable; distinguir orden externa y horizonte de proyección. Reemplazo aprobado mediante cancelación confirmada, conciliación de ejecuciones, revalidación y nueva orden por remanente; mismo objetivo y vencimiento original, historial completo para calibración. No reemplazar ante estado incierto. API y contratos pendientes de validación técnica. Ratificada I-028. No se implementa.

## I-030 · 2026-12-19 · Cierre funcional del nivel 3

El titular delega contingencias y contrato de entrada y salida. El [detalle](fichas/motor_decisiones_detalle.md) completa los pendientes de I-029 para evitar duplicados y recuperar el estado tras fallas. Se conserva el vencimiento original. Se adopta como interpretación inicial un objetivo de compra activo por cuenta e instrumento y ventas con reservas disjuntas. Parámetros técnicos sujetos a prueba. Sin implementación.

## I-031 · 2026-12-19 · Orquestador de nivel 4

El [diseño de jornada](fichas/orquestador.md) concreta I-013 para la aplicación sin alterar la planilla. Ventana global desde la primera apertura hasta el último cierre con validación individual, frecuencia configurable y ejecución secuencial V1. Ventas, compras y búsqueda en ese orden. Al quedar sin tenencia la empresa sigue en seguimiento. Pendientes según IOL y conciliación I-030. Calibración diaria, ADI y REA con gráfico para el futuro tablero. Se proponen barridos cada 10 minutos y evaluación de nuevas altas o recompras desde el corte siguiente para evitar ciclos. Paralelismo en V2. [Diagrama editable](diagramas/nivel_4.drawio). Sin implementación.

## I-032 · 2026-12-19 · Seguimiento explícito y ADI individual

Para simplificar V1 se retira la búsqueda automática de nuevas empresas de I-031. El descubrimiento queda en el chat. El [orquestador](fichas/orquestador.md) realiza ventas y luego compras cada 10 minutos configurables. Alta por nombre o al conciliar compras externas de IOL. Tener posición admite compras adicionales. Vender todo conserva seguimiento. El [ADI](fichas/ADI.md) individual invoca 3 → 2 → 1 y devuelve resultados 1 → 2 → 3. El [REA](fichas/REA.md) consolida el corte. Se ratifican agenda de noticias, curva anual reutilizable, calibración diaria y gráficos. Tablero diferido. Se incorpora el modo informativo como criterio técnico de diseño. Sin implementación.

## I-033 · 2026-12-19 · Revisión previa a infraestructura

Se solicita [simular el armado del backend](fichas/revision_backend_v1.md) para detectar omisiones y contradicciones. Se documentan pruebas sintéticas, preguntas y propuestas. No se reemplaza ninguna regla vigente ni se autoriza desarrollo u operación.

## I-034 · 2026-12-19 · Punto F — Delta y salidas defensivas por estrategia

Aprobado por el titular. El delta mínimo neto deja de ser una restricción universal del motor común y pasa a ser una regla exclusiva del perfil Roberto–ChatGPT. Su habilitación, valor, unidad, fórmula y excepciones defensivas se configuran en el JSON de esa estrategia, utilizando los parámetros extensibles del template universal, sin imponerlos a Murphy ni a otros autores. Python calcula costos y rentabilidad neta y valida las reglas del perfil activo, además de los controles operativos y de riesgo comunes. Murphy puede recomendar una venta en pérdida conforme a su metodología sin veto por el delta de Roberto–ChatGPT. La salida defensiva individual es independiente de la compensación global de pérdidas, que permanece en V2. Esta decisión prevalece sobre las exigencias universales de delta de I-024 a I-033. Punto F cerrado funcionalmente; valores, fórmula y disparadores concretos del perfil propio pendientes de configuración y validación durante su definición. No se autoriza implementación ni operación.

## I-035 · 2026-12-19 · Acuerdos D y E y revisión funcional posterior

**D aprobado:** cada compra mantiene lote independiente, costo, cantidad, historial y objetivo de venta propios. Al vencer la vigencia semanal configurable del objetivo, reevaluar cada lote abierto con nueva proyección del nivel 2 y nuevo objetivo del nivel 3 si corresponde mantenerlo; no vender automáticamente ni reiniciar el costo o historial. Las modificaciones dentro de la semana no extienden el vencimiento original. Ejecuciones parciales, imputación de ventas manuales, posiciones preexistentes y ventas conjuntas parciales se resolverán durante desarrollo según API IOL; conciliar compras y ventas externas con lotes internos buscando el mejor escenario sin inventar ejecuciones o costos.

**E aprobado:** máximo configurable inicial de una acción por compra; sin tope diario de operaciones. Control común obligatorio de concentración máxima configurable de capital por empresa, incluyendo posiciones abiertas y compras pendientes, sin liberar exposición por ventas pendientes hasta confirmación. Nivel 3 y Python revalidan concentración resultante antes de autorizar compras. El 20% fue ilustrativo, no aprobado. Fórmula exacta, valoración y umbral pendientes de diseño/calibración.

**Revisión posterior (propuestas, no aprobadas):** mantener fidelidad de autores y separar adaptaciones versionadas; formalizar salida temporal del nivel 2 por intención sin confundir extremos anteriores y posteriores a entrada; definir convivencia de órdenes opuestas y cambio de estrategia con lotes abiertos; separar consultas ADI/REA de ejecución; fijar política de datos obligatorios faltantes y contrato de versiones del corte. El delta se rige por I-034. El titular asume resolución de detalles técnicos durante diseño, incluyendo evitar duplicados y copias. No implica eliminar controles ni habilitar operación. Mantener pendientes técnicos de I-033. No se ejecutó backend ni se consultó IOL.

## I-036 · Minuta 01 cerrada — límite temporal de cantidad para calibración

Aprobado por Roberto el 19/12/2026. El máximo de unidades por operación de compra es un control operativo global del motor común, temporal, configurable y deshabilitable; no es una regla de inversión ni un parámetro particular de una estrategia. Inicialmente una unidad por operación e instrumento, para distribuir capital entre oportunidades, obtener diversidad de experiencias reales de compra y venta y enriquecer el log de calibración diaria. El primer mes es referencia, no vencimiento automático. Roberto puede modificar el máximo a 5, 10 u otro entero positivo o deshabilitarlo para permitir cantidades hasta el saldo efectivamente disponible, descontando costos y reservas y respetando concentración y demás controles comunes. Los valores 5 y 10 son ejemplos, no cambios autorizados ahora. No hay tope diario de operaciones ni obligación de operar para generar muestras. No forzar ventas ni alterar horizontes por calibración. Registrar configuración efectiva, cantidad propuesta y autorizada, restricciones y motivos, ejecuciones y resultados; conservar versiones y distinguir efectos de restricciones operativas de errores de estrategia. Revalidar antes de enviar órdenes; no alterar retroactivamente lotes ni registros. Mantener reglas de cada autor: Murphy amplía posiciones ganadoras con cantidades decrecientes según borrador pendiente de validación bibliográfica; si el último lote es una unidad entera no puede ampliarlo bajo esa regla. Roberto–ChatGPT puede evaluar compras adicionales ante caídas justificadas. No adaptar Murphy ni trasladar el límite al JSON particular por esta incompatibilidad temporal. Al elevar o deshabilitar el límite, las estrategias podrán aplicar sus cantidades propias cuando sus reglas y controles comunes lo permitan. No dividir órdenes para eludir el máximo. Calibrar diariamente proyecciones y decisiones con evidencia disponible, dejando resultados aún no observables pendientes. Retirada la propuesta A de I-035 de parametrizar el máximo por estrategia; minuta 01 cerrada respecto de esta incompatibilidad. Validación bibliográfica general sigue pendiente. No se implementa ni se cambia configuración real.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](fichas/contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 4 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.

## I-038 · Minuta 03 cerrada — coexistencia de compras y ventas

Aprobado explícitamente por Roberto el 19/12/2026. Los objetivos de compra y venta de un mismo instrumento son independientes. Cada lote conserva cantidad, costo efectivo, fecha, historial, objetivo y seguimiento propios; la estrategia es global según I-039. El barrido de ventas precede al de compras, pero no exige que las ventas se ejecuten antes de emitir compras. La estrategia determina la conveniencia de cada operación; la existencia de una orden opuesta no constituye por sí sola motivo de bloqueo ni cancelación. Se permite coexistencia de órdenes activas si IOL lo admite y se cumplen los controles comunes de saldo efectivo, reservas, costos, concentración, cantidad máxima configurable y riesgo. Las ventas pendientes no liberan saldo ni exposición hasta confirmación y disponibilidad efectiva; las compras pendientes cuentan para exposición. No vender unidades ya comprometidas ni contabilizar compras pendientes como tenencias. Mantener un objetivo activo de compra por instrumento/cuenta y ventas sobre cantidades disjuntas según reglas vigentes.

Ejemplo ficticio: lote A existente con venta límite a 5200; compra de lote B a 4800. Si B se ejecuta primero, ambos lotes coexisten hasta que A se venda; la venta se atribuye al lote A internamente, no al costo promedio. Si A se ejecuta primero, B conserva su objetivo sujeto a reevaluación y controles. Si alguna orden vence, se rechaza o se ejecuta parcialmente, reconciliar estado real y reevaluar sin alterar el historial ni duplicar órdenes. No cruzar órdenes propias ni eludir restricciones del intermediario o mercado.

Pendiente técnico: verificar contrato de API IOL y comportamiento efectivo para órdenes opuestas simultáneas, reservas, estados, ejecuciones parciales y cancelaciones. Consulta de solo lectura del 19/12/2026 al historial del 10–19/12 confirmó acceso y estados de órdenes terminadas y vencidas, pero no evidenció coexistencia de órdenes opuestas. No se validaron ni emitieron órdenes para probarlo. No guardar datos privados de cuenta en el repositorio. Si IOL permite coexistencia, mantener ambas órdenes cuando sean admisibles; si no, conservar ambos objetivos internos y diferir la emisión incompatible, reevaluando en cada barrido. El mecanismo exacto de arbitraje y recuperación queda para desarrollo; no cancelar automáticamente una orden válida ni forzar operaciones. La prueba real deberá realizarse bajo autorización operativa correspondiente, sin crear operaciones artificiales solo para probar. Criterios de aceptación futuros: compra primero, venta primero, vencimiento, rechazo, ejecución parcial, reservas insuficientes, concentración excedida, restricción de IOL y reconciliación sin duplicados. Esta decisión supera propuestas anteriores de bloqueo general por instrumento; no cambia reglas de estrategias ni minutas 04–05. Cierre funcional, no certificación técnica ni autorización de operar ahora.


## I-039 · Minuta 04 cerrada — estrategia global

Aprobada por Roberto el 19/12/2026. Fuente normativa: [contrato funcional de estrategia global](fichas/estrategia_global.md). Una única estrategia activa y versionada para toda la aplicación, historial de vigencias, cambios entre ciclos completos. Todos los lotes se evalúan bajo la nueva estrategia sin migración ni modificación retroactiva. Atribuir órdenes inmediatas o programadas al instante de decisión de Broker, no a ejecución externa IOL; vincular decisiones, órdenes y ejecuciones. Reevaluar pendientes sin cancelación automática. Calibración individual y acumulada independiente, incluso con nuevos autores, sin efectos operativos ni información futura. Preservar evidencia y versiones. Supera referencias a estrategia por empresa o lote, incluida I-038 en ese aspecto exclusivamente. Minuta 04 cerrada funcionalmente; detalles técnicos y pruebas pendientes. Minuta 05 resuelta posteriormente en I-040.

## I-040 · 2026-12-19 · Minuta 05 cerrada — información incompleta

Roberto definió la [política de continuidad y detención](fichas/informacion_incompleta.md) para evitar que un faltante complementario paralice la jornada y que una falla crítica permita emitir órdenes. Cierra el punto E de la revisión posterior de I-035. Cualquier falla de IOL u Ollama interrumpe el ciclo. Se reemplaza la pauta de continuar el barrido ante fallas del modelo. La falta de noticias del día anterior al iniciar requiere confirmación. Una interrupción intradiaria de Gemini admite usar el grafo previo. Registrar fallas de técnicas y huecos del histórico, aplicar los requisitos de la estrategia global y respetar los controles comunes. Mantener visibles las incidencias y conciliar envíos inciertos sin repetirlos. La recuperación automática se describe como propuesta técnica. Las alertas y los reportes se registran por separado en I-041 e I-042. Sin implementación ni habilitación operativa.

## I-041 · 2026-12-19 · Log central de incidencias y decisiones

Roberto definió un [log común para todos los niveles](fichas/log_central.md) para diagnosticar fallas y reconstruir los motivos de cada decisión desde un mismo historial. Incluye faltantes y errores incluso cuando se continúa, decisiones exitosas y resultados externos. Consultar por jornada, tipo, nivel, componente, estado y operación. Las alertas se consultan sobre ese historial. Se posterga cualquier división del log. Amplía I-040 sin cambiar sus reglas de interrupción ni la atribución de I-039.

## I-042 · 2026-12-19 · Reportes durante el desarrollo

Roberto difiere el diseño de reportes. Se registra como orientación un [semáforo del último corte y un tablero diario](fichas/log_central.md#i-042--semáforo-y-tablero-diario) con acceso al motivo de la interrupción, compras, ventas, saldo inicial y actual y ganancia o pérdida. Colores, criterios de cómputo y presentación quedan para desarrollo.

## I-043 · 2026-12-19 · Inicio de la definición de infraestructura

Tras aprobar la metodología inicial e integrarla mediante los PR [#3](https://github.com/robertosl77/broker/pull/3) y [#4](https://github.com/robertosl77/broker/pull/4), Roberto pidió iniciar la etapa de [infraestructura](fichas/infraestructura.md) en una rama propia desde develop. La [tarea #5](https://github.com/robertosl77/broker/issues/5) reúne el trabajo documental para dimensionar y comparar alternativas antes de implementar. Se mantienen las reglas funcionales vigentes. Quedan abiertas las elecciones técnicas.

## I-044 · 2026-12-19 · Secuencia de alojamiento

Roberto definió comenzar en la PC personal, evaluar inmediatamente después la virtual de trabajo y proyectar a futuro un servidor en Internet. Se prioriza aprovechar los recursos disponibles y comprobar las exigencias de Ollama antes de contratar infraestructura. La [ficha de infraestructura](fichas/infraestructura.md) distingue la secuencia acordada de las pruebas propuestas. Quedan por validar el uso permitido de la VM, su capacidad y el acceso remoto. No se seleccionó proveedor ni se autorizó un despliegue.

## I-045 · 2026-12-19 · Restricción de Docker Desktop

El titular informó que la VM y la notebook corporativas no admiten Docker Desktop. Para preservar la secuencia I-044 se elimina esa dependencia del diseño. La [ficha de infraestructura](fichas/infraestructura.md) propone ejecución nativa y contempla Docker en servidores habilitados. No se ha validado el entorno ni seleccionado un servidor.

## I-046 · 2026-12-19 · Cierre tentativo del entorno inicial

El titular confirmó Windows 11 en la virtual de trabajo y precisó que la ampliación para trabajos multihilo se hizo en esa VM. La cifra aproximada de 15 hilos está pendiente de verificación. Se adopta provisionalmente la instalación nativa de Python por la restricción de Docker Desktop y la ausencia de un servidor Linux disponible. Se mantiene I-044. La [ficha de infraestructura](fichas/infraestructura.md) registra las validaciones de capacidad y continuidad pendientes. El alojamiento futuro sigue abierto.

## I-047 · 2026-12-19 · Entregas hasta develop

> Antecedente reemplazado por I-053. Se exige aprobación expresa de la rama.

El titular delegó en el asistente la gestión de las entregas de tareas autorizadas hasta `develop`, incluida la apertura, reapertura y fusión de PR sin autorizaciones adicionales. Reemplaza la revisión previa obligatoria de la rama y la autorización separada para fusionar en desarrollo. Se conservan las ramas de trabajo, las pruebas y el [procedimiento de entrega](procedimientos/entrega.md). Solo a pedido expreso se prepara el PR de `develop` a `main`. El titular mantiene el control exclusivo de `main` y ejecuta su fusión.

## I-048 · 2026-12-19 · Inicio del maquetado visual

El titular pidió un panel principalmente de consulta para pasar del resumen de operaciones al análisis gráfico de una empresa. Se abre la rama maquetado con una [propuesta visual](fichas/maquetado.md) de datos ficticios. El alcance es el bosquejo. La estructura y el diseño quedan en revisión sin habilitar desarrollo operativo.

## 2026-12-19 · Aprobación del bosquejo I-048

El titular aprobó el [panel inicial de consulta](fichas/maquetado.md) con resumen, análisis por empresa, órdenes y alertas. Se conserva la línea con las decisiones y los objetivos programados. La revisión aclara la diferencia entre tenencia y orden pendiente e incorpora el tipo de instrumento para distinguir acciones y CEDEAR. El selector de gráficos con velas queda registrado como propuesta I-049 para V2. El alcance aprobado es el maquetado con datos ficticios.

## I-050 · 2026-12-19 · Agenda autónoma y pausa global

El titular confirma que, tras habilitar Broker, la agenda funciona sin abrir el panel ni iniciar cada jornada manualmente. Se formaliza la consulta histórica fuera de rueda, la actualización autónoma del grafo y el uso de saldo disponible confirmado por IOL. La pausa y la reanudación son globales. Complementa I-031, I-032, I-046 e I-048. Conserva las excepciones de I-040. Se interpreta la pausa como bloqueo de nuevos envíos sin cancelar automáticamente órdenes externas. Ver [reglas y pruebas del orquestador](fichas/orquestador.md), [infraestructura](fichas/infraestructura.md) y [panel](fichas/maquetado.md). El alcance es documental.

## I-051 · 2026-12-19 · Acceso privado con Google

El titular requiere identificación con Google para proteger los datos y controles de Broker. En V1 se prevé habilitar únicamente al titular. El servidor debe comprobar el permiso para cada acceso privado. La sesión web es independiente de la agenda global de I-050. En una futura versión multiusuario cada titular configurará sus propias conexiones IOL y Gemini. Ver [alcance, propuesta técnica y pruebas](fichas/acceso.md). Esta decisión no autoriza implementar ni vincular cuentas reales.

## I-052 · 2026-12-19 · Inicio del desarrollo de Broker V1

El titular autorizó iniciar la aplicación en la rama version-1 desde develop. La primera entrega integra el panel y la agenda con datos ficticios para probar acceso, persistencia y navegación. La base SQLite de prueba es una facilidad local, con PostgreSQL disponible mediante configuración. No modifica la estrategia ni habilita envíos a IOL. El [manual de arranque](manuales/version-1.md) delimita lo implementado, pruebas y pendientes de integración.

## I-053 · 2026-12-19 · Aprobación de la rama antes de integrar

El titular aclaró que la autonomía para gestionar el pase a `develop` comienza cuando aprueba explícitamente la rama de trabajo. Autorizar el desarrollo, las pruebas o el registro de cambios no equivale a aprobar la rama. Hasta recibir esa instrucción, conservar los cambios en la rama y detenerse antes del PR. Esta decisión reemplaza I-047 y mantiene el control exclusivo del titular sobre `main`. Ver [procedimiento de entrega](procedimientos/entrega.md).

## I-054 · 2026-12-19 · Arranque local unificado

El titular solicitó concentrar la ejecución y la ayuda en scripts desde la raíz. [iniciar.bat](../scripts/iniciar.bat) usa el entorno de instalación y coordina el panel compilado, la API y el motor local. El [recordatorio](../scripts/AYUDA.txt) conserva las instrucciones para ejecutar por separado. La agenda sigue siendo independiente de la sesión del navegador. No cambia el modo de demostración.

## I-055 · 2026-12-19 · Asistente de acceso y configuración local

El titular solicitó resolver el primer ingreso y recuperar el patrón .env.example de LibreriaIngles. Se incorpora alta mediante un código temporal de consola, correo verificado por Google e identidad persistida. La autenticación permanece obligatoria. Ver [acceso](fichas/acceso.md) y [manual](manuales/version-1.md). No se vincula ninguna cuenta real durante las pruebas.

## I-056 · 2026-12-19 · Separar configuración OAuth y acceso del usuario

El titular confirma que el administrador de Google Cloud configura un único Client ID para Broker, como en LibreriaIngles, independiente de la cuenta usuaria. Se establece el `.env` como única fuente del cliente y de la autorización inicial de V1. El navegador solo presenta el botón de Google: sin duplicación del ID, formulario ni código de alta. Se reemplaza el mecanismo de I-055, conservando I-051: acceso privado, identificación Google verificada, un titular en V1 y agenda independiente. El primer ingreso verifica el correo preautorizado, vincula el `sub` y crea la sesión conjuntamente. La futura apertura a varias cuentas requiere aislamiento previo. Ver [acceso](fichas/acceso.md), [manual](manuales/version-1.md) y [tarea #18](https://github.com/robertosl77/broker/issues/18).

## I-057 · 2026-12-19 · Registro automático de usuarios e independencia de datos

El titular rechaza incluir cualquier correo individual o `sub` en el `.env`. El único parámetro de Google OAuth es el cliente central de Broker, administrado por una cuenta independiente de sus usuarios. Reemplaza la restricción de un único titular de I-051 e I-056 y el alta de I-055. Toda identidad de Google válida y con correo verificado se registra automáticamente por `sub`; el correo es un atributo de perfil, no una clave ni una autorización ambiental. Se mantiene obligatorio Google y se separan sesiones, estados, cortes, bitácora y ejecución de agenda por cuenta en la demostración. La pausa global de I-050 opera sobre todas las empresas de la cuenta, sin afectar otras cuentas. Las tablas antiguas se conservan y solo migran al titular persistido verificado. Futuras integraciones reales deberán respetar este ámbito. Ver [acceso](fichas/acceso.md), [manual](manuales/version-1.md) y [tarea #18](https://github.com/robertosl77/broker/issues/18).

## I-058 · 2026-12-19 · Confirmaciones integradas al panel

El titular solicita evitar las ventanas nativas del navegador. Se reemplaza la confirmación de pausa por un diálogo propio de Broker, accesible por teclado, con cancelación explícita, advertencia de órdenes externas y verificación del contexto de cuenta y revisión. Se mantiene el control de seguridad; no se elimina la confirmación. Aplicar el criterio de diálogos integrados a nuevas funciones. Ver [maquetado](fichas/maquetado.md) y [manual V1](manuales/version-1.md).

## I-059 · 2026-12-19 · Simulador dinámico con reloj 1:1 y agenda horizontal

El titular aprueba conservar un ambiente de pruebas que pueda ejecutarse incluso fuera de mercado, con reloj que comienza en la hora indicada y avanza al mismo ritmo que el real. Una página alterna Simulación/Real; el ambiente real desconectado no muestra datos ficticios. Agenda transversal horizontal compacta con estados y horario previsto/efectivo, detalle de incidencia y próxima ocurrencia. Se implementan cortes de curvas ficticias cada diez minutos de rueda, consulta histórica y persistencia por cuenta/rueda. Se aclara I-018: disponer de simulador para pruebas no obliga a simular antes de operar en producción ni autoriza envíos. La conexión real, el contrato equivalente de IOL, proyección, estrategias, decisiones/ejecuciones simuladas y calibración quedan para próximas entregas. Ver [manual](manuales/simulacion.md) y [tarea #19](https://github.com/robertosl77/broker/issues/19).

## I-060 · 2026-12-19 · Cabecera plegable y noticias reales en ambos modos

El titular solicita reducir la ocupación vertical: una barra horizontal con reloj, estado, agenda, grafo y control de pausa/reanudación. Los detalles se abren bajo demanda; el stepper horizontal usa círculos y conectores, sin Bootstrap. El reloj virtual solo está disponible en simulación; la vista Real usa la hora argentina efectiva y una agenda independiente. Los precios y órdenes ficticios jamás se muestran como reales. La consulta de noticias sí es real en ambos modos: no marcar OK por el paso del reloj, ni mostrar un grafo inventado. La clave Gemini es privada por usuario; consultar y visualizar hechos, relaciones y fuentes con fecha de adquisición real. No usar una noticia obtenida después del instante simulado como evidencia histórica. Ver [manual](manuales/noticias.md) y [tarea #20](https://github.com/robertosl77/broker/issues/20). No implica activar IOL ni implementar el motor de decisión.

### Ajuste de interfaz I-060

A pedido de Roberto, convertir estado y acción de Broker en un único botón junto al reloj simulado. Amarillo en pausa, verde habilitado con señal y rojo habilitado sin señal. Eliminar el desplegable redundante y el botón duplicado al final de la fila. Mantener confirmación de pausa, revisión de estado y alcance por cuenta. El modo Real no ofrece control de ejecución antes de contar con IOL; no se cambia el comportamiento de arranque ni la lógica del motor.

### Ajuste de línea de tiempo I-060

Renombrar Agenda a Línea de tiempo y mantener conectores visualmente continuos entre círculos independientemente del hover y selección. Diferenciar horario previsto de apertura ficticia (10:30) y registro efectivo del evento. La primera cotización nueva de IOL debe comprobarse en mercado abierto, distinguiendo cierre anterior, preapertura y operaciones; validar calendario y plazos antes de integrar la agenda real. No cambiar parámetros de simulación ni operatoria en este ajuste. Ver [manual](manuales/noticias.md).

## I-061 · 2026-12-19 · IA central con proveedores y prioridad

Roberto reemplaza el alta individual de Gemini de I-060 por conexiones centrales administradas siguiendo LibreriaIngles. Usuarios comunes no configuran API keys. El administrador identificado mediante correo Google verificado en BROKER_AI_ADMIN_EMAILS puede administrar conexiones con proveedor, modelo, prioridad, clave cifrada y activación. La lista no restringe acceso a Broker. Google Gemini, OpenAI y Claude implementan adaptadores independientes para búsqueda web fundamentada; el primer proveedor habilitado y disponible tiene prioridad, con failover y espera ante errores. Habilitar un proveedor autoriza su uso, no garantiza gratuidad. Se comparte grafo de noticias de alcance general y bloqueo de generación para no multiplicar consumo por usuario. No migrar claves individuales automáticamente. Sin cambios de OAuth, IOL ni infraestructura de órdenes. Ver [manual](manuales/noticias.md) y [tarea #21](https://github.com/robertosl77/broker/issues/21).


## I-062 · 2026-12-19 · Una única IA; modelos dinámicos y grafos individuales

El titular descarta la prioridad, el respaldo automático, la activación opcional y el nombre manual de conexiones de I-061. Broker configura un proveedor central a la vez mediante proveedor, API key cifrada y modelo elegido del catálogo del proveedor (patrón de LibreriaIngles). Cambiar significa reemplazar o eliminar la conexión existente. La configuración permanece en el administrador, no en cada usuario. Se revoca el concepto de grafo global: cada cuenta tiene grafo aislado, y su universo debe provenir de las empresas/sectores que siga; mientras no exista ese catálogo, el simulador consulta los cinco instrumentos de prueba. No se reutiliza el grafo histórico compartido. El bloqueo común controla concurrencia, no el contenido. Ver [manual](manuales/noticias.md).

## I-011 · 2026-12-20 · Decisiones tomadas fuera de las bases durante la implementación del grafo

La [auditoría](fichas/revision_grafo_noticias_v1.md) delega a desarrollo ventanas, relevancia, cuotas y vigencia, sin cambiar decisiones funcionales. Todo lo siguiente se decidió sin estar escrito en las bases. Se registra para validación; si el titular lo rechaza, se revierte. Ver [manual](manuales/noticias.md#i-011--investigación-histórica-e-incremental-cobertura-y-confirmación-de-inicio).

### Confirmadas por el titular el 20/12/2026

1. **La confirmación de inicio de I-040 también frena la simulación.** No se puede reanudar una simulación mientras falte confirmar el faltante de noticias del día anterior, y el worker no avanza cortes si la compuerta se cierra. La pausa manual sigue siendo independiente.
2. **Los feriados de mercado se externalizan a IOL.** Broker no mantiene una lista propia. Hasta integrar IOL solo se excluyen sábados y domingos y se declara que los feriados no se conocen (`MARKET_CALENDAR`, vacío). El calendario ficticio del simulador (`BROKER_DEMO_HOLIDAYS`) queda solo para la demo.

### Pendientes de validación

**Cola y planificación**
3. Ventanas históricas de un mes (13 por instrumento; 65 para los cinco de prueba), tomando el ejemplo de la base.
4. El histórico se planifica una sola vez por instrumento al darlo de alta. El tiempo posterior lo cubre el flujo incremental, que planifica desde la última ventana ya planificada hasta el corte.
5. Las novedades se planifican cuando transcurre el intervalo configurado (60 minutos, `BROKER_NEWS_INCREMENTAL_MINUTES`).
6. Se ejecuta una tarea por vez, con 60 segundos mínimos entre consultas al proveedor (`BROKER_NEWS_TASK_GAP_SECONDS`). Las novedades van antes que el histórico. La proporción 70/30 sigue siendo ilustrativa.
7. Las novedades se ejecutan solo en la ventana horaria de la agenda de noticias (días hábiles); el histórico avanza a cualquier hora, incluida la noche y el fin de semana. Los intervalos de fin de semana se planifican y se recuperan en la primera ventana hábil.
8. Prioridad de ámbitos: posiciones, seguimiento y contexto. Hoy no hay posiciones reales: los cinco instrumentos de prueba son seguimiento y no hay ámbitos de contexto. Los sectores salen de las relaciones del resultado.
9. Reintentos: cuota o credenciales 60 minutos; red o error 5 minutos; asignación vencida a los 15 minutos.
10. La pausa global no detiene la investigación de noticias, porque no emite órdenes.

**Cobertura**
11. Una búsqueda sin hallazgos cubre su ventana solo si el proveedor prueba que la ejecutó (`webSearchQueries` en Gemini, `web_search_call` completado en OpenAI, `web_search_tool_result` sin error en Anthropic). Sin esa prueba cuenta como fallo.
12. Un resultado sin hechos no publica un grafo vacío: la versión se archiva y la cobertura consta en las tareas.
13. La agenda de noticias muestra OK solo con todas las ventanas planificadas completadas y cobertura reciente; «reciente» significa dentro de dos intervalos incrementales (120 minutos). Con fallidas muestra advertencia y con pendientes, en curso.
14. La consulta manual del administrador sigue siendo general (sin ámbito) y no acredita cobertura.

**Contrato de datos**
15. Se amplió lo que se pide al modelo: `sourceDates` (fecha de publicación declarada por la fuente), vigencia y confirmación en relaciones, y `corporateEvents`. Todos son opcionales; si faltan quedan desconocidos.
16. La fecha de publicación solo se registra si es válida y no futura. Una fecha distinta para la misma fuente se conserva como `otherPublishedAt`.
17. Relaciones con vigencia o confirmación distintas no se fusionan.
18. Los candidatos de eventos corporativos inválidos (factor, fechas o tipo) se descartan sin invalidar el resto del grafo. Solo se admiten split y contrasplit; los dividendos siguen sin regla.

**I-040**
19. El faltante exigido es el **día anterior completo** (00:00 a 00:00 hora de Argentina), por instrumento del universo activo.
20. El estado de la confirmación se consulta sin efectos secundarios; solo la respuesta o la recuperación escriben. La respuesta debe incluir la brecha que se mostró; si cambió, se rechaza.
21. El estado `newsGateOpen` queda para que lo consuma el motor, que todavía no existe.

**Subgrafo y contexto para niveles 2 y 3**
22. Identidad del instrumento: coincidencia de todas las palabras del nombre del catálogo de prueba, o del símbolo, con una entidad de tipo empresa. La inferencia se declara como limitación.
23. El día del corte se calcula en hora de Argentina, no en UTC.
24. Relaciones y nodos vencidos al corte no se entregan; los de vigencia futura ya conocida se marcan `notYetEffective`.
25. Se agregó una huella del conocimiento entregado y `needs_recalculation`, que informa si una incorporación o corrección posterior lo cambió. No cancela nada: decide el nivel 3.
26. El contexto declara como limitación los rumores, estimaciones e impactos, la ausencia de versión y los eventos sin verificar.

**Eventos corporativos**
27. Registro append-only, con estados pendiente, verificado, conflicto y sin resolver (instrumento fuera del catálogo).
28. La curva no se da por normalizada mientras haya un evento sin verificar con fecha efectiva ya cumplida. Un evento futuro se informa pero no la bloquea.
29. La verificación usa un proveedor de registros inyectable (`CORPORATE_RECORDS`) y fuentes autorizadas (`AUTHORIZED_SOURCES`). Mientras no exista el adaptador de IOL todo queda pendiente.

**Registro y pantalla**
30. Formato del log I-041 para investigación: flujo, ámbito, ventana, corte, proveedor y modelo, resultado. Sin credenciales.
31. Interfaz: aviso de confirmación dentro del panel de Grafo de noticias, cobertura por instrumento dentro de cada flujo, y brechas agrupadas por intervalo. No se rediseñó el visor.

### Versión en consola (propuesta del titular, 20/12/2026)

32. **El versionado se imprime en la consola del navegador**, sin sistema complejo. Muestra el commit del panel compilado, del servidor en ejecución y del código en disco, con advertencias de desfase. Decisiones de implementación (pendientes de validación): se usa el commit corto de Git como versión, `GET /api/version` exige sesión, y si no hay repositorio Git no se afirma ningún desfase. Ver [manual](manuales/version-1.md#comprobar-qué-versión-se-levantó).

### Regla de arranque (titular, 20/12/2026)

33. **Todo paso de instalación o compilación necesario para ejecutar Broker se incorpora a `scripts\iniciar.bat`**, porque se ejecuta desde ahí. Hoy el BAT instala las dependencias de Python, instala las del panel si faltan y compila el panel en cada arranque. Cualquier cambio futuro que requiera un paso nuevo debe sumarlo al BAT y a `scripts/AYUDA.txt` en la misma rama. Decisión de implementación pendiente de validación: se compila siempre (no solo si cambió), a costa de unos segundos por arranque.


### Correcciones de funcionamiento del grafo (20/12/2026)

34. **Orden del histórico: la ventana más reciente primero.** Las bases no definen el orden. Antes se completaba cada instrumento de la ventana más antigua a la más nueva, por lo que el faltante exigido por I-040 (el día anterior completo) solo se cerraba tras las 65 tareas. Ahora el flujo histórico recorre primero la ventana más reciente de todos los instrumentos (desempata la prioridad de ámbito) y luego retrocede. El flujo incremental conserva el orden ascendente. Pendiente de validación.
35. **Frecuencia del incremental configurable desde la pantalla (requisito del titular, 20/12/2026).** Las bases fijan una vez por hora; el titular pidió que sea configurable. Decisiones de implementación pendientes de validación: la edita solo el administrador, el valor es global (no por cuenta), se guarda en una tabla nueva de ajustes (no se altera ninguna tabla existente), el valor inicial es 60 minutos, los límites son 5 a 1440 minutos, y `BROKER_NEWS_INCREMENTAL_MINUTES` queda solo como valor por defecto.
36. **El panel muestra cuándo se planifica y cuándo se ejecuta el incremental**, con la próxima ventana hábil, en lugar de «Sin planificación». Esto aclara que la planificación es automática y que solo corre con la bolsa activa (días hábiles y agenda). Fuera de agenda el panel lo dice con una leyenda: las novedades esperan a la próxima ventana hábil y la carga histórica sigue avanzando. Pendiente de validación.
37. **La mejora estética del grafo y del panel de detalle se difiere a un segundo paso** (titular, 20/12/2026: primero corregir las funcionalidades). Queda abierta como issue aparte.
38. **El aviso de información incompleta y la carga histórica se muestran como un solo proceso** (titular, 20/12/2026). El avance «n de N tareas», una barra y el detalle desplegable (pendientes, fallidas, cobertura por instrumento) van dentro del cuadro del aviso, con la leyenda de que la carga cubre ese faltante y el aviso desaparece solo al completarse. Fuera del aviso, la carga histórica se muestra aparte como antes. Queda **sin definir** la acción «Cancelar» de la carga (qué detiene, si queda detenida y qué muestra el aviso después): no se implementó hasta que el titular la defina. Continuar / No continuar se mantienen sin cambios.
39. **Redacción y botones del aviso de información incompleta** (titular, 20/12/2026; reemplaza lo pendiente de la 38 sobre los botones). Las bases (I-040) fijan la regla: sin confirmación Broker no opera, «Continuar» autoriza solo esa jornada y ese faltante, y «No continuar» o no responder lo mantienen suspendido. Lo que cambia es la presentación. Si hay una carga histórica en marcha, el título dice «Se están obteniendo las noticias del día anterior», explica que el proceso corre solo y que Broker se habilita al terminar, y ofrece «Esperar a que termine» (equivale a «No continuar») u «Operar con las noticias disponibles» (equivale a «Continuar»). Si no hay carga en marcha (por ejemplo, IA sin configurar), el título es «Faltan las noticias del día anterior» y las opciones son «No operar por ahora» y «Operar con las noticias disponibles». Los valores registrados no cambian (`continue` / `stop`). «Cancelar» la carga sigue sin definirse.
40. **Noticias viejas: se analiza en la versión 2** (titular, 20/12/2026). Las bases piden archivar información temporal vencida sin perder trazabilidad, conservar relaciones estructurales mientras sean válidas y seleccionar por relevancia y vigencia, pero dejan **pendiente la política concreta de vigencia**. Por ahora no se archiva nada y el visor muestra todo. El titular observa que una noticia de hace un año puede no ser válida para decidir; se evaluará en la versión 2 considerar solo noticias actualizadas, una vez visto cómo rinde el grafo con los niveles que lo consultan. Issue aparte.
41. **Indicador de «Grafo de noticias» según el estado real** (titular, 20/12/2026). Las bases (I-042) proponen verde, amarillo y rojo y piden mostrar qué respuesta falta. Decisiones de implementación pendientes de validación: el punto es **ámbar** si la IA no está configurada, si falta cobertura del día anterior (con o sin respuesta), si la última consulta advirtió algo o si hay tareas fallidas; **azul parpadeante** si solo está cargando el histórico antiguo en segundo plano; **verde** si todo está al día. Al pasar el mouse muestra el motivo. No se usa rojo porque ningún caso del grafo es una interrupción crítica.
42. **Mejora visual del grafo y del detalle** (titular, 20/12/2026; las bases no definen el aspecto). Decisiones de implementación pendientes de validación: los nodos se agrupan por tipo en cuatro zonas rotuladas con su cantidad, sin números dentro de los nodos; las etiquetas aparecen solo en el nodo elegido y sus vecinos; se agrega búsqueda por nombre; el detalle se divide en «Qué es», «Datos», «Fuentes» (con título y fecha) y relaciones separadas entre salientes y entrantes. No cambia el contrato de datos.
43. **Descarga del grafo en JSON** (titular, 20/12/2026: para poder validar con una IA si el contenido sirve a los niveles). Las bases no la prevén. Decisiones de implementación pendientes de validación: `GET /api/news/export` descarga solo el grafo de la cuenta de la sesión (no el de otras), con el estado de la investigación y un resumen de completitud (porcentaje de nodos con fecha, vigencia y confirmación conocidas, impactos por dirección con intensidad y duración, nodos sin fuentes y posibles duplicados). No incluye claves, credenciales ni datos de otras cuentas. Botón «Descargar grafo (JSON)» en el panel de noticias.
44. **Identidad de entidades distinta de la de hechos** (titular, 20/12/2026, tras revisar el grafo exportado: 112 nodos con duplicados como Javier Milei ×4 o Economía Argentina ×3). Las bases piden no fusionar *hechos* con descripciones distintas; no dicen nada de las entidades. Decisiones de implementación pendientes de validación:
    - **Entidades** son los nodos de tipo `empresa`, `sector`, `institucion` y `persona`, y los de tipo `contexto` sin fecha ni vigencia. Su identidad es solo el nombre normalizado (sin mayúsculas, acentos, signos ni sufijos societarios como S.A.), sin descripción, fecha ni confirmación. Un mismo nombre en esos tipos es un único nodo.
    - Al fusionar, el nodo conserva su primera descripción y guarda las otras en `otherDetails` (máximo 5), para no perder información. Completa fecha, vigencia y confirmación si faltaban.
    - **Los hechos** (`noticia` y `contexto` con fecha) siguen con la regla conservadora.
    - Se agregan los tipos `institucion` y `persona` a lo que se le pide a Gemini, con la indicación de que las entidades no llevan fechas de evento y los hechos van como `noticia`. En pantalla se agrupan en «Contexto / otros».
    - La regla se aplica también a lo ya guardado: el grafo previo se vuelve a fusionar en la próxima incorporación, por lo que los duplicados actuales se consolidan solos. Los ids de las entidades cambian.
    - Quedan fuera de este cambio, y abiertos: impactos cuyo «evento» es una entidad, intensidad en texto libre, sinónimos distintos (FMI / Fondo Monetario Internacional) y personas clasificadas como `noticia`.
    - **Resultado medido** sobre la exportación del 20/12/2026: 112 nodos pasan a 100, las referencias de relaciones e impactos quedan íntegras. Siguen repetidos los nodos de tipo `contexto` con fecha (Economía Argentina ×3, FMI ×3) y Javier Milei ×4 (tipificado `noticia`), porque la regla los trata como hechos. Se espera que las próximas consultas, con los tipos `persona` e `institucion`, reduzcan este caso. Si no alcanza, decidir si todo nodo con el mismo nombre normalizado que una entidad existente se fusiona.

### Observaciones del titular durante la simulación (20/12/2026, pendientes de resolver)

45. El titular pidió registrar como pendiente todo lo que marque que no le gusta o no funciona bien mientras prueba la aplicación, para corregirlo después. Hasta ahora:
    1. **Panel de hora simulada sin cerrar.** Al pulsar Pausar o Reanudar el panel de la hora simulada queda abierto; solo se cierra al tocar otro botón de la barra (Línea de tiempo, Grafo de noticias, Simulación o Real). Debería cerrarse con cualquier otro botón de la barra.
    2. **Demasiados pasos para probar otra hora.** Probar una hora distinta exige pausar, cambiar la hora, activar la nueva simulación y reanudar. Simplificar el flujo.
    3. **Dos reglas distintas para el estado de noticias.** El paso «Grafo de noticias» de la línea de tiempo (✓, !, … o ○) y el punto de color de la barra (ámbar, azul o verde) salen de reglas distintas y pueden decir cosas diferentes. Unificar el criterio.
    4. **La respuesta al aviso de información incompleta no se puede revisar ni deshacer.** Una vez respondido «Operar con las noticias disponibles» o «Esperar a que termine», y cuando el aviso desaparece, no hay ningún lugar donde ver la decisión tomada ni volver atrás. Las bases (I-040) piden registrarla pero no definen cómo se revierte. Definir dónde se consulta, si puede cambiarse y con qué efecto.
    5. **«0 de 5 tareas» en la actualización incremental fuera de agenda.** La actualización incremental muestra tareas planificadas que no corren hasta la próxima ventana hábil (lunes 09:30). Es el comportamiento previsto, pero se lee como estancado. Revisar el texto.
    6. **Indicador de novedades por empresa en la lista.** Tras cada ciclo de análisis (el titular menciona uno cada 10 minutos; confirmar contra la agenda I-032) el panel muestra solo la empresa seleccionada. Para saber si otra (por ejemplo Pampa) tuvo operaciones, de compra o de venta, hay que ir a mirarla una por una. En la lista de empresas debería aparecer un contador, como el de mensajes sin leer de un correo, con la cantidad de operaciones realizadas mientras no se la miraba, y que se limpie al abrirla. Falta definir qué cuenta (órdenes enviadas, ejecutadas o ambas), cuándo se pone en cero y si aplica también a decisiones sin orden.
    7. **Frecuencia del ciclo de análisis sin lugar donde configurarla.** Las bases (decisiones I-031 y orquestador) fijan ventas y compras cada 10 minutos configurables, con 15 como alternativa a comparar. En la aplicación el intervalo está fijo en el código y no hay pantalla donde cambiarlo. Definir dónde se configura (¿junto a la frecuencia del incremental?), quién puede hacerlo y los límites.
    8. **Selector «Consultar corte» del Resumen de la jornada confunde.** Muestra horas técnicas (por ejemplo 10:25 y 10:30) sin explicar qué es un corte. El de 10:25 es el corte inicial, creado al activar la simulación a esa hora; los siguientes se crean cada 10 minutos (10:30, 10:40…) y la lista crece. Las bases piden consultar el último corte guardado sin lanzar un barrido y dejan el selector de cortes históricos para una etapa posterior, sin definirlo. Definir qué ve el usuario, cómo se nombra cada corte y si el corte inicial se muestra.

### Parámetros configurables desde la aplicación (titular, 20/12/2026)

46. **Todo parámetro de funcionamiento debe poder cambiarse desde una página de la aplicación, a nivel de usuario; no se admiten valores fijos en el código.** El titular indica que lo pidió varias veces y que no quedó asentado en las bases: las bases dicen «configurable» en varios puntos (barrido de 10 minutos, noticias cada 60, ventanas, antigüedad tolerada de cotización) pero no dicen dónde. Alcance inicial relevado en el código, pendiente de inventario completo: intervalo del ciclo de análisis (10 minutos), apertura y cierre de rueda (10:30 y 16:30), agenda de noticias, hora de calibración, ventana histórica de 12 meses y de 30 días, espera entre consultas a Gemini, tiempos de reintento y de asignación vencida. El titular menciona además un delta de ganancia y los tiempos de actualización; no los ubiqué todavía en el código. Forma de presentación a definir: página exclusiva de configuración o ajustes contextuales que no molesten. Ver decisión 35 (frecuencia del incremental, ya configurable) y los puntos 7 y 8 de la decisión 45.
47. **Corte: el titular rechaza el selector desplegable** (puntos 8 de la decisión 45). Pide ver siempre el gráfico completo de la jornada, con una marca (por ejemplo una línea vertical) donde se hizo cada corte, en lugar de elegir de una lista que crece y recarga el gráfico. Abierto el diseño de qué muestra cada marca.
48. **Vista del día: un solo gráfico con las operaciones y su evidencia breve** (titular, 20/12/2026; reemplaza al selector de cortes, decisión 47). Lo que el titular quiere ver a simple vista:
    - Un único gráfico de la jornada, que se actualiza en cada ciclo (10 minutos, configurable; decisión 46), con una marca vertical por corte.
    - Las operaciones del momento y las del día en ese mismo gráfico, distinguiendo compra inmediata, venta inmediata, compra programada y venta programada.
    - Por cada decisión, una evidencia breve: líneas de tendencia y otras herramientas del nivel 1 aplicadas en ese corte, y el motivo corto de la decisión.
    - El detalle completo de cada decisión queda en el log central, que se consulta al final del día.
    - Contador de novedades por empresa en la lista (punto 6 de la decisión 45).
    Limitación conocida: hoy los niveles 1 a 3 no están implementados (el ciclo de la simulación dice «decisiones pendientes de implementar»), así que la evidencia real todavía no existe. Las bases no listan las técnicas del nivel 1: las declara cada estrategia, aún por definir. Abierto: qué técnicas se dibujan, cuántas líneas por corte y cómo se resume el motivo.
49. **Primer paso de la vista del día** (titular, 20/12/2026: «sacame esa lista horrible y dejame el gráfico armado completo»; aplica las decisiones 47 y 48). Hecho: se eliminó el selector «Consultar corte» y el botón «Ver último corte»; el resumen siempre muestra el último corte; el gráfico muestra la jornada completa con una línea vertical por corte; al tocar una línea se abre debajo la evidencia de ese corte para la empresa elegida, sin recargar el gráfico. La evidencia usa solo lo que existe hoy: precio, media de 5 barras, variaciones de 15, 30 y 60 minutos, volumen y las operaciones decididas entre el corte anterior y ese corte, con su motivo y una línea comparando el precio con la media. Decisiones de implementación pendientes de validación: el corte inicial anterior a la apertura se dibuja al comienzo del gráfico; sin una línea elegida se muestra el corte más reciente. Pendiente: líneas de tendencia y herramientas del nivel 1 (a medida que se implementen), contador de novedades por empresa (decisión 45, punto 6) y vista de las operaciones de todas las empresas en un solo lugar.
50. **Cada corte debe mostrar la intención evaluada, incluida la espera** (titular, 20/12/2026). En cada corte Broker evalúa, por instrumento, primero una intención de venta (si hay tenencia) y después una de compra, y decide operar o esperar. El gráfico debe mostrar esas intenciones en cada corte, también cuando la decisión es esperar. Las bases piden registrar toda decisión, incluso esperar o no operar. Hoy no se ve nada porque los niveles 2 y 3 no están implementados: la simulación solo genera las curvas de precio y, en la jornada de ejemplo del 18/12, seis operaciones escritas a mano. Abierto: cómo se dibuja una espera sin saturar el gráfico (por ejemplo, una marca tenue por intención en la línea del corte). Dependencia: niveles 2 y 3. Además, el titular esperaba el primer corte a las 10:40 tras abrir a las 10:30; la aplicación crea uno a las 10:30 con la apertura y luego cada 10 minutos. A confirmar.

51. **Plan de acción del nivel 1** (titular, 20/12/2026: «armate un plan de acción asentado en las issues»). Qué dicen las bases: el nivel 2 pide técnicas habilitadas al nivel 1 y las interpreta (contrato I-037); las técnicas las declara la estrategia, en su bloque `nivel_1` (id, módulo, marcos, parámetros), y son módulos Python individuales bajo una estructura que refleja la jerarquía (ADI); el log central registra técnica, parámetros, cobertura, cálculo válido u omitido y motivo; la calibración recupera la conclusión de cada técnica por corte; la detección de patrones queda para la versión 2. Qué no dicen: la lista de técnicas (se parte de las siete de `murphy.json`: tendencia, soporte_resistencia, patrones_precio, confirmacion_volumen, medias_moviles, rsi, macd), el formato de entrada y salida, ni cómo se muestran. Plan: épico #40; contrato #41 y medias móviles #42 (hechos en la primera entrega), resto del catálogo #43, marcos 1W/1M/5min #44, persistencia y log #45, referencia al grafo #46, ejecución puntual visible #47, integración con el nivel 2 #48, patrones #49. Parámetros de cada técnica: los declara la estrategia y su edición desde la aplicación queda en #38.
52. **Contrato común de técnica** (propuesto, pendiente de validación). Una técnica recibe una solicitud JSON (técnica, parámetros, corte, instrumento y datos: último valor, curva intradiaria, curva anual normalizada y referencia opcional al grafo) y devuelve un JSON (técnica, versión, marco, parámetros, corte, instrumento, estado, motivo, cobertura, resultado, referencias). Estados: VALIDO, OMITIDO (falta un parámetro, falta cobertura, técnica o marco no disponibles; con motivo) y FALLIDO (error interno; no detiene a las demás técnicas). El formato es idéntico con datos simulados o reales: el nivel 1 no sabe el origen; el único lugar que conoce lo simulado es `backend/simulation_inputs.py`. Nunca usa información posterior al corte. Código en `backend/nivel1/` (contrato, registro, ejecutor y `tecnicas/`). Importes en centavos. Un módulo solo se ejecuta si está en el registro; lo que la estrategia declara y no existe se omite con motivo.
53. **Primera técnica: medias_moviles** (pendiente de validación). Media simple de los cierres diarios cerrados (el día del corte no cuenta) sobre la curva anual normalizada; compara el último valor con cada media (arriba, abajo o igual y distancia en %) e informa el orden entre la media corta y la larga. Los periodos los define la estrategia (Murphy: 20 y 50); sin el parámetro la técnica se omite, no se aplica un valor por defecto. Si falta cobertura para algún periodo se omite toda la técnica (cálculo válido u omitido, como piden las bases); queda a revisar si conviene aceptar resultados parciales (#42).
54. **Caja negra o ejecución puntual del nivel 1: pendiente del titular.** El titular preguntó si el nivel 1 queda como caja negra o si se puede ejecutar cada técnica sobre una empresa y entender el resultado, sin llenar la pantalla. Las bases dejan el nivel 2 como caja negra con salida JSON; para el nivel 1 piden registrar cada resultado y recuperar la conclusión de cada técnica por corte, pero no definen pantalla. La implementación actual ya devuelve un JSON por técnica, así que ambas opciones siguen abiertas. Issue #47.
    Resuelta por el titular (20/12/2026): se mantiene lo de las bases. La conclusión de cada técnica queda registrada en el log por corte y se consulta en la calibración, para entender por qué se decidió esperar, comprar o vender. Ver durante el día, en el gráfico, qué dijo cada técnica queda como idea a evaluar más adelante, sin complejizar ahora (#47 baja de prioridad).
55. **Todo lo controlable debe quedar registrado** (titular, 20/12/2026). No se busca el 100 % de acierto: hay una parte de suerte, azar y hechos que no se controlan. Todo lo demás (cada técnica del nivel 1, cada capa y cada decisión, incluida la interpretación de la IA del nivel 2) debe registrarse en el log por corte, con los datos que tenía, para poder juzgar después, junto con el titular, si la decisión fue correcta, si faltaron datos o por qué la apreciación resultó distinta de lo ocurrido. Consecuencia: la persistencia y el log por corte y técnica (#45) pasan a ser el siguiente paso del nivel 1 y deben guardar entrada usada, parámetros, cobertura, estado, motivo y resultado de cada técnica.
56. **Incidencias: transversal a todos los niveles** (titular, 20/12/2026: además de qué se decidió, debe quedar registrado qué no se pudo obtener y por qué, para filtrar todos los problemas del día). Lo que dicen las bases (`log_central.md`, `informacion_incompleta.md`, `motor_decisiones_detalle.md`): un único log para todos los niveles; registrar también los problemas que permiten continuar; distinguir resultado de la operación, gravedad y estado de seguimiento (abierta, en revisión, resuelta; una crítica resuelta sigue apareciendo ese día; leer una alerta no la resuelve); enlazar las omisiones con el fallo original (causa y consecuencias); una espera deliberada sin errores no es una incidencia; una incidencia técnica no equivale a esperar ni a un error de pronóstico; para una técnica Python que falla: registrar, aislar ese resultado, evaluar las demás y bloquear solo las decisiones que dependan de ella si era indispensable; la gravedad la fija la estrategia (insumos obligatorios o complementarios), no la técnica. Qué existe hoy: solo `broker_account_events` (auditoría de cuenta) y `broker_sim_events` (agenda); no hay log central. Aplicado al nivel 1: toda respuesta distinta de VALIDO lleva `incidencia: true` y un `codigo` legible por máquina (PARAMETRO_AUSENTE, DATOS_AUSENTES, COBERTURA_INSUFICIENTE, ULTIMO_AUSENTE, TECNICA_NO_REGISTRADA, MARCO_NO_ADMITIDO, ERROR_INTERNO), además del motivo; la técnica no declara gravedad. Pendiente de definir con el titular: cómo declara la estrategia qué técnicas son obligatorias y cuáles complementarias (el template actual no lo tiene) y el catálogo de códigos común a todos los niveles. Issue transversal del log central: ver #50.
57. **Estrategia por autor, técnicas elegidas por cada estrategia y método de trabajo del nivel 1** (titular, 20/12/2026). (a) Cada estrategia está vinculada a su autor; hoy se parte del ejemplo de Murphy (`murphy.json`). La meta a largo plazo es un generador de estrategias a partir de libros de otros autores y que la calibración responda, sobre una acción, qué habría hecho cada uno; el camino hasta ahí no está definido. (b) Declarar qué técnicas son obligatorias y cuáles complementarias es una idea verde: no se define ahora ni se modifica el template; la gravedad de una incidencia queda vacía hasta entonces (decisión 56). (c) Que cada estrategia elija qué técnicas usa ya es el diseño de las bases (bloque `nivel_1.tecnicas` de la estrategia); se mantiene. (d) Método: la primera técnica de Murphy (`medias_moviles`) se desarrolla de punta a punta con su log e incidencias y sirve de plantilla para las demás. (e) Código: `backend/central_log.py` y la tabla nueva `broker_central_log` (decisión 56, #50): toda técnica deja un RESULTADO con parámetros, cobertura y resultado calculado; si no es VALIDO deja además una INCIDENCIA enlazada, que nace ABIERTA; el seguimiento (abierta, en revisión, resuelta) se cambia agregando eventos y no borra la causa; se puede consultar por jornada, nivel, componente, tipo, código, instrumento y técnica, y excluir las resueltas sin perderlas. Pendiente en #50: registrar decisiones de los niveles 2 a 4, vínculos con órdenes, consulta desde la aplicación, catálogo común de códigos y gravedad.
58. **Códigos de incidencia: lista común que crece según haga falta** (titular, 20/12/2026). Un código nombra el tipo de problema (por ejemplo `COBERTURA_INSUFICIENTE`), no al autor ni a la técnica: el mismo código puede repetirse en técnicas y autores distintos, porque el módulo de la técnica es el mismo y cambian los parámetros que declara cada estrategia. Se agregan códigos al aparecer cada caso, con una sola regla: un código significa lo mismo en todas partes y no se duplica con otro nombre.
59. **Recorrido de punta a punta con una sola técnica** (titular, 20/12/2026). En vez de terminar el nivel 1 completo y después el 2, se arma el recorrido de los cuatro niveles con una sola técnica (`medias_moviles`, de Murphy) para descubrir temprano qué pide cada nivel al anterior; luego se suman las demás técnicas y autores sin cambiar la estructura. No se esperan buenos resultados con una técnica: se prueba la cañería (datos, resultados, incidencias, log y pantalla). El nivel 1 queda concluido temporalmente. Orden: nivel 4 (ciclo del corte, #54), nivel 2 (#52), nivel 3 (#53) y estrategias con vigencias elegibles desde la aplicación (#51). Hasta que el nivel 2 pueda usar Ollama, la primera versión usa un intérprete de prueba con la misma entrada y salida (propuesto; pendiente saber dónde corre Ollama; no está en las bases). Las bases ya fijan: una única estrategia activa, historial de vigencias, cambios entre ciclos completos y órdenes atribuidas a la estrategia vigente al decidir (I-039); el titular agrega que el cambio se hace desde la aplicación, con cierre de la anterior y fecha de inicio de la nueva.
60. **Primer enganche del ciclo del corte** (implementación, pendiente de validación). En cada corte de la simulación (`simulation.store_cut`), `backend/cycle.py` ejecuta el nivel 1 de la estrategia vigente sobre los cinco instrumentos y registra en el log central RESULTADO e INCIDENCIA de cada técnica. La estrategia vigente es hoy Murphy, leída de `docs/estrategias` (`backend/strategies.py`), aunque su estado sea BORRADOR: se usa para la simulación; las vigencias reales son #51. Una técnica declarada y todavía no desarrollada se avisa una sola vez por jornada (incidencia TECNICA_NO_REGISTRADA), no por corte ni por instrumento, para no tapar el log con 6 avisos por corte; sigue visible como incidencia abierta para filtrarla.
61. **Dónde corre Ollama** (titular, 20/12/2026; coincide con la ficha de infraestructura, I-044 e I-046). Tres etapas: (1) PC personal con Ollama local, que no está encendida todo el día; (2) la máquina virtual de trabajo (Windows 11, siempre encendida, con la cantidad de hilos ampliada; la cifra exacta está sin comprobar), para que Broker corra solo sin que el titular lo observe; (3) un servidor alojado en Internet que pueda consultarse a demanda. Consecuencias: la dirección de Ollama y el modelo deben ser configurables y no fijos en el código (decisión 46, #38); el motor y Ollama van juntos y se miden en cada etapa contra el intervalo de diez minutos por corte; no se presupone GPU en la VM. Pendiente: inventario de la VM (procesadores lógicos, memoria, espacio libre, aceleración) y medir un barrido simulado. El nivel 2 arranca con un intérprete de prueba (decisión 59) y Ollama se conecta después por esa dirección configurable.
62. **Vigencias de estrategia desde la aplicación** (implementación de la decisión 59 y de I-039; pendiente de validación). Tabla nueva `broker_strategy_terms` (estrategia, versión, inicio, fin, quién la cambió). Una única vigente para toda la aplicación; elegir otra cierra la anterior en el mismo instante en que abre la nueva; el historial no se borra. Solo el administrador cambia la estrategia (igual que los demás ajustes globales). Cada ciclo consulta la vigente una sola vez al empezar el corte, así que un cambio nunca afecta a un corte ya iniciado. Mientras nadie elija, rige Murphy, la única disponible, marcada «por defecto» y sin inventar un historial. Las estrategias disponibles son los JSON de `docs/estrategias` (sin el template). Pantalla: botón «Estrategia» de la barra superior, con la vigente, el selector para el administrador y el historial. Pendiente (#51): registrar el cambio de estrategia en el log central, atribuir cada orden a la estrategia vigente al decidir (depende del nivel 3) y que el generador de templates agregue autores.
