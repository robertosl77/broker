# Reporte de la jornada corte por corte

Estado: en `version-1` desde el 21/12/2026 (decisiones 123 y 125).

## Para qué sirve
Ver una jornada simulada completa y entender por qué Broker compró o esperó en cada corte, sobre todo cuando la proyección acertó.

## Cómo se usa
1. Actualizar: `git checkout version-1` y `git pull`.
2. Ejecutar `scripts\ver_jornada.bat`, o `scripts\ver_jornada.bat 2026-12-21` para otra fecha. Usa la estrategia Murphy; para ver otra: `scripts\ver_jornada.bat 2026-12-21 aziz` (o `connors`, `roberto_ia`). Para ver una simulación de Broker, agregar su número de curva: `scripts\ver_jornada.bat 2026-12-21 murphy 4821`. Tarda unos segundos y abre el reporte en el navegador. No hace falta tener Broker abierto.
3. Elegir la empresa arriba y moverse con las flechas, la barra, «Reproducir» o tocando una fila de la tabla.
4. Para decidir sin saber el final, destildar «Mostrar lo que pasó después».
5. Ante una duda, «Copiar este corte» y pegarlo en el chat.

Para probar otro ritmo de cortes: `.venv\Scripts\python.exe -m scripts.ver_jornada --fecha 2026-12-21 --cada 2` (1, 2, 5 o 10 minutos; sin `--cada`, 10, aunque en Parámetros haya otra frecuencia). La curva es la misma y tiene un precio cada 5 minutos: los cortes que caen entre dos precios ven el último.

## Qué muestra
| Parte | Contenido |
|---|---|
| Gráfico | Precio hasta el corte (verde), lo que pasó después (verde claro), proyección del corte (fucsia) y los precios de compra, venta y stop. |
| Marcas C1, V1… | Dónde se puso cada orden: C compra (verde), V venta (azul); redonda, inmediata; cuadrada, programada. El número une cada compra con su venta. La línea de raya y punto va al precio pedido y llega hasta donde terminó: ●, se ejecutó; ✕, se canceló, cambió de precio o venció. Rellena: se ejecutó. |
| Lista de órdenes | Debajo del gráfico: hora, precio y cómo terminó cada orden. Al tocar una, o su marca, el reporte va a ese corte. |
| Puntos de arriba | Un punto por corte: verde, la proyección se cumplió; ámbar, bajó a la compra y no llegó a la venta; vacío, nunca bajó a la compra. |
| Qué decidió Broker | Decisión, motivo textual del nivel 3 y fundamentos del nivel 2. |
| Las cuentas | Ganancia y riesgo como los mide la estrategia (Murphy, sin comisiones, que se muestran aparte), relación entre ambos y a qué precio habría que vender para cumplir la regla de la estrategia. |
| Todos los cortes | La jornada entera en una tabla. «Decisión» dice qué orden se puso en ese corte, también las ventas. |
| Análisis anual | Cierres del año e indicadores diarios. |

## A tener en cuenta
- La curva es inventada y depende de la fecha y del número de curva (decisión 126): con los mismos dos da la misma jornada. Broker muestra el número en «Hora simulada». Sin número, el reporte usa la curva propia de la fecha. No prueba qué pasaría en el mercado real.
- Usa el motor mecánico y los valores iniciales de los parámetros, no los que se hayan cambiado en «Parámetros».
- «Se cumplió» no significa que se ganaba plata: hay que mirar «Ganaría».
- No toca la base de Broker ni envía órdenes. El archivo queda en `reportes/`, que no se sube al repositorio.

## Pruebas
`python -m pytest -q tests/test_ver_jornada.py`: misma fecha, misma jornada; las cuentas coinciden con las que usó el nivel 3 para decidir.
