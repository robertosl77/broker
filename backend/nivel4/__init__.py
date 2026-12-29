"""Nivel 4 · cuidado del dinero (decisión 230). Recibe lo que pide el autor (nivel 3) y lo aprueba, lo achica o lo retiene.

  limites.py      las reglas de ganancia mínima y pérdida máxima: el único lugar donde se decide si una venta se frena
  horario.py      desde cuándo se puede operar, sea quien sea el autor
  controles.py    todos los controles de una operación (horario, cantidad, saldo, tope por empresa y los límites de arriba)
  ordenes.py      envía, reemplaza y cancela en el intermediario lo que quedó aprobado
  autorizador.py  el recorrido: pide al nivel 3, aplica los controles, registra la decisión y manda la orden

No conoce ninguna regla de los libros. El nivel 3 no conoce ningún límite de dinero."""
