# Preparar, probar y entregar una tarea

Aplicá las [reglas de ramas y privacidad](../../AGENTS.md) también cuando solo cambie la documentación.

## Etapa de desarrollo activo en `version-1` (decisión 220)

Para tareas aprobadas: consultá el estado actual y las bases, trabajá directamente sobre `version-1`, registrá la issue y documentá y probá los cambios. Antes de publicar, verificá la punta vigente y las diferencias; actualizá por avance rápido, sin force-push ni sobrescribir cambios concurrentes. Confirmá la integración y reportá los resultados y pendientes. No crees rama ni PR intermedio sin instrucción expresa del titular. Conservá `main`, `develop` y las ramas de laboratorio. Este procedimiento prevalece durante la etapa activa sobre el flujo ordinario siguiente.

## Flujo ordinario hacia `develop`

1. Verificá los [criterios para crear una issue](ideas.md). Buscá la tarea y creala solo si corresponde. Registrá objetivo, alcance y cómo comprobar el resultado.
2. Verificá la base y creá la rama desde develop. Registrá el nombre en la issue.
3. Implementá y actualizá la documentación en esa rama. Para una función nueva, agregá el manual y enlazalo en el [índice](../manuales/README.md).
4. Probá los criterios de la issue. En documentación, comprobá enlaces, rutas, coherencia y ausencia de datos privados. Si falla una prueba, corregí y repetí. Dejá explícito lo que no se pudo verificar.
5. Revisá las diferencias con `develop`. Presentá la rama, los cambios, las pruebas y los pendientes al titular. Detenete hasta que apruebe explícitamente la rama. Mientras tanto, mantené el trabajo en esa rama sin abrir ni reabrir PR hacia `develop`, tampoco en borrador.
6. Una vez aprobada la rama, gestioná el PR hacia `develop`, vinculá la issue y verificá origen, destino, cambios y controles requeridos. Fusioná solo el trabajo aprobado. Verificá la integración e informá el resultado. No habilites la fusión automática.

Solo a pedido expreso del titular, abrí el PR de `develop` hacia `main` y dejalo abierto para él. La fusión a `main` y la administración de esa rama son exclusivas del titular.
