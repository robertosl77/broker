# Simulador de operaciones (intermediario simulado)

Propósito: reemplazar al intermediario real (IOL) en la simulación para ver cómo evolucionan órdenes, lotes y saldo. Decisiones 68 a 71, issue #56.

## Requisitos
- Una corrida de simulación activa. Parámetros editables en «Parámetros»: cantidad máxima por compra (1), comisiones (0,6655 %, tarifa oficial de IOL con tramo Gold supuesto; venta en el día de lo comprado ese día 0,0605 % ESTIMADO, decisión 102), capital inicial (ESTIMADO) y participación del volumen (ESTIMADO).

## Cómo funciona (corte a corte)
1. Se ejecuta lo que el mercado permitió desde el corte anterior.
2. Ventas primero (si hay unidades libres), compras después, una por empresa y por corte.
3. Cada orden enviada queda PENDIENTE; se ejecuta desde la barra siguiente (inmediata al precio de esa barra; programada solo si el precio alcanza el límite, y siempre a su precio límite: decisión 105), por partes si el volumen no alcanza.
4. Al cierre lo pendiente vence y se libera lo reservado.

## Ver el resultado
En la consola del servidor aparecen líneas ORDEN y EJECUCION; en el log central, filtrando nivel «T» o tipo EJECUCION y `mode=simulacion`.

## Ejemplo ficticio
Compra programada de 10 a 990 con barras 1000, 1000, 990: queda pendiente hasta que una barra cierre en 990 o menos; ejecuta como máximo la parte del volumen permitida y origina un lote.

## Problemas habituales
- Una compra no se envía: puede haber una compra pendiente del mismo instrumento (ORDEN_PENDIENTE) o saldo insuficiente.
- No hay stop, reemplazo ni cancelación todavía (I-029).

Tests: `tests/test_intermediario.py`.
