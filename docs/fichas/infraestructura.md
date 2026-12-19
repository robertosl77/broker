# I-043 · Infraestructura de Broker V1

[Mapa de ideas](../ideas.md) · [Decisiones](../decisiones.md) · [Tarea #5](https://github.com/robertosl77/broker/issues/5)

## Propósito y alcance

Determinar dónde se ejecutará Broker, qué recursos necesita y cómo conservará su estado. La etapa comienza con la metodología funcional aprobada. Las preguntas de esta ficha guían el diseño. La secuencia de entornos está definida en I-044. Quedan abiertos el dimensionamiento, el sistema operativo del servidor futuro, el almacenamiento, el despliegue y el proveedor final.

## Responsabilidades y dependencias

| Fuente | Qué debe soportar la infraestructura | Cómo comprobarlo durante el desarrollo |
| --- | --- | --- |
| [Orquestador](orquestador.md) | Coordinar ventas y compras en cortes configurables, inicialmente cada 10 minutos, sin solapamientos. | Medir la duración del ciclo completo y provocar un retraso para verificar el tratamiento del corte siguiente. |
| [Estrategias](estrategias.md) y [nivel 2](contrato_nivel_2.md) | Ejecutar técnicas Python y análisis local con Ollama. | Comparar tiempos y memoria con una carga representativa. Registrar modelo, versión y equipo de cada ensayo. |
| [Noticias](noticias.md) | Persistir el grafo y la cola de actualizaciones de Gemini entre jornadas. | Interrumpir una actualización simulada y comprobar que al reiniciar se conserva la última cobertura válida. |
| [Motor de decisiones](motor_decisiones_detalle.md) y [fallas](informacion_incompleta.md) | Conservar decisiones, órdenes, lotes y reservas. Conciliar con IOL tras una interrupción. | Simular un reinicio después de un envío sin respuesta y verificar que no se duplique la orden. |
| [Log central](log_central.md) y [calibración](calibracion.md) | Consultar incidentes y reconstruir decisiones con la evidencia disponible en cada corte. | Restaurar datos ficticios y recorrer una decisión desde el corte hasta el resultado. |

## Definiciones vigentes

La rama de trabajo es `infraestructura`, creada desde `develop`. El alcance actual es documental. Mantener separados la simulación y los datos reales. Usar ejemplos ficticios y respetar las [reglas de privacidad](../../AGENTS.md). [I-050](orquestador.md) exige agenda autónoma y acceso histórico fuera de rueda. El objetivo de disponibilidad y los recursos deben validarse en cada entorno.

En Windows 11 prever un mecanismo autorizado de arranque con el sistema para el motor, la API y sus dependencias, independiente del inicio de sesión interactivo. Verificar la disponibilidad de Ollama y la base tras reiniciar sin abrir el escritorio, cerrar sesión y desconectar el acceso remoto. Comprobar que solo un proceso gobierne la agenda y que se conserve la pausa. Si el equipo está apagado o suspendido, la agenda local no puede ejecutarse. Medir esta limitación antes de aceptar el alojamiento.

## I-046 · Cierre tentativo del entorno inicial

El 19/12/2026 el titular confirmó que la VM de trabajo ejecuta **Windows 11**. Para esta etapa se adopta provisionalmente la instalación nativa de Python con entorno virtual, sin depender de Docker Desktop ni de un servidor Linux. Se conserva la secuencia de I-044. La infraestructura del eventual alojamiento en Internet se decidirá por separado.

La ampliación para trabajos multihilo se realizó en la VM. La referencia de unos 15 hilos corresponde a esa virtual, no a la notebook. La cantidad exacta está pendiente de comprobación. Queda por verificar cuántos procesadores lógicos ve Windows y qué capacidad efectiva tiene disponible. No usar esa cifra como cantidad de núcleos físicos ni como configuración de concurrencia de Broker.

El cierre cubre la modalidad de instalación. Para validar la capacidad, registrar el inventario de la VM y medir un barrido simulado con Ollama frente al intervalo de diez minutos. Mantener pendientes las pruebas de continuidad de I-045. Esta decisión no implica que la VM esté probada ni que se haya autorizado un despliegue.

## I-044 · Alojamiento por etapas

El 19/12/2026 Roberto fijó el orden previsto para evaluar y trasladar Broker. La secuencia queda definida. Los criterios de prueba siguientes son propuestas técnicas. El paso de un entorno a otro no habilita la operatoria real.

| Etapa | Entorno y propósito | Comprobación propuesta |
| --- | --- | --- |
| 1 · Inicial | PC personal. Desarrollar y medir el conjunto con Ollama local. | Usar datos ficticios y registrar modelo, contexto, memoria máxima, tiempos por nivel y duración del ciclo completo frente al intervalo de diez minutos. |
| 2 · Inmediata | Máquina virtual de trabajo, sujeta al uso permitido y a la capacidad disponible. | Repetir la misma carga, comprobar conectividad autorizada, persistencia y comportamiento al desconectar la sesión, cerrar sesión y reiniciar la VM. |
| 3 · Futura | Servidor alojado en Internet. Evaluar primero proveedores conocidos. | Comparar costo, continuidad, acceso HTTPS, ubicación del modelo y restauración desde copia. Verificar que el servicio pueda operar con la PC personal apagada. |

### Acceso en la virtual

Distinguir el acceso al escritorio de la publicación de la aplicación. Para una prueba autorizada con datos ficticios, abrir el navegador dentro de la propia VM y limitar el servicio a la interfaz de bucle local. Así se puede ensayar la web sin abrir puertos de entrada en la red. Si se necesita acceder desde otro dispositivo, evaluar con el administrador de la red la vía permitida, el certificado de confianza, HTTPS y la autenticación. No presuponer que se permiten túneles o redes privadas adicionales.

Los permisos de instalación no determinan qué usos, datos o conexiones están autorizados. Verificar el alcance antes de instalar servicios o descargar modelos. Mantener fuera de la VM las credenciales personales y los datos financieros reales durante estas pruebas. Distinguir conexiones salientes hacia proveedores de las entrantes hacia la interfaz web.

### Ubicación de Ollama y continuidad

Probar primero el modelo en el mismo equipo que el motor. Medir CPU, RAM y aceleración efectivamente disponible en cada entorno, sin presuponer GPU en la VM. Si el modelo no alcanza el tiempo requerido, mantener el motor en el entorno validado y evaluar otra capacidad. Una web remota con Ollama en casa seguiría dependiendo de la PC, de su conexión y de un enlace autorizado. Ante una caída de Ollama aplica [I-040](informacion_incompleta.md).

Mantener configurables por entorno las direcciones de servicios, rutas y conexiones. Al trasladar el motor, detener el programador anterior y verificar la recuperación del estado y la conciliación antes de habilitar el siguiente. Comprobar en simulación que dos entornos nunca procesen el mismo corte operativo de la misma cuenta.

## I-045 · Portabilidad sin depender de Docker Desktop

El 19/12/2026 el titular informó que Docker Desktop no está habilitado en la notebook ni en la VM de trabajo. Infraestructura administra Docker en servidores. La etapa 2 debe poder evaluarse sin Docker Desktop. La instalación nativa prevista en I-046 no requiere acceso a esos servidores.

### Alternativas propuestas

1. **Ejecución nativa como base común.** Usar un entorno virtual de Python por instalación y dependencias con versiones fijadas. Ejecutar la API y el motor como procesos independientes. Servir la compilación estática de React desde la API. Conectar PostgreSQL y Ollama mediante direcciones configurables, en instalaciones nativas compatibles o servicios autorizados. Verificar arranque, reinicio y continuidad al cerrar sesión con los mecanismos permitidos del sistema operativo.
2. **Alternativa futura.** Actualmente no se dispone de un servidor Linux para Broker. Evaluar contenedores solo si el alojamiento futuro lo permite.
3. **Servidor futuro.** Reutilizar las mismas versiones, migraciones y configuración externa al empaquetar los servicios. No incluir credenciales en imágenes ni en el repositorio. Mantener intercambiables las direcciones de PostgreSQL, Ollama y los directorios de datos.

### Validación sin datos reales

- Confirmar desde Windows 11 las CPU virtuales visibles, la memoria asignada, el espacio y la aceleración disponible. Los hilos usados en otro proceso y el procesador de la notebook no acreditan la capacidad de la VM.
- Ejecutar con el navegador cerrado un corte simulado y medir tiempos por nivel, memoria y duración total. Comparar con la referencia local usando el mismo modelo, contexto y entradas. Comprobar por separado qué ocurre al desconectar el escritorio y al cerrar sesión.
- Para comprobar la portabilidad, repetir con la misma revisión del código y datos ficticios en el segundo entorno. Verificar migraciones, acceso a la interfaz, log, recuperación y ausencia de órdenes duplicadas. Cambiar solo configuración y scripts de instalación específicos del entorno.

## Ideas, dudas y prioridades

Orden propuesto para tratar los temas de I-043. Cada respuesta condiciona las decisiones siguientes.

1. **Disponibilidad y acceso.** ¿Qué debe funcionar durante la rueda y qué debe seguir disponible fuera de ella? ¿Desde qué dispositivos se consultará? ¿Qué equipos pueden permanecer encendidos?
2. **Carga y capacidad.** ¿Cuántos instrumentos, técnicas y consultas a modelos debe procesar cada corte? ¿Qué recursos locales existen y qué margen queda para noticias y calibración?
3. **Distribución de componentes.** ¿Dónde residirán el orquestador, Python, Ollama, la interfaz y las integraciones externas? Comparar las alternativas por rendimiento, costo, mantenimiento y dependencia de la conectividad.
4. **Persistencia y recuperación.** ¿Qué volumen y retención requieren históricos, grafo, órdenes, evidencias y log? ¿Qué pérdida de datos y tiempo de recuperación son tolerables? Definir cómo probar la restauración.
5. **Acceso y operación.** ¿Cómo se administrarán permisos, credenciales, actualizaciones y alertas ante caídas? ¿Cómo se impedirá que una simulación llegue a la cuenta real?

## Propuesta inicial para evaluar · 19/12/2026

**En discusión.** El titular plantea Python, acceso web remoto y estructuras JSON extensibles para V2. Las opciones siguientes son recomendaciones para comparar en la [tarea #5](https://github.com/robertosl77/broker/issues/5). Ninguna tecnología nueva queda aprobada por esta ficha.

### Ejecución y acceso

- Aplicación web adaptable a celular y escritorio con React y TypeScript. Consultar el último corte guardado sin lanzar un barrido. Presentar por separado las acciones explícitas que generan trabajo.
- Un proyecto Python organizado por módulos. FastAPI atiende la interfaz y registra solicitudes. Un proceso independiente ejecuta el orquestador secuencial, incluso con el navegador cerrado. Usar tareas persistentes con identidad estable para evitar repetir una operación ante reinicios. La actualización de noticias lleva su propia cola recuperable.
- Empezar las pruebas en un equipo local con Ollama y ejecución nativa según I-045. Reservar Compose para servidores habilitados. Medir Ollama en el sistema anfitrión antes de elegir cómo desplegarlo. El navegador solo se comunica con la aplicación. Mantener credenciales de IOL y Gemini del lado servidor.
- Evaluar [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) para acceso HTTPS desde dispositivos autorizados, con autenticación en la aplicación y permisos restringidos. Confirmar si también se requiere entrar desde navegadores sin cliente instalado. Ese escenario exige evaluar otra forma de acceso.
- Si el equipo local se apaga, se pierde tanto la web local como el motor. Si se requiere continuidad, comparar un equipo dedicado con alojamiento remoto. Mover solo la web no resuelve la dependencia de Ollama.

### Persistencia y evolución

Probar primero PostgreSQL como único motor. Usar tablas relacionadas para instrumentos, lotes, objetivos, órdenes, ejecuciones, reservas, barras de precios y vínculos del grafo. Registrar en una transacción local cada ejecución conciliada con sus imputaciones y reservas. La llamada externa a IOL requiere conciliación separada.

Usar [JSONB](https://www.postgresql.org/docs/current/datatype-json.html) para documentos variables con versión de esquema y validación al ingresar. Ejemplos: estrategias, evidencias técnicas, escenarios, metadatos de noticias y descriptores de patrones. Guardar como columnas los datos de consulta frecuente. En el log común, filtrar por jornada, componente, estado y operación sin tener que interpretar cada documento.

Para I-023, conservar las barras ordenadas por instrumento y tiempo. Vincular cada patrón con el tramo de origen, la versión de la técnica y los rasgos calculados. Medir la búsqueda de similitudes con ejemplos representativos antes de agregar almacenamiento especializado. Para I-025 y la optimización de capital, preservar las relaciones de lotes y resultados. Consultar el [alcance V2](motor_decisiones_detalle.md).

### Comprobaciones antes de elegir

1. Medir un barrido representativo con Ollama y noticias activas. Registrar duración, memoria y demora observada en la interfaz frente al intervalo de diez minutos.
2. Probar acceso desde otra red, cierre del navegador y pérdida de conectividad. Distinguir caída de la interfaz, del equipo y de un proveedor crítico.
3. Ensayar con datos ficticios la restauración desde una copia separada del equipo, la conciliación de una ejecución parcial y la consulta de dos versiones de una estrategia.
4. Comparar el costo de mantener un equipo encendido con las alternativas de alojamiento según el horario requerido. No dimensionar hardware solo por el tamaño de la interfaz.

## Objetivos e issues

La [tarea #5](https://github.com/robertosl77/broker/issues/5) centraliza este trabajo. Para cada decisión registrar fecha, necesidad, alternativas consideradas, evidencia, elección aprobada, motivo y prueba pendiente. Enlazar el registro en [decisiones](../decisiones.md). Si falta evidencia, conservar la pregunta abierta.

## Historial

19/12/2026 · Inicio de la etapa documental tras el [cierre de la metodología inicial](https://github.com/robertosl77/broker/pull/4). Se toma como antecedente la [revisión del backend](revision_backend_v1.md), con las decisiones posteriores I-034 a I-042.

## I-051 · [Acceso privado con Google](acceso.md)

Proteger la interfaz, API y canales de actualización. Configurar por ambiente los orígenes de Google, la vinculación del titular y la sesión del servidor. Separar los secretos operativos de la sesión humana.
