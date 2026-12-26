# Elder 1.3 — alcance direccional mecánico al cierre (prueba)

26/12/2026 · [Issue #104](https://github.com/robertosl77/broker/issues/104) · rama `elder-alcance-direccional` desde `version-1` (42e94e3).

Alcance aprobado por el titular: punto 1 del análisis del rango; **no** cambiar la fuerza de las señales, las tres pantallas, las paredes del canal, el N3 ni las proyecciones IA. Es una adaptación informativa de Broker, no una regla del libro de Elder. No se autoriza integración ni operación real.

## Método

1. Se conserva la base de la decisión 198: mediana histórica simétrica de la excursión desde la misma hora (hasta diez ruedas anteriores, al menos cinco válidas), multiplicada por raíz del tiempo restante. Si no hay historia suficiente se usa el cálculo anterior por volatilidad.
2. La marea de 60 min aporta únicamente el signo. Para no extrapolar una marea que aún no recoge un cambio reciente, se exige que los últimos 30 minutos de cierres de 5 min consecutivos y vigentes tengan el mismo signo. No se pondera la magnitud. Si hay desacuerdo, lateralidad, huecos o falta de marea, no se sesga.
3. Con acuerdo se prueba un sesgo fijo de ±20% del alcance logarítmico base A: baja = A(1-s), suba = A(1+s). La amplitud logarítmica total del alcance sin recortar sigue siendo 2A. Ventana y coeficiente son parámetros experimentales, no calibrados.
4. Los extremos siguen recortándose a las paredes del canal según 197/198: el mínimo es el mayor entre canal inferior y límite de baja (incluyendo el precio actual); el máximo, el menor entre canal superior y límite de suba (incluyendo el precio actual). No se infiere orden ni horario de los extremos. El canal puede impedir que el mínimo baje incluso con marea bajista: es una limitación deliberadamente conservada para la siguiente fase.

## Implementación y trazabilidad

- `elder.json` 1.3.0: bandera `alcance_direccional: true` habilitada en la rama de prueba.
- `backend/nivel2/elder.py`: campo adicional `rango_proyectado` en el escenario mecánico válido. Contiene extremos, límites de alcance, comparador simétrico, sesgo, motivo, fuente y referencias. No sustituye `canal_referencia`, `objetivo_precio`, el recorrido legado ni los campos operativos de fase 1. Sin canal/volatilidad válidos sigue sin inventar pronóstico.
- El alcance histórico viaja con los datos al N2; la presentación en Simulación/Real utiliza el rango calculado en N2 para el mecánico y para su referencia cuando la IA no proyectó. Los pronósticos propios de IA permanecen intactos. Se mantiene el rango sin orden temporal y la comparación original contra el canal precedente.
- El exportador incluye **Con el alcance simétrico**, sesgo y errores emparejados. El repaso agrega métricas simétricas y direccionales sobre los mismos cortes. No cambia el precio operativo, stop, comisiones ni política de pérdidas.
- B07 avanza en trazabilidad del alcance en N2, pero B05/B06/B07 no se cierran: el recorrido legado y la semántica de su objetivo todavía requieren la fase relativa al canal; B10 sigue pendiente.

## Calibración

`PYTHONPATH=. python tests/test_elder_alcance_direccional.py`: diez pruebas aisladas. Regresiones fase 1 y N1/N2: 25 pruebas. Barrido sintético previo: 2.112 interpretaciones, 19/23 criterios conformes, cero rechazos de contrato. Las brechas pendientes siguen identificadas; no se han ejecutado pruebas API/BD integrales.

Para comparar exportaciones de ruedas terminadas sin BD, IA ni IOL:

```sh
python -m scripts.calibrar_alcance_elder informe.txt otro_informe.txt
```

El script usa los pares registrados en 1.3; en 1.2 solo permite reconstruir el alcance simétrico si al menos un extremo fue limitado (el redondeo a centavos introduce una aproximación). Excluye otros autores y cortes sin cierre. No utiliza los precios futuros para ajustar pronósticos; solo para medirlos.

Verificación exploratoria local de una rueda real suministrada por el titular: 34 de 36 cortes reconstruibles. Error medio porcentual del mínimo 0,8957% → 0,9001%; máximo 0,7658% → 0,7142%; promedio de ambos 0,8307% → 0,8071%. En el intervalo auditado de seis cortes reconstruibles el mínimo no cambió. No se incluyen los datos de la rueda en GitHub. **No se considera resuelto el problema del mínimo ni certificada una mejora general**. Requiere validación multirrueda independiente, fijando el coeficiente antes de medir, y comparar MAE de ambos lados contra el alcance simétrico. No se recomienda integrar esta variante por una sola rueda.
