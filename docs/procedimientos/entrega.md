# Preparar, probar y entregar una tarea

Aplicá las [reglas de ramas y privacidad](../../AGENTS.md) también cuando solo cambie la documentación.

1. Verificá los [criterios para crear una issue](ideas.md). Buscá la tarea y creala solo si corresponde. Registrá objetivo, alcance y cómo comprobar el resultado.
2. Verificá la base y creá la rama desde develop. Registrá el nombre en la issue.
3. Implementá y actualizá la documentación en esa rama. Para una función nueva, agregá el manual y enlazalo en el [índice](../manuales/README.md).
4. Probá los criterios de la issue. En documentación, comprobá enlaces, rutas, coherencia y ausencia de datos privados. Si falla una prueba, corregí y repetí. Dejá explícito lo que no se pudo verificar.
5. Revisá las diferencias con develop. Presentá al titular la rama, los cambios, las pruebas y los pendientes. Detenete sin abrir ni reabrir un PR, tampoco en borrador.
6. Si el titular pide ajustes, aplicalos en la misma rama, repetí las pruebas y volvé a presentar la rama. Solo después de que el titular apruebe expresamente la rama, abrí o reabrí el PR hacia develop y vinculá la issue. La aprobación de la rama no autoriza el merge.

La entrega a producción requiere una decisión independiente del titular.
