# Broker | Reglas de trabajo

Leé este archivo al iniciar cada sesión y antes de modificar el proyecto. La estructura que sigue es obligatoria para todas las tareas, incluida la documentación.

## Cómo retomar el trabajo

1. Revisá las [decisiones](docs/decisiones.md), la [issue](https://github.com/robertosl77/broker/issues) correspondiente y su PR, si existe. Identificá qué se aprobó, qué se probó y qué falta.
2. Consultá los [procedimientos](docs/procedimientos/README.md) y [manuales](docs/manuales/README.md) relacionados. Si la tarea ya tiene rama, retomá esa rama salvo durante la etapa activa de trabajo directo en `version-1`.
3. Registrá por escrito cada instrucción, idea o cambio de método. Si hay dudas, dejalas pendientes de resolución. Una propuesta solo pasa a ser regla cuando se aprueba.
4. En auditorías de estrategias y simulaciones, actualizá en paralelo la [bitácora de Roberto IA](docs/estrategias/roberto_ia.md) con las preferencias y observaciones del titular (decisión 221), sin alterar reglas de autores ni activar nuevas reglas personales sin aprobación.

## Dónde registrar cada cosa

| Contenido | Destino |
| --- | --- |
| Reglas vigentes e índice del proyecto | AGENTS.md |
| Decisión, fecha, motivo y regla que reemplaza | [Decisiones](docs/decisiones.md) |
| Ideas, dudas, dependencias y prioridades | [Mapa y fichas temáticas](docs/ideas.md) |
| Tarea, error o mejora, incluso si surge de una planilla | [GitHub Issues](https://github.com/robertosl77/broker/issues) |
| Método de trabajo repetible | [Procedimientos](docs/procedimientos/README.md) |
| Uso y verificación de una función implementada | [Manuales](docs/manuales/README.md) |

Aplicá el [procedimiento de ideas](docs/procedimientos/ideas.md) antes de crear tareas. Registrá y agrupá primero, acordá prioridades y derivá objetivos verificables. Solo las tareas concretas aprobadas y priorizadas pasan a issues. El inicio del desarrollo de la aplicación requiere confirmación expresa del titular.

Si cambia la metodología, actualizá este archivo, la decisión y el procedimiento afectado en la misma entrega. Conservá el historial y enlazá los registros relacionados.

## Ramas y entregas

**Etapa activa (decisión 220, 27/12/2026):** mientras el titular esté desarrollando y probando `version-1`, implementá y documentá las tareas aprobadas directamente en esa rama. No crees ramas de tarea ni PR para pasar cambios a `version-1`, salvo pedido expreso. Leé la punta vigente antes de modificar, conservá todos los cambios ajenos, probá y actualizá por avance rápido sin forzar; si la punta cambia, revisá e integrá sin pisar trabajo. Las ramas `main`, `develop`, `version-1` y las que comiencen con `laboratorio` se preservan. Las reglas siguientes para `develop` y `main` siguen vigentes fuera de esta excepción.

- El titular del repositorio administra exclusivamente `main`. El asistente no debe escribir en ella, fusionar cambios hacia ella ni alterar su protección.
- Compará `develop` con `main` antes de iniciar cada tarea. Si faltan cambios de producción, coordiná su incorporación mediante PR antes de crear la rama. Conservá el trabajo ya integrado en `develop`.
- Creá una rama propia desde `develop` con un nombre breve y descriptivo. No hagas commits directos en `develop`. La carpeta `docs/` forma parte del proyecto y sigue el mismo flujo.
- Desarrollá, documentá y probá en la rama de la tarea. Seguí el [procedimiento de entrega](docs/procedimientos/entrega.md). Presentá la rama, los cambios, las pruebas y los pendientes. Esperá la aprobación explícita del titular para esa rama antes de abrir, reabrir o fusionar un PR hacia `develop`. La autorización para programar o probar no habilita el pase. No habilites la fusión automática.
- Solo ante pedido expreso del titular, prepará un PR de `develop` a `main`. El titular decide y ejecuta la fusión a producción.

## Privacidad

Guardá la información financiera privada en la carpeta INVERSIONES de Drive con acceso restringido. Usá ejemplos ficticios en GitHub. Excluí datos personales, saldos, tenencias, órdenes reales, credenciales y enlaces privados de archivos, historial, capturas, issues y PR.
