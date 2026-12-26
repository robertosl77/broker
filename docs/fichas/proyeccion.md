# Proyección y elección de la operación

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

[Mapa](../ideas.md) · [ADI](ADI.md) · [Controles](controles.md) · [Calibración](calibracion.md)

## Propósito y alcance

La [estrategia de interpretación](estrategias.md) estima el próximo precio objetivo y su horizonte para una sola empresa.

Estimar el recorrido posible del precio antes de elegir una operación. Un mismo máximo puede alcanzarse después de una suba continua o de una caída y un rebote. La diferencia importa para elegir la entrada.

## Orden de análisis

1. Fijar la hora de corte, el precio observado y la hora efectiva del dato. Usar solo la información disponible entonces.
2. Con las evidencias del ADI, proyectar la dirección, los rangos de máximos y mínimos locales, su secuencia y el tiempo estimado hasta cada uno. Comparar los próximos minutos con el resto de la rueda. Indicar incertidumbre, escenario alternativo y qué invalidaría la hipótesis. No asignar probabilidades sin validación.
3. Comparar el recorrido proyectado con la cotización actual. Evaluar la entrada y una salida alcanzable, gastos de ambos lados, liquidez, riesgo y resultado neto esperado. Un pico posible por sí solo no determina la compra.
4. Aplicar las restricciones del control. Para Broker rige la agenda I-032: barrido de ventas y luego compras; los horarios fijos anteriores corresponden a la planilla. Considerar mantener o esperar. Registrar las alternativas descartadas y por qué.
5. Si aparecen varios ciclos de caída y rebote, analizar cada oportunidad por separado. Reevaluar con datos actualizados, lotes, saldo, órdenes pendientes y límites vigentes. Varias oportunidades no implican varias ejecuciones.

## Cuatro modalidades

| Modalidad | Qué se busca | Ejemplo ficticio |
| --- | --- | --- |
| Compra inmediata | Entrar al precio disponible si se prevé una suba sin retroceso relevante. | Cotiza a $1.000 y se proyecta una suba hacia $1.080. |
| Compra programada | Fijar un máximo de compra cerca de un valle previsto. | Desde $1.000 se estima una baja a $960 y un rebote hacia $1.080. Se evalúa un límite de $960. |
| Venta inmediata | Salir de una posición al precio disponible si esperar ya no se justifica. | Cotiza a $1.000 y se debilita la hipótesis de recuperación. |
| Venta programada | Fijar un mínimo de venta cerca de una cúspide prevista. | Con tenencia disponible y cotización de $1.000 se estudia vender a $1.080. |

Una inmediata busca ejecución pronta, sin asegurar el último precio observado. Una programada usa precio límite, cantidad y vigencia. La hora estimada del pico no fija la hora de ejecución. Verificar el estado en el intermediario, incluida la ejecución parcial. Al siguiente control, cancelar y confirmar el remanente antes de reemplazarlo. Al cierre, verificar la cancelación de pendientes.

## Ejemplos de horizonte

- Si se estima un valle entre $960 y $970 y un pico entre $1.040 y $1.055, importa cuál se espera primero. Si la entrada ocurre después del pico, esa salida ya no sirve para justificarla.
- Si se proyecta pasar de $1.000 a $1.500 en quince minutos, el pico ilustra una posible venta limitada para quien ya tiene el activo. Un límite de compra de $1.500 podría ejecutarse antes a un precio inferior.
- Si a partir de $9.000 se proyecta un pico de $10.000 al mediodía, evaluar los rebotes intermedios y el tiempo restante. Si se proyecta una caída sin recuperación sustentada, considerar esperar.

Los importes son didácticos. No expresan pronósticos validados.

## Pendientes e historial

2026-12-19 · Criterio acordado para el ADI. Foco inicial en minutos y horas dentro de la rueda. [I-003](../ideas.md#registro-de-ideas) deja abierta la extensión a otras ruedas. Falta validar los métodos de estimación.

## I-024 · 2026-12-19 · Diseño detallado de decisiones y lotes

Ver [especificación detallada](motor_decisiones_detalle.md). Acuerdos: lotes independientes sin fusión ni promedio entre compras, ventas parciales, cierre confirmado, historial sin borrado físico y conciliación IOL. Ollama decide; Python ajusta cantidades al límite configurable, revalida, veta incumplimientos y ejecuta; registrar todo. Delta neto obligatorio, valor pendiente de contraste con Sheets. Proyecciones simultáneas y motor único multihorizonte aprobados condicionalmente a demostrar viabilidad; inicialmente solo operación intradiaria habilitada, sin liquidación diaria obligatoria bajo diseño multihorizonte. Calibración por horizonte y decisión, patrones I-023 pendientes. Permanencia de lote aún abierta. Esta decisión actualiza propuestas anteriores incompatibles; I-018 mantiene operación real inicial sin simulación operativa. No se implementa ni se modifica la planilla.

## I-026 · 2026-12-19 · Prioridad V1 y alcance V2

Ver [detalle de acuerdos](motor_decisiones_detalle.md). V1 prioriza proyección intradiaria; nivel 2 separa proyección principal y atributo multihorizonte opcional, validado independientemente. Persistir estados consultables de calibración por proyección y decisión/operación, vencimientos y evidencia; no confundir ejecución con calibración. V2 aprobada para patrones de curvas I-023 (técnica nivel 1 consumida por nivel 2, extensibilidad y atribución propia explícita) y rentabilidad global I-025 (componente transversal, nivel 3 y segunda revisión nivel 4, antigüedad y tiempo en pérdida). No habilitar estas funciones V2 en V1. Permanencia y fallback aún pendientes; no se inicia implementación.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 4 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.

## Experimento Elder 1.3 — dirección en el alcance

[Base y calibración](../estrategias/elder_alcance_direccional.md), [#104](https://github.com/robertosl77/broker/issues/104). El ajuste experimental del rango mecánico se registra separado del canal y de la operación; conserva el comparador simétrico y las señales. Pendiente validación independiente de varias ruedas, en particular del mínimo. No supone una aprobación del pase ni modifica las pautas generales de los demás autores.
