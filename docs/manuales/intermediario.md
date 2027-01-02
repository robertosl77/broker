# Simulador de operaciones (intermediario simulado)

Propósito: reemplazar al intermediario real (IOL) en la simulación para ver cómo evolucionan órdenes, lotes y saldo. Decisiones 68 a 71, issue #56.

## Requisitos
- Una corrida de simulación activa. Parámetros editables en «Parámetros»: cantidad máxima por compra (1), comisiones (0,6655 %, tarifa oficial de IOL con tramo Gold supuesto; venta en el día de lo comprado ese día 0,0605 % ESTIMADO, decisión 102), capital inicial (ESTIMADO) y participación del volumen (ESTIMADO).

## Cómo funciona (corte a corte)
1. Se ejecuta lo que el mercado permitió desde el corte anterior.
2. Ventas primero, compras después. En cada lado primero se revisa cada orden pendiente de la empresa (mantener, cambiar o cancelar, decisión 106) y después se evalúa una operación nueva: venta si hay lotes libres; compra si no había una compra pendiente.
3. Cada orden enviada queda PENDIENTE; se ejecuta desde la barra siguiente (inmediata al precio de esa barra; programada solo si el precio alcanza el límite, y siempre a su precio límite: decisión 105), por partes si el volumen no alcanza. Una compra «si sube a» (Elder, decisión 191) espera al revés: se cumple cuando una barra alcanza ese precio desde abajo; si lo salta, paga el mínimo de esa barra.
4. Al cierre lo pendiente vence y se libera lo reservado.

## Ver el resultado
En la consola del servidor aparecen líneas ORDEN y EJECUCION; en el log central, filtrando nivel «T» o tipo EJECUCION y `mode=simulacion`.

## Ejemplo ficticio
Compra programada de 10 a 990 con barras 1000, 1000, 990: queda pendiente hasta que una barra cierre en 990 o menos; ejecuta como máximo la parte del volumen permitida y origina un lote.

## Problemas habituales
- Una compra no se envía: puede haber una compra pendiente del mismo instrumento (ORDEN_PENDIENTE) o saldo insuficiente.
- Cancelación: se confirma en el acto, libera lo reservado y deja la orden en CANCELADA. Reemplazo: orden nueva por lo que quedaba sin ejecutar, vinculada a la cancelada (decisión 106). No hay stop todavía.

Tests: `tests/test_intermediario.py`, `tests/test_revision.py`.

## Revalidación del presupuesto de pérdida (I-080)

Las ejecuciones se recorren por barra y orden; cada parcial de venta usa su costo de lote residual y comisión de venta efectiva. Solo consume margen la ejecución confirmada que pierde; una que gana no lo devuelve (decisión 299). Se rechaza el fill negativo que llevaría las pérdidas del día de la empresa por encima del límite, sin cancelar automáticamente la orden; las siguientes barras podrán cumplir si mejora el precio. Las pérdidas latentes no cuentan.
