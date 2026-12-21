# Estrategias y vigencias

Estado: primera entrega (decisiones 59 y 62, issue #51).

## Qué hace
Hay una sola estrategia vigente para toda la aplicación. Cada autor tiene su template en `docs/estrategias` (hoy, Murphy). Cambiar de estrategia cierra la anterior y abre la nueva con su fecha de inicio; el historial se conserva. Cada corte de la simulación usa la estrategia vigente y la deja anotada en el log central, con su versión.

## Cómo probar
1. Iniciar sesión en Broker con una cuenta administradora.
2. Tocar «Estrategia» en la barra superior.
3. Verificar que figura Murphy como vigente «por defecto» y que el historial está vacío.
4. Tocar «Usar esta estrategia» con Murphy seleccionado.
5. Verificar que aparece «desde» con fecha y hora y una fila vigente en el historial.
6. Con otro usuario que no sea administrador, abrir el mismo bloque y comprobar que no puede cambiarla.
7. Para probar un cambio entre dos estrategias, copiar `murphy.json` a otro nombre dentro de `docs/estrategias`, cambiar su `identificacion.nombre` y reiniciar Broker. Verificar que el cambio cierra la fila anterior y abre la nueva.
8. Prueba automática: `python3 -m pytest -q tests/test_strategies.py`.
