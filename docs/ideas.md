# Mapa de ideas de Broker

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](fichas/informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-039:** [contrato de estrategia global](fichas/estrategia_global.md). Una estrategia operativa para toda la aplicación; ninguna asignación por empresa o lote. Las referencias históricas incompatibles quedan superadas.

> **Vigencia I-038:** la coexistencia de objetivos de compra y venta está aprobada; la emisión simultánea depende de IOL y controles comunes. Ver decisión I-038 al final.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](fichas/contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

[Cómo registrar y priorizar](procedimientos/ideas.md) · [Ficha para copiar](fichas/plantilla.md) · [Decisiones](decisiones.md)

## Bloques y dependencias

| Bloque | Pregunta que resuelve | Qué aporta a los demás |
| --- | --- | --- |
| [Controles](fichas/controles.md) | ¿Qué se revisa en cada corte? | Define el momento, el orden y los datos disponibles para el ADI. |
| [Noticias](fichas/noticias.md) | ¿Qué novedades afectan a las empresas en cartera o seguimiento? | Mantiene conocimiento persistente para proyección, normalización de precios, calibración y REA. |
| [ADI](fichas/ADI.md) | ¿Qué decisión se justifica para cada empresa? | Aporta fundamentos al registro histórico y conclusiones al REA. |
| [Estrategias](fichas/estrategias.md) | ¿Qué precio objetivo proyecta cada estrategia para una empresa y en qué plazo? | Permite comparar interpretaciones del mismo corte. |
| [Motor de decisiones](fichas/motor_decisiones.md) | ¿Qué hacer con las proyecciones según horizonte, lotes y cartera? | Estudio abierto de decisiones de inversión. |
| [Proyección](fichas/proyeccion.md) | ¿Qué recorrido se estima y en qué plazo? | Permite comparar las cuatro modalidades y esperar. |
| [Calibración](fichas/calibracion.md) | ¿Qué se anticipó y qué ocurrió? | Permite revisar los criterios del ADI. |
| [REA](fichas/REA.md) | ¿Qué necesita ver el usuario en la alerta? | Resume el corte y permite pedir el ADI de una empresa. |

El REA también necesita datos de cuenta y ejecuciones verificadas. Una recomendación del ADI por sí sola nunca acredita una operación.

## Registro de ideas

| ID y fecha | Idea o pregunta | Bloque | Estado y prioridad | Próximo paso |
| --- | --- | --- | --- | --- |
| I-001 · 2026-12-19 | ¿Qué información seguirá en la planilla si la aplicación asume parte del proceso? | Transversal | Abierta · sin priorizar | Identificar los registros que se deben conservar antes de decidir sobre la planilla. |
| I-002 · 2026-12-19 | Delimitar qué hace el titular, qué hace el asistente y qué podría hacer la aplicación. | [Controles](fichas/controles.md) | Por definir · sin priorizar | Revisar con el titular quién analiza, valida y registra cada paso. |
| I-003 · 2026-12-19 | Extender proyecciones a otras ruedas. | [Proyección](fichas/proyeccion.md) | Futura | Definir horizontes y validación. |
| I-004 · 2026-12-19 | Medir el acierto por herramienta y contexto. | [Calibración](fichas/calibracion.md) | En estudio | Definir métricas y muestra. |
| I-005 · 2026-12-19 | Revisar la restricción inicial si aumenta la frecuencia de análisis. | [Controles](fichas/controles.md) | Propuesta | Evaluar intervalos de cinco minutos sin cambiar todavía las reglas. |
| I-006 · 2026-12-19 | Interpretar los resultados de Python con IA local sin pago por token. | [Estrategias](fichas/estrategias.md) | Rol definido | Precisar el modelo para Ollama y las reglas de cada estrategia. |
| I-007 · 2026-12-19 | Buscar noticias nacionales e internacionales con Gemini a intervalos configurables. | [Noticias](fichas/noticias.md) | Propuesta | Validar cuotas y búsqueda web. |
| I-008 · 2026-12-19 | Entregar al nivel dos un grafo de noticias con impactos directos e indirectos, positivos o negativos. | [Noticias](fichas/noticias.md) · [Estrategias](fichas/estrategias.md) · [ADI](fichas/ADI.md) | Requisito aprobado · sin priorizar | Ver I-011; definir contratos y almacenamiento. |
| I-009 · 2026-12-19 | Incorporar contexto anual configurable a la proyección intradiaria del nivel dos. | [ADI](fichas/ADI.md) · [Estrategias](fichas/estrategias.md) | Requisito aprobado · sin priorizar | Definir técnicas por horizonte y calibración. |
| I-010 · 2026-12-19 | Normalizar curvas históricas por eventos corporativos antes de entregarlas al nivel dos. | [ADI](fichas/ADI.md#contexto-histórico-y-normalización) | Requisito aprobado · sin priorizar | Ver I-012; validar ajustes de IOL. |
| I-011 · 2026-12-19 | Componente Python transversal de grafo persistente, inicialización histórica progresiva y actualización incremental con Gemini, conservación de relaciones y cobertura visible. | [Noticias](fichas/noticias.md#componente-transversal-de-conocimiento-financiero-python) | Requisito definido · sin priorizar | Validar cuotas, fuentes, persistencia, contratos y planificación. |
| I-012 · 2026-12-19 | Componente Python independiente para obtener de IOL, normalizar y persistir curvas anuales una vez por rueda, después del grafo de noticias y antes del consumo por nivel cuatro. | [ADI](fichas/ADI.md#componente-python-de-históricos-anuales-i-012) | Requisito definido · sin priorizar | Definir planificador, contratos, persistencia y verificar ajustes de IOL. |

| I-013 · 2026-12-19 | Agenda centralizada por mercado, aplicación disponible 24 h, noticias antes de apertura, históricos por primera consulta de rueda y análisis por intervalo. | [Controles](fichas/controles.md#agenda-centralizada-por-mercado-i-013) · [ADI](fichas/ADI.md) | Pauta arquitectónica crucial · no definitiva | Verificar disponibilidad de IOL y definir agenda, calendarios y disparadores. |

| I-014 · 2026-12-19 | Estudiar motor de decisiones de inversión, proyecciones por horizonte, clasificación de lotes y acceso compartido a IOL. | [Motor de decisiones](fichas/motor_decisiones.md) | Estudio crucial · abierto | Definir criterios, contratos y responsabilidades antes de cerrar nivel tres. |
| I-015 · 2026-12-19 | Definir nivel 2 proyector, nivel 3 motor y nivel 4 barrido. | [Motor de decisiones](fichas/motor_decisiones.md) · [ADI](fichas/ADI.md) | Jerarquía aprobada | Estudiar diseño interno del motor. |
| I-016 · 2026-12-19 | Arranque intradiario, memoria de objetivos, Ollama en nivel 3 y doble calibración. | [Motor de decisiones](fichas/motor_decisiones.md) | Pauta inicial aprobada · diseño pendiente | Definir simulación, métricas y habilitación progresiva. |
| I-017 · 2026-12-19 | Flujo funcional del nivel 3 y pendientes de diseño. | [Motor de decisiones](fichas/motor_decisiones.md) | Base funcional aprobada | Continuar con estrategias de decisión. |
| I-018 · 2026-12-19 | Operación real inicial, generación y administración de estrategias, comparación retrospectiva y evidencia completa. | [Estrategias](fichas/estrategias.md) · [Motor](fichas/motor_decisiones.md) | Operación real definida · componentes propuestos | Diseñar contratos, validación y controles. |
| I-019 · 2026-12-19 | Organizar módulos Python físicamente por nivel funcional y separar transversales. | [ADI](fichas/ADI.md) | Requisito aprobado | Definir nombres y estructura interna al diseñar la aplicación. |
| I-020 · 2026-12-19 | Template universal de estrategias basado inicialmente en Murphy. | [Estrategias](fichas/estrategias.md) | Propuesta de diseño | Consultar fuente y definir contrato formal. |

| I-021 · 2026-12-19 | Template JSON y ejemplo Murphy; demás autores mediante generador Python. | [Estrategias](fichas/estrategias.md) · [Template](estrategias/template_estrategia.json) · [Murphy](estrategias/murphy.json) | Borradores guardados | Validar fuentes, esquema y contratos. |

| I-022 · 2026-12-19 | Procedimiento reproducible y prompt del generador de estrategias desde libros. | [Especificación](estrategias/generador_estrategias.md) | Requisito aprobado · diseño documentado | Formalizar contratos y probar con autores de I-021. |

| I-023 · 2026-12-19 | Persistencia y reutilización de patrones de curvas de cotización para análisis y aprendizaje. | [Detalle §8](fichas/motor_decisiones_detalle.md#8-patrones-de-curvas--i-023-pendiente) | V2 aprobada · diseño pendiente | Definir detección, almacenamiento, contexto, resultados, validación y uso en calibración; no implementar aún. |

| I-024 · 2026-12-19 | Motor multihorizonte condicionado, lotes independientes, autoridad Ollama/Python, delta, límites y calibración. | [Diseño detallado](fichas/motor_decisiones_detalle.md) | Acuerdos funcionales y viabilidad pendiente | Discutir permanencia, riesgo y contratos. |

| I-025 · 2026-12-19 | Rentabilidad global diaria y liberación de capital mediante ventas individuales en pérdida. | [Detalle](fichas/motor_decisiones_detalle.md) | V2 aprobada · diseño transversal acordado | Definir excepción al delta, reservas y segunda revisión. |

| I-026 · 2026-12-19 | Prioridad intradiaria V1, proyecciones separables, estados de calibración y alcance V2. | [Detalle](fichas/motor_decisiones_detalle.md) | Acuerdos de alcance | Formalizar contratos y validar viabilidad. |

| I-027 · 2026-12-19 | Calibración numérica automática, capital V1/V2, conciliación y ventas conjuntas de lotes. | [Detalle](fichas/motor_decisiones_detalle.md) | Acuerdos y pendientes explícitos | Resolver fills, imputación manual y permanencia. |

| I-028 · 2026-12-19 | Cierre funcional de lotes, ejecuciones parciales, regla manual delegada y verificación documental IOL. | [Detalle](fichas/motor_decisiones_detalle.md) | Aprobado funcionalmente | Validar API y contratos; continuar ciclo de órdenes. |

| I-029 · 2026-12-19 | Vigencia máxima configurable de objetivos, cancelación y reemplazo de órdenes IOL sin reiniciar plazo. | [Detalle](fichas/motor_decisiones_detalle.md) | Aprobado funcionalmente | Validar API, contratos, errores y duplicados. |

| I-030 · 2026-12-19 | Memoria, contingencias y contrato de niveles 4 y 3. | [Detalle](fichas/motor_decisiones_detalle.md) | Diseño V1 por delegación | Prioridad V1. Validar integración en simulación. |

| I-031 · 2026-12-19 | Barrido secuencial, agenda por mercado, seguimiento y calibración diaria. | [Orquestador](fichas/orquestador.md) | Diseño funcional V1 | Validar 10 frente a 15 minutos, API y tiempos. Hilos en V2. |

| I-032 · 2026-12-19 | Dos barridos, alta por nombre o IOL, ADI individual y REA consolidado. | [Orquestador](fichas/orquestador.md) | V1 · sustituye la exploración de I-031 | Probar altas y conciliación sin duplicados. |

| I-033 · 2026-12-19 | Revisar si la V1 se puede construir desde la documentación con una consola mínima. | [Revisión del backend](fichas/revision_backend_v1.md) | Diagnóstico · prioridad por acordar | Resolver reglas abiertas antes de habilitar operaciones. |
| I-040 · 2026-12-19 | Resolver faltantes entre componentes. | [Minuta 05](fichas/informacion_incompleta.md) | Cerrada funcionalmente · sin priorizar | Validar la matriz con simuladores. |
| I-041 · 2026-12-19 | Centralizar incidencias, decisiones y resultados de todos los niveles. | [Log central](fichas/log_central.md) | Definido funcionalmente · sin priorizar | Verificar filtros por día, tipo, nivel y estado y trazabilidad por operación. |
| I-042 · 2026-12-19 | Ver alertas del último corte y evolución diaria de la cuenta. | [Semáforo y tablero](fichas/log_central.md#i-042--semáforo-y-tablero-diario) | Diseño diferido · sin priorizar | Acordar indicadores y presentación durante el desarrollo. |
| I-043 · 2026-12-19 | Definir y documentar la infraestructura de Broker V1. | [Infraestructura](fichas/infraestructura.md) | Entorno inicial cerrado tentativamente | Medir capacidad y continuidad. [Tarea #5](https://github.com/robertosl77/broker/issues/5). |
| I-044 · 2026-12-19 | Pasar de PC personal a VM de trabajo y luego a servidor en Internet. | [Infraestructura](fichas/infraestructura.md) | Secuencia definida · I-043 | Validar viabilidad y capacidad por etapa en la [tarea #5](https://github.com/robertosl77/broker/issues/5). |
| I-045 · 2026-12-19 | Mantener la portabilidad sin exigir Docker Desktop. | [Infraestructura](fichas/infraestructura.md) | Restricción confirmada · ver I-046 | Verificar ejecución nativa en la [tarea #5](https://github.com/robertosl77/broker/issues/5). |
| I-046 · 2026-12-19 | Instalación nativa en VM Windows 11 sin servidor Linux. | [Infraestructura](fichas/infraestructura.md) | Cierre tentativo | Confirmar recursos asignados y rendimiento de Ollama. [Tarea #5](https://github.com/robertosl77/broker/issues/5). |
| I-047 · 2026-12-19 | Delegar las entregas hasta develop. | [Procedimiento](procedimientos/entrega.md) | Reemplazada por I-053 | Conservar como antecedente. |
| I-048 · 2026-12-19 | Visualizar jornada, operaciones y decisiones por empresa. | [Maquetado](fichas/maquetado.md) | Bosquejo inicial aprobado | [Prototipo](maquetado/broker.html) · [Tarea #8](https://github.com/robertosl77/broker/issues/8). |
| I-049 · 2026-12-19 | Alternar entre línea y velas por instrumento. | [Maquetado](fichas/maquetado.md) | Propuesta V2 · sin priorizar | Verificar cobertura OHLC y conservar marcas y corte. |
| I-050 · 2026-12-19 | Automatizar la jornada sin sesión y permitir pausa global. | [Orquestador](fichas/orquestador.md) | Definición funcional registrada | [Tarea #11](https://github.com/robertosl77/broker/issues/11) · Probar calendario, pausa y recuperación al implementar. |
| I-051 · 2026-12-19 | Restringir el acceso por cuenta de Google y prever conexiones individuales. | [Acceso](fichas/acceso.md) | Requisito V1 · multiusuario futuro | [Tarea #13](https://github.com/robertosl77/broker/issues/13) · Validar permisos y autonomía. |
| I-052 · 2026-12-19 | Comenzar el desarrollo de Broker V1 desde develop. | [Primer arranque](manuales/version-1.md) | Inicio autorizado · primera entrega | [Tarea #15](https://github.com/robertosl77/broker/issues/15) · Integrar proveedores en etapas posteriores. |
| I-053 · 2026-12-19 | Esperar la aprobación explícita de cada rama antes del pase a develop. | [Entrega](procedimientos/entrega.md) | Vigente | Presentar la rama al titular antes del PR. |
| I-054 · 2026-12-19 | Unificar el arranque local en Windows. | [Ayuda](../scripts/AYUDA.txt) | Implementado en version-1 | [Tarea #17](https://github.com/robertosl77/broker/issues/17) · Verificar doble clic en Windows 11. |
| I-055 · 2026-12-19 | Configurar acceso inicial con Google y registrar titular. | [Acceso](fichas/acceso.md) | Antecedente sustituido por I-056 | [Tarea #18](https://github.com/robertosl77/broker/issues/18). |
| I-056 · 2026-12-19 | Un cliente OAuth común configurado en el servidor; usuario accede con Google sin alta técnica. | [Acceso](fichas/acceso.md) | Antecedente sustituido por I-057 | Ver registro automático por cuenta. |
| I-057 · 2026-12-19 | Registro automático de cualquier usuario Google sin correo en entorno; aislamiento de cuenta. | [Acceso](fichas/acceso.md) | Aprobada · V1 | Verificar Google real y preservar aislamiento en futuras integraciones. |
| I-058 · 2026-12-19 | Reemplazar confirmaciones nativas por diálogos integrados. | [Maquetado](fichas/maquetado.md) | Aprobada · V1 | Aplicar confirmaciones accesibles a la pausa y futuros controles. |
| I-059 · 2026-12-19 | Selector Simulación/Real, reloj 1:1 y agenda horizontal. | [Simulación](manuales/simulacion.md) | Aprobada · V1 | Validar recorrido y futura integración de IOL y estrategias. |
| I-063 · 2026-12-20 | Tiempo de Ollama con más empresas en seguimiento: con 5 empresas el corte entra en 10 minutos, pero cada empresa hace dos consultas (nivel 2 y nivel 3); con 20 no entraría. Opciones a evaluar: una sola proyección del nivel 2 para ambas intenciones; no consultar al nivel 3 cuando Python ya sabe que corresponde esperar; reutilizar la proyección si el precio no se movió; consultas en paralelo en Ollama (`OLLAMA_NUM_PARALLEL`: con una sola placa se espera 1,5 a 2 veces más rápido, no lineal; con 8 GB y modelo 8b, unas 2 a la vez; medido el 20/12: unos 29 s por consulta del nivel 2); modelo más chico; equipo más potente (VM). | [Motor de decisiones](fichas/motor_decisiones.md) | Propuesta · V2 (titular) | Medir tiempos por consulta en la PC y elegir con el titular. |
| I-064 · 2026-12-20 | ¿Python debe vetar una COMPRA cuando su propia proyección da ganancia neta esperada negativa (la suba prevista no cubre los costos de compra y venta)? Caso de la simulación: entrada 1.222,21 esperando 1.225,20, con costos de unos 16 pesos. Con Murphy no hay delta (I-034), así que hoy no se veta. Es distinto de la venta en pérdida compensada con ganancias del día (I-025, V2), que trata la salida y no la entrada. | [Motor de decisiones](fichas/motor_decisiones.md) | Pregunta abierta · titular | Observar decisiones del nivel 3 con Ollama y resolver con el titular. |

Agregá las ideas nuevas acá aunque todavía no tengan bloque. Conservá su identificador al agruparlas. La prioridad de trabajo se acuerda por separado del horario de los controles.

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

## I-060 · Compactación de cabecera y grafo real

Solicitado por Roberto el 19/12/2026 y en implementación en version-1. Reloj ajustable mediante hora y deslizador, agenda y estado desplegables, acceso directo al grafo real. Noticias reales con Gemini, clave individual y fuentes visibles. No simular cumplimiento de procesos que pueden ejecutarse efectivamente. Ver [decisión I-060](decisiones.md) y [manual](manuales/noticias.md).

## I-061 · Conexiones de IA de plataforma

A pedido de Roberto, sustituir configuración por cuenta y exclusividad Gemini por selección administrativa central de proveedores, modelos y prioridades, con fallback, estados de cuota, grafo compartido y formularios ordenados. Referencia LibreriaIngles. [Manual](manuales/noticias.md), [tarea #21](https://github.com/robertosl77/broker/issues/21).
