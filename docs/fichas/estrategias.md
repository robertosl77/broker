# Estrategias globales de Broker y comparación retrospectiva

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-039:** [contrato de estrategia global](estrategia_global.md). Una estrategia operativa para toda la aplicación; ninguna asignación por empresa o lote. Las referencias históricas incompatibles quedan superadas.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

[Mapa de ideas](../ideas.md) · [Proyección](proyeccion.md) · [Calibración](calibracion.md)

## Objetivo

Estimar el siguiente precio objetivo de una sola empresa y el plazo en que podría alcanzarlo. Para una venta se estudia el próximo pico alcanzable y para una compra, el próximo valle. El horizonte inicial es intradiario. La modalidad de la orden se evalúa después. El barrido de empresas queda fuera de esta capa.

## Contrato de entrada del nivel dos

| Entrada | Condición |
| --- | --- |
| Intención de compra o venta | Obligatoria |
| Curva intradiaria hasta el corte | Obligatoria |
| Último precio de mercado y hora efectiva | Obligatoria |
| Grafo de noticias disponible al corte | Obligatoria |
| Curva anual normalizada por eventos corporativos, incluidos splits | Cuando el análisis anual esté habilitado |

Queda pendiente definir la estructura, formato, tipos de datos, validaciones y mecanismo de entrega de cada entrada. La configuración determina las técnicas habilitadas y la estrategia de interpretación; queda pendiente definir cómo se selecciona y transmite dicha configuración en cada invocación. Los nuevos módulos registrados y habilitados deben incorporarse a la ejecución sin modificar las demás técnicas.

## Entradas y responsabilidades

