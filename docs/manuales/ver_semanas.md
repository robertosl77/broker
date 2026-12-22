# Varias semanas seguidas

Decisión 130. Recorre de una vez hasta un año de días seguidos con la misma cartera y muestra cada compra y su venta en una tabla. Para verlo en vivo, la simulación de Broker también sigue día tras día (decisión 131); los precios no son los mismos.

## Cómo usarlo
1. Ejecutar `scripts\ver_semanas.bat` (52 semanas), o `scripts\ver_semanas.bat 26` para otra cantidad. Tarda uno o dos minutos y abre el reporte. No hace falta tener Broker abierto.
2. Cada fila es una compra: precio, venta, días de rueda que se conservó y resultado con comisiones. «Sin vender» se valúa al último precio.
3. Para repetir los mismos precios, agregar el número de curva que figura en el reporte: `scripts\ver_semanas.bat 52 4821`.

Usa la estrategia de Connors (borrador). Otra estrategia: `.venv\Scripts\python.exe -m scripts.ver_semanas --semanas 4 --estrategia murphy` (más lento). Otra caída: `--caida 3`.

## Qué no es
Los precios son inventados y al azar, sin tendencia: el resultado no dice si la estrategia gana plata. Usa los valores iniciales de los parámetros, no los que se hayan cambiado en Broker. Código: `scripts/ver_semanas.py`.
