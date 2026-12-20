# Nivel 2 · Proyector de precios

Estado: primera versión con intérprete de prueba (decisiones 63 y 64, issue #52). Todavía no usa Ollama.

## Qué hace
Para un instrumento, una intención (COMPRA o VENTA) y un corte: pide las técnicas de la estrategia vigente al nivel 1, interpreta los resultados válidos y devuelve un JSON con el escenario principal y, si hubiera, alternativas sustentadas. Es una caja negra: lo que entra y lo que sale queda en el log central (nivel «2»).

## Salida
```
{estado: COMPLETO | PARCIAL | INDETERMINADO | ERROR, motivo, intencion, horizonte, corte, instrumento,
 estrategia{id,version}, interprete{nombre,version},
 insumos{usados[], ausentes[{tecnica,marco,codigo,motivo}]},
 escenarios[{id, principal, direccion, recorrido_temporal[{hora,precio,tipo}], objetivo_precio,
             momento_objetivo, incertidumbre, fundamentos[], invalidacion[], referencias_evidencia[]}]}
```

## Reglas
1. No se inventan alternativas, horarios, probabilidades ni extremos; lo no sustentado va nulo.
2. Evidencia insuficiente: INDETERMINADO. No es una incidencia del nivel 2; la causa queda como incidencia del nivel 1.
3. Intérprete caído o salida inválida: ERROR + incidencia CRITICA. Se interrumpe el corte (nivel 4, I-040).
4. El intérprete de prueba solo traduce la posición respecto de las medias móviles; no estima objetivos.

## Cómo probar
1. Ejecutar `python3 -m pytest -q tests/test_nivel2.py tests/test_cycle.py`.
2. Verificar que pasan los casos de proyección parcial, dirección alcista, bajista y neutra, indeterminado, salida inválida, fallo del intérprete y ciclo con ventas antes que compras.
3. Para ver el registro de un corte real de la simulación: iniciar la simulación y consultar `broker_central_log` filtrando `level = '2'`.
