# I-048 · Maquetado del panel de Broker

[Mapa](../ideas.md) · [Tarea #8](https://github.com/robertosl77/broker/issues/8) · [Bosquejo navegable](../maquetado/broker.html)

## Propósito y alcance

El 19/12/2026 el titular solicitó una interfaz orientada a observar qué evaluó el motor y qué ocurrió con cada operación. El titular aprobó el bosquejo inicial el 19/12/2026 en la rama maquetado. Para probarlo, descargar el HTML y abrirlo en el navegador. Todos los importes, horarios, estados y curvas son ficticios. Funciona sin servicios, credenciales ni órdenes reales.

## Navegación aprobada

1. **Jornada.** El [REA](REA.md) abre con fecha, corte y modo. Distinguir efectivo de inicio, saldo en cuenta, reservas, disponible, resultado realizado y resultado de posiciones abiertas. Contar órdenes ejecutadas por lado sin sumar las pendientes. Las fórmulas finales siguen en I-042.
2. **Empresas.** Buscar por nombre o símbolo en el universo configurado. Alternar cartera y empresas sin posición. Una tenencia admite simultáneamente análisis de venta y nueva compra. La búsqueda no habilita instrumentos ni dispara descubrimiento automático. Un renglón por empresa, con scroll propio; la elegida se despliega (decisión 163).
3. **Detalle integrado.** El [ADI](ADI.md) de la empresa seleccionada ocupa el área central. Alternar entre intradiaria, semanal, mensual (decisiones 180 y 181) y anual. La vista intradiaria muestra volumen relativo visual, tendencia, variaciones de 15, 30 y 60 minutos y objetivo pendiente desde el instante de decisión. La anual permite contextualizar el precio. La tendencia ilustrativa resume la serie visible y no justifica por sí misma decisiones anteriores.
4. **Órdenes.** Consultar por estado o sentido y volver al gráfico pulsando una fila. Conservar por separado hora de decisión, modalidad inmediata o programada, aceptación externa, ejecución y lote. La confirmación de recepción no acredita ejecución. En producción incluir cantidades parciales, precio efectivo, cancelaciones, rechazos y vencimientos. Un mismo identificador de orden con dos ejecuciones parciales sigue representando una orden.
5. **Alertas.** Acceder desde cualquier sección al motivo, alcance y efecto sobre el último corte. El ejemplo muestra una advertencia de Gemini. En el diseño final, enlazar al [log](log_central.md) con filtros y distinguir la interrupción crítica de la advertencia y la confirmación requerida según [I-040](informacion_incompleta.md).

## Cómo leer el ejemplo

Seleccionar EDN. La C de las 11:20 identifica la compra inmediata del lote B. La V de las 13:00 identifica la venta del lote A. La V de contorno discontinuo de las 14:30 indica la decisión de venta programada para el lote B. La marca está sobre el precio observado de 1.250 y el objetivo en 1.290. No hay venta ejecutada del lote B. Seleccionar una marca o su fila para ver el motivo. GGAL ilustra una compra programada posteriormente ejecutada.

El saldo simulado parte de 100.000. Ventas de 37.240 menos compras de 6.290 y gastos de 30 dejan 130.920 en cuenta. La reserva de 3.430 deja 127.490 disponibles. El resultado realizado de 900 suma los dos resultados netos de venta. Los 130 abiertos corresponden a variaciones de precio de EDN y GGAL antes de gastos de salida.

## Aclaraciones de la revisión · 19/12/2026

- **Cartera** reúne instrumentos con unidades efectivamente en tenencia, incluso si hay una venta pendiente. **Sin posición** incluye los que aún no tienen unidades, aunque exista una orden de compra aceptada. Cuando la primera compra se ejecuta parcialmente, las unidades confirmadas ya cuentan como tenencia.
- **Compras pendientes** cruza ambas categorías. Incluye órdenes activas con cantidad pendiente, incluso para ampliar una posición existente. Una señal de compra en estudio sin orden activa queda en seguimiento. Estas vistas son filtros independientes sobre una sola lista.
- **Acción o CEDEAR** identifica el instrumento negociado. Mostrar el tipo junto al símbolo en la lista, en el ADI y en las órdenes. En la aplicación se tomará del catálogo de instrumentos. El ejemplo usa EDN como acción y AAPL como CEDEAR en pesos. La búsqueda admite nombre, símbolo y tipo.
- Se conserva el gráfico de línea y el tratamiento visual aprobado para órdenes programadas. Los filtros de órdenes indican estado y sentido independientemente de la tenencia.

## I-049 · Tipos de gráfico en V2

Propuesta para evaluar, sin implementación en V1. Ofrecer un selector de línea o velas y evaluar otras representaciones después. Cambiar el tipo de gráfico debe conservar instrumento, período, corte, marcas de decisión, objetivos y lote seleccionado. La vista es de consulta y no genera otro análisis.

Las velas requieren apertura, máximo, mínimo y cierre por intervalo (OHLC), con hora, zona y criterio de ajuste consistentes. Si solo hay cierres, mantener la línea y explicar que faltan datos para las velas. No inventar extremos. Probar que un máximo que toca un objetivo no aparezca como ejecución sin confirmación de IOL.

## Próxima revisión

En una etapa posterior, diseñar el selector de cortes históricos, comparaciones de estrategia, calibración y configuración. Para un corte histórico se abrirá la evidencia guardada entonces, con técnicas, escenarios, noticias y vigencia de estrategia de ese instante. No recalcular al navegar. Prever estados sin datos, demoras, cortes incompletos y trazabilidad de alertas. No se proponen botones de compra o venta en el panel.

## Criterios de revisión

- Probar cartera, búsqueda, cambio de empresa, período y selección de decisiones.
- Abrir una orden pendiente y verificar que no cuente como ejecución. Abrir una programada ejecutada y comparar ambas horas.
- Revisar en escritorio y celular que los controles sean legibles y que toda marca tenga una fila equivalente.
- Comprobar que consultar la vista deje intacto el estado operativo del motor.

## I-050 · Ampliación funcional pendiente de maquetar

En la cabecera general mostrar si el motor está activo o pausado, la fase de mercado, los bloqueos, la hora del último contacto y el próximo ciclo previsto. Si falta comunicación, indicar estado desconocido. [Pausar Broker y Reanudar Broker](orquestador.md) afectan a toda la aplicación y nunca aparecen como controles de una empresa. Advertir antes de pausar que las órdenes ya enviadas a IOL pueden seguir ejecutándose. Indicar las órdenes activas y distinguir una solicitud en curso de una pausa confirmada.

Permitir seleccionar jornada y corte históricos incluso en días sin rueda. Separar la fecha consultada del estado actual del motor. Al consultar un viernes desde el sábado, mostrar el viernes como fecha de los datos, no presentar precios históricos como actuales ni disparar un nuevo análisis. La consulta y la configuración siguen disponibles en pausa. El prototipo anterior I-048 continúa siendo de solo lectura.

## I-051 · [Acceso privado con Google](acceso.md)

Incorporar una pantalla previa con «Continuar con Google» y un menú de cuenta con cierre de sesión. Ocultar todos los datos hasta verificar el permiso. El bosquejo público de I-048 contiene únicamente datos ficticios.

## I-058 · Diálogos integrados

Usar diálogos visuales de Broker para confirmaciones de cambios relevantes, con acciones explícitas, navegación por teclado, Escape para cancelar y foco restaurado. No usar `window.alert`, `window.confirm` ni `window.prompt`. Los avisos de estado y errores no bloqueantes permanecen integrados en el panel. La pausa requiere confirmación y conserva su advertencia sobre órdenes externas; cancelar no cambia el estado. Ver [manual V1](../manuales/version-1.md#confirmación-de-pausa).

## I-059 · Selector y agenda compacta

El titular aprobó una sola página con selector Simulación/Real en la barra superior. La franja de agenda transversal es horizontal, compacta y desplazable en pantallas pequeñas; muestra círculos de estado, nombre y horas de los eventos; el detalle se abre al seleccionar. El reloj virtual 1:1 y la hora inicial se muestran en el modo de simulación. El modo real sin conexión se identifica y no muestra datos ficticios. Ver [manual](../manuales/simulacion.md).

## Código de colores de estado (transversal, decisión 95)

Aprobado por el titular el 20/12/2026: «que sea transversal a todas las herramientas… así todos entendemos lo mismo cuando vemos un color». Todo indicador de estado de Broker (puntos, círculos, avisos, textos de estado) usa estos colores y nada más:

| Color | Significa | Ejemplos |
| --- | --- | --- |
| Verde | Funcionando, todo en orden. | Broker habilitado; noticias al día; paso de la agenda cumplido. |
| Azul titilante | Trabajando en este momento. | Preparando un corte; carga de noticias en curso; paso en ejecución. |
| Ámbar | Aviso: necesita atención, pero no frenó nada o se reintenta solo. | Falta responder el aviso de noticias; Gemini sin cuota; tareas que se reintentan. |
| Rojo | Problema: algo falló o se interrumpió. | Corte interrumpido; clave rechazada; sin señal del motor. |
| Gris | Inactivo: en pausa, sin configurar o sin datos todavía. | Broker en pausa; IA de noticias sin configurar; sin eventos. |

Una herramienta nueva no inventa colores de estado: usa esta tabla. Si un caso no encaja, se consulta al titular y se agrega acá.

**Grafo de noticias (decisión 97):** utilizar el mismo estado del backend para el encabezado, el punto de la barra y la agenda. El azul requiere una consulta real activa, con texto del flujo correcto; el pendiente no debe titilar. Si el histórico finalizó, nunca anunciar su carga por pendientes incrementales. Mostrar una sola próxima actualización dentro del horario diario.

**Reloj del grafo (decisión 98):** junto a la frecuencia y próxima actualización, indicar si se usa hora simulada o real ART. Conservar la fecha de adquisición del grafo en hora real, aunque se esté simulando.