1. Recibir la intención de compra o venta, la curva intradiaria hasta el corte, la última cotización con su hora y el [grafo de noticias](noticias.md#grafo-de-noticias) de la empresa disponible al corte. Cuando el análisis histórico esté habilitado, recibir también la curva anual normalizada. El nivel superior identifica la empresa. La proyección individual no exige su nombre ni su identificador. Queda pendiente decidir si se requiere el tipo de instrumento.
2. El coordinador Python invoca las [técnicas habilitadas](ADI.md) para ese intervalo y reúne sus respuestas JSON. Python calcula y valida los valores numéricos.
3. La configuración selecciona una estrategia de interpretación mediante el patrón Strategy. El modelo local ejecutado con Ollama interpreta en conjunto los JSON de las técnicas y el grafo de noticias recibido, considerando impactos directos e indirectos, positivos, negativos o inciertos, según los criterios de esa estrategia. Explicita las señales que coinciden, las que se contradicen y la evidencia faltante.
4. Todas las estrategias reciben los mismos datos y devuelven la misma estructura: estrategia y versión, corte, precio de referencia, precio objetivo estimado, horizonte, dirección y fundamentos. Si la evidencia no permite estimar un precio, devolver el objetivo vacío y explicar qué falta.

El grafo es una entrada obligatoria del nivel dos (I-008). Su diseño se definirá en el bloque Noticias; todas las estrategias reciben el mismo grafo disponible al corte.

## Flujo general del nivel dos

1. Recibir los inputs definidos en el contrato de entrada.
2. Leer la configuración y validar integridad, vigencia y disponibilidad de los datos requeridos. La curva anual, si está habilitada, debe llegar previamente normalizada, incluidos los ajustes por splits; no duplicar ajustes.
3. Ejecutar mediante el coordinador Python todas las técnicas registradas y habilitadas que correspondan a los horizontes configurados, incluidas las nuevas incorporaciones compatibles. Reunir sus resultados JSON y distinguir omisiones por configuración de falta de evidencia.
4. Incorporar el contexto del grafo de noticias y, cuando esté habilitado, el contexto anual normalizado y sus resultados técnicos.
5. Seleccionar la estrategia de interpretación configurada para la invocación. Permitir comparar distintas estrategias sobre el mismo corte y evidencia.
6. Invocar el modelo local mediante Ollama para interpretar conjuntamente la evidencia según la estrategia seleccionada, sin delegar los cálculos técnicos en la IA.
7. Devolver el precio objetivo, horizonte, dirección, fundamentos, estrategia y versión, corte y precio de referencia. Si la evidencia es insuficiente, devolver un objetivo vacío con su explicación.
8. Conservar las entradas o sus referencias reproducibles, configuración, versiones y resultados para auditoría y calibración posterior. No emitir órdenes ni decidir la modalidad de operación en esta capa.

Este flujo es funcional; quedan pendientes las interfaces, la persistencia, las validaciones concretas y la implementación.

## Contexto histórico configurable

[I-009 e I-010](../ideas.md#registro-de-ideas). La proyección puede seguir siendo intradiaria aunque considere la tendencia de los últimos doce meses. El coordinador ejecuta las técnicas habilitadas para cada horizonte y Ollama interpreta sus resultados junto con el grafo de noticias. El análisis anual puede deshabilitarse sin desactivar el intradiario. La curva anual, cuando se utilice, debe llegar [normalizada](ADI.md#contexto-histórico-y-normalización). Los horizontes intermedios podrán derivarse del histórico anual si su resolución lo permite. Conservar la configuración y los datos del corte para comparar resultados con y sin contexto anual. Las técnicas concretas por horizonte quedan pendientes.

## Estrategias intercambiables

- **Roberto–ChatGPT** conserva los criterios propios elaborados en el proyecto.
- **Murphy** se basará en *Análisis técnico de los mercados financieros*, de John J. Murphy. Falta documentar las reglas concretas de interpretación y distinguir los criterios del autor de las adaptaciones propias.
- **Futuras estrategias** se incorporan con el mismo contrato. Una vez registradas, se puede cambiar de estrategia por configuración sin reescribir las técnicas, el coordinador ni la integración con Ollama.

## Historial

2026-12-19 · Se acuerda separar el cálculo de cada técnica de la interpretación intercambiable para comparar proyecciones por empresa. Quedan pendientes el modelo local concreto y las reglas detalladas de cada estrategia.


## I-016 · Arranque intradiario y doble calibración

Ver [motor de decisiones](motor_decisiones.md). Horizonte intradiario inicialmente único habilitado; otros previstos y deshabilitados. Memoria persistente de proyecciones y objetivos independiente de órdenes IOL. Propuesta de Ollama en nivel 3 con validaciones Python, comparación de estrategias y calibraciones separadas de proyección y decisión. Simulación inicial propuesta; ejecución real y criterios pendientes.


## I-018 · 2026-12-19 · Estrategias configurables, operación real y evidencia

Decisión explícita del usuario: operación real desde el inicio, sin etapa de simulación operativa. Sustituye la propuesta de simulación inicial de I-016. No constituye autorización para enviar órdenes ahora; límites, controles y habilitación de ejecución pendientes. Comparación retrospectiva de estrategias durante calibración sí requerida, sin órdenes adicionales.

Registrar toda decisión, incluso esperar/no operar, con motivos, entradas al corte, versiones, configuración, proyecciones, órdenes, estados, ejecuciones y resultados reales. Visualizar al cierre para calibrar nivel 2 y nivel 3 por separado. Reejecutar estrategia alternativa con información disponible al corte original, sin datos futuros; comparar precio proyectado y decisión, distinguiendo resultados contrafactuales de ejecuciones reales.

Idea propuesta por usuario: componente Python generador de estrategias a partir de libros/documentación/metodologías mediante IA. Extraer principios, técnicas, reglas de proyección y decisión, invalidación e instrucciones Ollama; conservar referencias a fuente y distinguir inferencias/adaptaciones propias. Propuesta de nombre generador_estrategias.py. Resultado estructurado (JSON candidato, formato pendiente), revisión y validación antes de habilitar para operación real. No ejecutar código o instrucciones arbitrarias extraídas de documentos.

Propuesta complementaria: administrador_estrategias.py transversal a niveles 2 y 3 para registrar, configurar, versionar, habilitar y seleccionar estrategias, incluyendo Murphy y alternativas. Separar reglas comunes obligatorias de reglas particulares. Definir contrato, incorporación de nuevas estrategias, compatibilidad de técnicas, validación y selección por nivel; no asumir que un libro proporciona reglas completas o inequívocas. Diseño pendiente, sin implementación.


## I-020 · Template universal de estrategias

Referencia inicial propuesta: John J. Murphy, Análisis técnico de los mercados financieros. No se ha consultado el texto íntegro ni validado una estrategia operativa contra capítulos/páginas; se requiere obtener una fuente autorizada antes de atribuir reglas específicas. Template preliminar universal, no exclusivo de Murphy.

Bloques: identificación (id, autor, versión, fuentes y estado de validación); principios; configuración (horizontes y parámetros); nivel 1 (técnicas requeridas, identificadores y parámetros); nivel 2 (interpretación, proyección, horizonte, incertidumbre, invalidación); nivel 3 (compra, venta, espera, objetivos, lotes, modalidades, reglas de decisión); riesgo particular; instrucciones Ollama separadas por nivel; calibración (métricas y evidencias). Diferenciar reglas originales documentadas, adaptaciones propias e hipótesis pendientes. Cada regla debe poder vincularse a evidencia, fuente y versión.

Propuesta JSON declarativo versionado, validable por esquema; referenciar módulos Python registrados, no ejecutar código arbitrario. Reglas generales obligatorias del motor prevalecen sobre estrategias. Estrategia incompleta o incompatible no se habilita para órdenes reales. Comparación retrospectiva con entradas al corte original. Horizonte inicial intradiario, operación real según I-018, sin autorización de órdenes en esta etapa documental. Generador de estrategias y administrador consumirán el mismo contrato. Pendiente estudiar el libro, definir esquema formal, reglas concretas, pruebas y validación.

## I-021 · 2026-12-19 · Template y estrategia de referencia

Se guardan los borradores JSON v0.1.0. Murphy será la única estrategia elaborada manualmente como referencia inicial. Elder (Trading for a Living), Kaufman (Trading Systems and Methods) y Davey (Algo Trading Cheat Codes) servirán para contrastar el template y probar posteriormente generador_estrategias.py; no se crean manualmente sus estrategias. Ambos JSON permanecen deshabilitados. Pendientes: contraste bibliográfico de atribuciones y parámetros, acceso textual a Kaufman, JSON Schema formal, contratos y registro de módulos, controles de riesgo y aprobación humana. No se autoriza implementación ni ejecución de órdenes.

Archivos: [template](../estrategias/template_estrategia.json) y [Murphy](../estrategias/murphy.json).

## I-022 · 2026-12-19 · Generación reproducible de estrategias

El usuario requiere documentar cómo transformar un libro y el template en un JSON de estrategia, sin reconstruir el método al implementar. Ver [especificación y prompt del generador](../estrategias/generador_estrategias.md). Incluye extracción por secciones, trazabilidad, mapeo, validación, revisión y pruebas. Docs debe permitir construir la aplicación sin depender de conversaciones previas; revisar completitud y coherencia antes del desarrollo. Detalles técnicos pendientes en la especificación. No se inicia implementación.

## I-026 · 2026-12-19 · Prioridad V1 y alcance V2

Ver [detalle de acuerdos](motor_decisiones_detalle.md). V1 prioriza proyección intradiaria; nivel 2 separa proyección principal y atributo multihorizonte opcional, validado independientemente. Persistir estados consultables de calibración por proyección y decisión/operación, vencimientos y evidencia; no confundir ejecución con calibración. V2 aprobada para patrones de curvas I-023 (técnica nivel 1 consumida por nivel 2, extensibilidad y atribución propia explícita) y rentabilidad global I-025 (componente transversal, nivel 3 y segunda revisión nivel 4, antigüedad y tiempo en pérdida). No habilitar estas funciones V2 en V1. Permanencia y fallback aún pendientes; no se inicia implementación.

## I-036 · Minuta 01 cerrada — límite temporal de cantidad para calibración

Aprobado por Roberto el 19/12/2026. El máximo de unidades por operación de compra es un control operativo global del motor común, temporal, configurable y deshabilitable; no es una regla de inversión ni un parámetro particular de una estrategia. Inicialmente una unidad por operación e instrumento, para distribuir capital entre oportunidades, obtener diversidad de experiencias reales de compra y venta y enriquecer el log de calibración diaria. El primer mes es referencia, no vencimiento automático. Roberto puede modificar el máximo a 5, 10 u otro entero positivo o deshabilitarlo para permitir cantidades hasta el saldo efectivamente disponible, descontando costos y reservas y respetando concentración y demás controles comunes. Los valores 5 y 10 son ejemplos, no cambios autorizados ahora. No hay tope diario de operaciones ni obligación de operar para generar muestras. No forzar ventas ni alterar horizontes por calibración. Registrar configuración efectiva, cantidad propuesta y autorizada, restricciones y motivos, ejecuciones y resultados; conservar versiones y distinguir efectos de restricciones operativas de errores de estrategia. Revalidar antes de enviar órdenes; no alterar retroactivamente lotes ni registros. Mantener reglas de cada autor: Murphy amplía posiciones ganadoras con cantidades decrecientes según borrador pendiente de validación bibliográfica; si el último lote es una unidad entera no puede ampliarlo bajo esa regla. Roberto–ChatGPT puede evaluar compras adicionales ante caídas justificadas. No adaptar Murphy ni trasladar el límite al JSON particular por esta incompatibilidad temporal. Al elevar o deshabilitar el límite, las estrategias podrán aplicar sus cantidades propias cuando sus reglas y controles comunes lo permitan. No dividir órdenes para eludir el máximo. Calibrar diariamente proyecciones y decisiones con evidencia disponible, dejando resultados aún no observables pendientes. Retirada la propuesta A de I-035 de parametrizar el máximo por estrategia; minuta 01 cerrada respecto de esta incompatibilidad. Validación bibliográfica general sigue pendiente. No se implementa ni se cambia configuración real.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 4 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.


## I-039 · Minuta 04 cerrada — estrategia global

Aprobada por Roberto el 19/12/2026. Fuente normativa: [contrato funcional de estrategia global](estrategia_global.md). Una única estrategia activa y versionada para toda la aplicación, historial de vigencias, cambios entre ciclos completos. Todos los lotes se evalúan bajo la nueva estrategia sin migración ni modificación retroactiva. Atribuir órdenes inmediatas o programadas al instante de decisión de Broker, no a ejecución externa IOL; vincular decisiones, órdenes y ejecuciones. Reevaluar pendientes sin cancelación automática. Calibración individual y acumulada independiente, incluso con nuevos autores, sin efectos operativos ni información futura. Preservar evidencia y versiones. Supera referencias a estrategia por empresa o lote, incluida I-038 en ese aspecto exclusivamente. Minuta 04 cerrada funcionalmente; detalles técnicos y pruebas pendientes. Minuta 05 resuelta posteriormente en I-040.

## Auditoría bibliográfica de autores · 22/12/2026

La [base documental de Murphy](../estrategias/murphy.md) registra la auditoría incremental solicitada por el titular, inventario, reglas verificadas, propuestas y brechas de Nivel 1/2/3. Se mantiene separada del [JSON ejecutable](../estrategias/murphy.json). Relacionada con I-022, I-037, I-039, I-040 y [#96](https://github.com/robertosl77/broker/issues/96). La selección interna de técnicas de una estrategia es distinta de combinar estrategias de autores distintos y del grafo de noticias. No cambia el contrato vigente ni habilita implementación. Consultar allí el estado y las fuentes, no duplicar reglas ni parámetros en esta ficha.

## I-076 · Entrada alternativa en Roberto IA

Pedido del titular del 27/12/2026: estudiar una orden al precio observado y una a un gatillo programado de rebote como alternativas de la misma intención. No atribuir a Elder ni modificar sus reglas. El límite total por intención no se duplica; contemplar reservas, cancelación de la alternativa, ejecución parcial o simultánea, costos y tope por empresa. Comparar en simulación. [Issue #114](https://github.com/robertosl77/broker/issues/114). Solo registro, prioridad y desarrollo pendientes.

**Acuerdo de diseño del 27/12/2026 (decisión 225):** OCO (One Cancels the Other) exclusivamente para Roberto IA. La intención común tiene un identificador, cantidad total autorizada y presupuesto de capital compartidos. Alternativa A: orden limitada al precio observado, sin exigir la ruptura adicional. Alternativa B: entrada condicionada al gatillo de recuperación. Al confirmarse la ejecución completa de una, cancelar la otra; ante ejecución parcial, ajustar la cantidad restante del grupo y cancelar lo que exceda ese remanente. La ejecución simultánea, los saltos de precio, la falta de volumen y las confirmaciones tardías de cancelación se deben probar explícitamente; sin garantía de exclusión/cantidad total no habilitar doble envío real. Verificar factibilidad en IOL antes de autorizar operaciones reales (sin asumir soporte OCO nativo). El acuerdo no define todavía un umbral de separación, elección del gatillo, política exacta ante señales invalidadas o comisiones de órdenes parciales. Comparar A sola, B sola, OCO y, para distinguir latencia de la regla, esperar el evento de ruptura antes de emitir una orden, bajo iguales datos y controles, sin anticipar barras. Medir distancia observada/activación/fill, tiempos, ejecuciones omitidas, comisiones, neto y exposición. No alterar los autores ni programar todavía.

## I-081 · Organización de estrategias y técnicas

27/12/2026 — [Issue #120](https://github.com/robertosl77/broker/issues/120). El titular pidió revisar por separado los parámetros propios de Elder, Roberto IA y futuras estrategias; las técnicas de Nivel 1 son herramientas reutilizables con entradas y salidas definidas, independientes del autor que las invoca. Auditar el catálogo, sus parámetros y dependencias, su uso desde las estrategias y la presentación en Parámetros. Proponer estructura y migración sin duplicar configuraciones ni alterar reglas o resultados. **Standby: no se autoriza todavía la reorganización; solo el registro.**

## I-083 · Bitácora evolutiva de Roberto IA

27/12/2026 — El titular solicita construir en paralelo nuestra estrategia a partir de sus preferencias mientras compara autores. Consultar y actualizar la [bitácora de Roberto IA](../estrategias/roberto_ia.md), [issue #123](https://github.com/robertosl77/broker/issues/123). Se distinguen criterio propio, evidencia, regla de autor e hipótesis pendiente; no se altera la estrategia de un autor ni se programa una regla nueva sin aprobarla.
