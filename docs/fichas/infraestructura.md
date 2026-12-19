# I-043 · Infraestructura de Broker V1

[Mapa de ideas](../ideas.md) · [Decisiones](../decisiones.md) · [Tarea #5](https://github.com/robertosl77/broker/issues/5)

## Propósito y alcance

Determinar dónde se ejecutará Broker, qué recursos necesita y cómo conservará su estado. La etapa comienza con la metodología funcional aprobada. Las preguntas de esta ficha guían el diseño. La elección de equipos, alojamiento, sistema operativo, almacenamiento y despliegue sigue abierta.

## Responsabilidades y dependencias

| Fuente | Qué debe soportar la infraestructura | Cómo comprobarlo durante el desarrollo |
| --- | --- | --- |
| [Orquestador](orquestador.md) | Coordinar ventas y compras en cortes configurables, inicialmente cada 10 minutos, sin solapamientos. | Medir la duración del ciclo completo y provocar un retraso para verificar el tratamiento del corte siguiente. |
| [Estrategias](estrategias.md) y [nivel 2](contrato_nivel_2.md) | Ejecutar técnicas Python y análisis local con Ollama. | Comparar tiempos y memoria con una carga representativa. Registrar modelo, versión y equipo de cada ensayo. |
| [Noticias](noticias.md) | Persistir el grafo y la cola de actualizaciones de Gemini entre jornadas. | Interrumpir una actualización simulada y comprobar que al reiniciar se conserva la última cobertura válida. |
| [Motor de decisiones](motor_decisiones_detalle.md) y [fallas](informacion_incompleta.md) | Conservar decisiones, órdenes, lotes y reservas. Conciliar con IOL tras una interrupción. | Simular un reinicio después de un envío sin respuesta y verificar que no se duplique la orden. |
| [Log central](log_central.md) y [calibración](calibracion.md) | Consultar incidentes y reconstruir decisiones con la evidencia disponible en cada corte. | Restaurar datos ficticios y recorrer una decisión desde el corte hasta el resultado. |

## Definiciones vigentes

La rama de trabajo es `infraestructura`, creada desde `develop`. El alcance actual es documental. Mantener separados la simulación y los datos reales. Usar ejemplos ficticios y respetar las [reglas de privacidad](../../AGENTS.md). La disponibilidad de 24 horas figura en [controles](controles.md) como pauta pendiente de confirmación.

## Ideas, dudas y prioridades

Orden propuesto para tratar los temas de I-043. Cada respuesta condiciona las decisiones siguientes.

1. **Disponibilidad y acceso.** ¿Qué debe funcionar durante la rueda y qué debe seguir disponible fuera de ella? ¿Desde qué dispositivos se consultará? ¿Qué equipos pueden permanecer encendidos?
2. **Carga y capacidad.** ¿Cuántos instrumentos, técnicas y consultas a modelos debe procesar cada corte? ¿Qué recursos locales existen y qué margen queda para noticias y calibración?
3. **Distribución de componentes.** ¿Dónde residirán el orquestador, Python, Ollama, la interfaz y las integraciones externas? Comparar las alternativas por rendimiento, costo, mantenimiento y dependencia de la conectividad.
4. **Persistencia y recuperación.** ¿Qué volumen y retención requieren históricos, grafo, órdenes, evidencias y log? ¿Qué pérdida de datos y tiempo de recuperación son tolerables? Definir cómo probar la restauración.
5. **Acceso y operación.** ¿Cómo se administrarán permisos, credenciales, actualizaciones y alertas ante caídas? ¿Cómo se impedirá que una simulación llegue a la cuenta real?

## Objetivos e issues

La [tarea #5](https://github.com/robertosl77/broker/issues/5) centraliza este trabajo. Para cada decisión registrar fecha, necesidad, alternativas consideradas, evidencia, elección aprobada, motivo y prueba pendiente. Enlazar el registro en [decisiones](../decisiones.md). Si falta evidencia, conservar la pregunta abierta.

## Historial

19/12/2026 · Inicio de la etapa documental tras el [cierre de la metodología inicial](https://github.com/robertosl77/broker/pull/4). Se toma como antecedente la [revisión del backend](revision_backend_v1.md), con las decisiones posteriores I-034 a I-042.
