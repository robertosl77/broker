# Auditoría de Nivel 2 — Elder 1.1 intradiario

**Fecha:** 26/12/2026. **Código auditado:** `version-1` en
[`e6490d1`](https://github.com/robertosl77/broker/commit/e6490d160e9ba22c7bcc820f7768e54508074068),
integración de [PR #107](https://github.com/robertosl77/broker/pull/107).
**Rama de auditoría:** `auditoria-elder-n2`. **Seguimiento:**
[#51](https://github.com/robertosl77/broker/issues/51) y
[#104](https://github.com/robertosl77/broker/issues/104) (proyección).
El titular aprobó continuar la auditoría del N2 antes del N3. Esta entrega
es diagnóstica: no modifica código operativo, reglas vigentes ni la estrategia
activa. Las correcciones propuestas requieren aprobación.

## Marco y método

Fuente exclusiva para juzgar fidelidad: [Alexander Elder, Trading for a Living
(1993)](../../books/Elder_Trading_for_a_Living.pdf), blob
`cfb8dbb6466ce4ff586bed9bc3685072ed23bb8f`, numeración **impresa**:
cap. 43, pp. 235–243 (Triple Pantalla); cap. 29, pp. 151–156 (Williams);
cap. 30, pp. 156–162 (Estocástico); cap. 41, pp. 221–227 (Elder-Ray);
cap. 42, pp. 227–234 (Fuerza); cap. 45, pp. 247–253 (canales).
No se agregan las reglas de otros autores. Se contrastan asimismo decisiones
[191, 197, 198, 199 y 200](../decisiones.md), distinguiéndolas de la fuente
bibliográfica. El análisis es de acciones/CEDEAR intradiarios y posiciones
largas, no una reconstrucción de las reglas de swing o ventas cortas.

Se revisaron el intérprete específico, JSON de estrategia, contrato, ambos
formatos de IA, transformación de datos N1/N2 y entrega de escenarios a N3
**solo para comprobar la interfaz**. No se auditan ejecución de órdenes,
gestión de stops, riesgo, carry ni decisión 199 en este trabajo.

## 1. Matriz de fidelidad de la Triple Pantalla

| Regla de Elder | Evidencia en código | Resultado |
|---|---|---|
| Diferentes marcos; mayor primero; 60/10 min expresamente admisibles en intradía (43, p. 237) | `marea` 60 min y oscilador 10 min en `elder.py:85-92`; tercera pantalla sin indicador nuevo | Conforme a adaptación intradiaria aprobada |
| Tendencia por pendiente de histograma MACD; EMA13 alternativa admisible (43, pp. 237–239) | `marea.py`, `elder.py:85-92`; selección única | Conforme; EMA es elección de Broker, no el original |
| Comprar/esperar con marea ascendente; mantenerse fuera de las compras con marea bajista/plana (43, p. 239) | `elder.py:111-115`; N3 comprueba marea + activa + gatillo | Conforme en la puerta combinada; campo `activa` ambiguo (B02) |
| Usar oscilador de marco intermedio, no sumar votos (43, pp. 239–241) | `elder.py:88-92`, `_senal` | Conforme |
| Estocástico en sobreventa bajo 30 con marea favorable (43, p. 240) | N1 zona de ambas líneas; N2 acepta solo seleccionado | Conforme; regresión N1/N2 de PR #107 |
| Elder-Ray: Bear Power negativo y que asciende con marea favorable (41, p. 225; 43, pp. 239–240) | N1 retroceso; `elder.py:60-63` | Conforme; condiciones deseables no son imprescindibles |
| Williams %R ventana de 4–5 barras, nivel de sobreventa y filtro de marea (29, pp. 155–156; 43, p. 240) | Ventana 5 y umbral 90 en escala invertida; `elder.py:64-67` | Conforme para sobreventa; divergencia incompleta (B01) |
| Fuerza EMA2 negativa, salvo nuevo mínimo de varios períodos (42, 43, p. 239) | `indice_fuerza.py`, `elder.py:68-70` | Conforme en simulación; ventana de 10 lecturas es adaptación, volumen real pendiente #101 |
| Divergencia Estocástico: nuevo mínimo de precio y mayor mínimo de oscilador con giro; mayor calidad si reentra a la banda (30, pp. 159–160) | `_divergencias_elder.py`, `_senal` | Conforme para divergencia genérica, confirmación de 2 barras y vigencia de un corte son adaptaciones; fuerza de señal no diferencia decisión |
| Tercera pantalla: compra por ruptura un tick sobre el máximo de la barra previa (43, p. 241) | `barra_previa.py` y `elder.py:111` | Conforme en transferencia; tick de un centavo es convención de Broker, no validado contra tick real del instrumento |
| Corto plazo: salida por indicador de la segunda pantalla (p. ej., Fuerza positiva o Estocástico en 70) (43, p. 243) | `elder.py:53-71,123-127` | Conforme para los dos ejemplos; otras salidas discrecionales y canal son combinación documentada |
| Canal como referencia de valor y soporte/resistencia, no recorrido futuro (45, pp. 247–250) | `canal.py`, `elder.py:98-138`, `seguimiento.limitar` | Fórmula de envolvente afín al libro; predicción de extremos/horarios y calibración del ancho en cada corte son adaptaciones, no reglas de Triple Pantalla |

El sistema original utiliza pendiente del histograma MACD; también acepta
EMA13 y otros seguidores de tendencia (43, pp. 237–238). No es obligatorio
incluir cada indicador de todo el libro. En particular, RSI no es la opción
preferente para esta pantalla (p. 241). Cap. 29 incluye también *failure
swings*; son ampliación opcional, no requisito explícito de la entrada
de Triple Pantalla de p. 240. No ampliar el catálogo indiscriminadamente.

## 2. Hallazgos reproducibles

Los identificadores B01–B11 corresponden a casos del diagnóstico
[`scripts/auditar_elder_n2.py`](../../scripts/auditar_elder_n2.py).
La gravedad y las remediciones siguientes son **propuestas de auditoría**;
no implican que los once sean órdenes erróneas o once fallos del autor.

| ID | Prioridad propuesta | Observación y efecto | Criterio de aceptación propuesto |
|---|---|---|---|
| B01 | Alta · fidelidad | Williams: el capítulo 29 exige que el primer extremo exceda la referencia y el segundo falle en excederla; N2 acepta cualquier divergencia alcista nueva, incluso `fuerte=false`. Prueba con %R 80→65 y zona media activa entrada, sin haber cruzado 90. | Exigir reentrada de banda para señal de divergencia Williams del cap. 29; mantener la sobreventa como vía independiente de cap. 43. Estocástico conserva su regla diferente. Probar ambas direcciones. |
| B02 | Media · contrato | `activa=true` refleja la onda aunque marea BAJA/PLANA o ausente (`PARCIAL`). La puerta actual de N3 **sí** impide la compra; no es evidencia de que esté comprando contra la tendencia. | Separar onda válida de entrada habilitada; resultado inequívoco para cualquier consumidor, sin cambiar el criterio comercial de N3. |
| B03 | Alta · disponibilidad | Sin el canal, N2 devuelve INDETERMINADO incluso con marea, oscilador y gatillo válidos. El canal no es condición necesaria de entrada de Triple Pantalla. | Mantener estado de las pantallas y gatillo si son defendibles; rango/salida por canal nulos cuando falte. Acordar representación compatible y no inventar precios. |
| B04 | Alta · disponibilidad | Con volatilidad nula/no disponible, N2 descarta toda la señal de entrada, aunque las tres pantallas tienen evidencia. La escala temporal estimada no es requisito de Elder. | Desacoplar señal, gatillo y salida por oscilador de la proyección temporal; no forzar operación si falta una salvaguarda acordada. |
| B05 | Media · temporal | Con 5 minutos restantes, mínimo y máximo futuros se colocan a las 18:00 simultáneamente. El contrato actual lo admite. | Sin puntos contradictorios ni orden ficticio; respetar cierre efectivo de la rueda y emitir rango si la secuencia no es defendible. |
| B06 | Alta · significado | N2 produce siempre corte→límite inferior→límite superior en COMPRA, aun cuando marea no sube, y usa canal como objetivo. El libro describe límites de valor, no que ambos se tocarán. Esta trayectoria es adaptación legada (191/197), no fallo del cálculo del canal. | Exponer canal por separado de rango proyectado, sin imponer que primero baja y luego sube; identificar claramente objetivo de referencia vs gatillo. |
| B07 | Alta · coherencia | El alcance de 197/198 se aplica después de decidir en `simulation._proyecciones` y `seguimiento.limitar`; el techo bruto sigue siendo `salida_prevista` del N2/N3 y alimenta el cálculo **informativo** del neto esperado de compra (decisión 101). El gráfico puede mostrar otro techo. No prueba que se esté autorizando una compra por ese neto. | Separar explícitamente pared de canal, rango alcanzable, gatillo y salida prevista en datos/log/UI; preservar gatillo, toma de ganancia y controles vigentes. Aplicar alcance de manera coherente a las proyecciones cuando corresponda y validar 197/198. |
| B08 | Crítica · paridad IA/contrato | Ollama/Gemini comparten esquema genérico, Express emite una trayectoria y luego arma escenario genérico. Ningún formato garantiza `marea`, `activa`, `gatillo`, `stop` ni campo de salida discrecional `tomar_ganancia`. El validador admite ese escenario COMPLETO. N3 mecánico no puede activar una compra sin sus campos; no se probó una solicitud real a proveedores. | Contrato Elder tipado y validado en N2; las pantallas determinísticas deben ser comunes a motores, IA solo complementa proyección si se aprueba. No confiar en el cumplimiento textual del prompt. |
| B09 | Alta · unidades IA | `a_pesos` convierte solo enteros con ciertas claves. El prompt pide pesos, pero `media`, `gatillo`, `stop`, `abajo`, `arriba` quedan en centavos, y histograma float no se escala. En ejemplo, media 10000→10000 en vez de 100. También revisar Bull/Bear Power y precios de pivotes; no convertir oscilador sin dimensión ni Fuerza como si fueran precio. | Conversión por técnica y campo/unidad, conservando K/D/%R y etiqueta de Fuerza. Prueba con payloads de cada técnica, ambas interfaces, sin doble conversión. |
| B10 | Alta · insumo N1/N2 | `velas.agrupar` cierra por índice temporal aunque falte observación final: `[100,101,None]` produce `[101,99,102]`. Otras barras pueden saltarse sin marca. N2 no distingue esa cobertura ni edad; no equivale a usar una barra abierta futura, pero puede usar una barra incompleta o vieja como última válida. | Propagación de integridad/fecha/cobertura, rechazar o marcar incompleta la barra con cierre faltante; verificar actuales y anteriores, no inventar OHLC. No cambiar otras estrategias sin pruebas. |
| B11 | Baja · trazabilidad | `referencias_evidencia` e insumos `usados` listan todos los indicadores válidos incluyendo los alternativos que no decidieron. El detalle `pantallas` separa alternativas, pero el resumen global no. | Identificar determinantes vs informativos y motivo específico de faltante para reproducir decisiones. |

### Ejemplo de alcance (B06/B07)

Fixture sintético, valores **relativos** al precio del corte: N2 declara
mínimo a −500 centavos, techo/salida a +2000 centavos y gatillo a +101
centavos. Se fuerza un alcance ilustrativo de −100/+200 centavos.
`seguimiento.limitar` muestra +200 centavos como máximo y quita la
trayectoria; la salida N2 conserva +2000 centavos.
El techo de referencia de canal no es una estimación llegada a ese precio.
La diferencia de diez veces **es ilustrativa**, no una medición de mercado.
La regla 197 fue deliberadamente gráfica, por eso no es una contradicción
con su alcance aprobado. Se propone clarificar el contrato antes de cambiarlo.

### Desajustes de documentación y límites de esta auditoría

- Separar en `elder.json` lo que es regla del autor de la decisión de
  Broker. En T2/T4/T5 se mezclan señales del libro con ventana de pivotes,
  selección exclusiva y combinación de salidas. Canal como rango futuro,
  horario, umbrales y calibración deben permanecer explícitamente adaptados.
- `grafo_noticias` figura obligatorio en el JSON, pero el intérprete Elder
  mecánico no usa noticias como señal. El libro, en cap. 43, no requiere
  ese grafo; la IA genérica puede recibirlo. Distinguir cobertura de
  plataforma de requisito del autor; no agregar filtro no aprobado.
- Cap. 45 trata el canal según pendiente y contexto: una ruptura puede
  mostrar fuerza. Usar pared superior como salida discrecional en Broker
  es una combinación aprobada; no reemplazar la marea ni convertirla en
  un gatillo de venta corta. No cambiar reglas de N3 en esta fase.
- La decisión 199 de no permitir pérdidas, si elegida, diverge de stops
  estrictos del libro; se deja para auditoría N3. No se evalúa autorización
  o ejecución de órdenes reales aquí.

## 3. Evidencia de pruebas

Ejecutar desde raíz:

```sh
PYTHONPATH=. python tests/test_elder_n1_n2.py
PYTHONPATH=. python scripts/auditar_elder_n2.py
```

- Suite específica PR #107: **10/10** aprobadas.
- Diagnóstico: **12** casos A conformes, **11** criterios B no satisfechos,
  con salida observada por cada caso. Los B incluyen defectos, ambigüedades
  y adaptaciones documentadas que requieren clarificación; no todas tienen
  igual gravedad ni son reglas textuales del libro.
- Barrido determinista: tres curvas sintéticas (7, 23, 623), dos activos
  por curva, 44 cortes de 10:40 a 17:50, 4 osciladores y 2 intenciones:
  **264 cortes/activo, 2.112 interpretaciones**. 1.968 COMPLETO y 144
  PARCIAL, las 144 por Fuerza sin cobertura suficiente al inicio. Cero
  errores de contrato genérico, cero puertas de compra con estado PARCIAL;
  107 puertas de entrada (no son compras ejecutadas). En 121 casos `activa`
  fue verdadera con marea no alcista, pero la puerta combinada las excluyó.
- En los 264 cortes/activo con Estocástico, usando alcance de respaldo
  por volatilidad (no diez ruedas reales), pared inferior fuera del
  alcance en **134/264 (50,8 %)**; superior en **125/264 (47,3 %)**.
  Esto mide diferencia de representación, no precisión ni rentabilidad.
- Sin dependencias instaladas para suite integral de API/BD; sin evaluación
  de IOL real, proveedores IA ni backtest de operaciones. No se usa
  información privada ni se envían operaciones.

**Criterio de fidelidad ≥90 %:** las reglas principales demostradas de la
Triple Pantalla son mayormente coherentes; no se certifica ese umbral global.
No tiene sentido dividir 12 por 23: los controles B se eligieron
precisamente para intentar descubrir fallos y varios evalúan integración
de Broker, no reglas independientes de Elder. Calificar primero criterios
normativos, ponderación y adaptaciones aceptadas; validar contratos y
calibrar con datos reales fuera de muestra antes de certificar.

## 4. Orden sugerido de corrección (pendiente de aprobación)

1. N2: modelo explícito de pantallas, puerta y contrato específico;
   resolver B01–B04, B08–B09 y B11; separación entrada frente a cobertura
   de rango. Pruebas de no activación con datos incompletos y paridad
   de interfaz, con respuestas IA simuladas primero.
2. N2/proyección B05–B07: resolver #104 sin cambiar las señales de Elder.
   Mantener paredes del canal como referencia; rango alcanzable conforme
   197/198, con unidades, horizonte y origen explícitos; sin trayectoria
   obligatoria; medir error de extremos reales y comparar contra referencia
   base usando cortes estrictamente cronológicos fuera de muestra.
3. Insumos B10 y volumen #101: verificar integridad en 10/60 min y volumen
   negociado por intervalo; no rellenar silenciosamente huecos.
4. Solo después, auditoría independiente N3 (stops, trailing, riesgo,
   pérdidas y ejecución real). No se recomienda habilitar mercado real
   sobre la base de esta prueba técnica.

Las prioridades anteriores son sugeridas, no nuevas decisiones aprobadas.
Se concentran en #51 y #104; no se abren issues de implementación sin
el acuerdo del titular.

## Seguimiento de la primera fase

La matriz anterior documenta la línea base de version-1 e6490d1; se conserva
para comparar resultados. La [corrección N2 fase 1](elder_correccion_n2_fase1.md)
registra los siete hallazgos resueltos en la rama de trabajo y cuatro pendientes.
El script reproducible se actualizó para probar el contrato final, incluido
el ensamblado determinístico de resultados de IA, no el formato crudo.


## Seguimiento 28/12/2026 — entrada, alcance y G1 (inicio de auditoría N3)

- **Evidencia B07:** en un reporte de simulación el gatillo de compra estaba prácticamente en la cotización observada y se ejecutó. Las tres pantallas habilitaron la entrada. El techo intradiario proyectado al corte era inferior al precio de equilibrio con ambas comisiones. La compra no se vetó por neto negativo: decisión 101, deliberadamente informativa al comprar. El techo bruto de canal no es un precio cuya llegada se asegure. Diferenciar esa regla común y la adaptación de horizonte de la tercera pantalla del cap. 43; no alterar el gatillo del autor por este hallazgo.
- **G1-N3 (prioridad propuesta alta):** el cap. 47, p. 261, permite agregar cuando la posición anterior está protegida al equilibrio o mejor. En el reporte ya existía un lote de una rueda anterior; el mismo corte informó que venderlo a pérdida estaba vetado y creó una nueva entrada. El último stop informado del lote previo estaba por encima de su entrada nominal pero por debajo incluso del costo total de compra y del equilibrio neto incluyendo venta. `proponente_elder._en_riesgo` compara el stop con `lote.entrada` si existe (precio bruto), no con el costo neto de liquidación. Prueba aislada con ejemplo ficticio: entrada 100, costo de compra 100,67, stop 100,30, comisión ordinaria de salida 0,6655 %; la función retorna falso pese a una pérdida neta aproximada de 1,04 al stop. No se ejecutó una prueba integrada de la corrida. Revisar también una salida obligada vetada por la decisión 216: que un stop calculado haya superado la entrada no significa que pueda ejecutarse. Evaluar G1 con equilibrio neto, ejecución realmente habilitada, lote retenido, órdenes pendientes, cambio de comisión por rueda y costo real. Mantener la decisión 216 y las reglas del autor; no levantar el veto de pérdidas ni incorporar cambios sin acuerdo.
- **Auditoría propuesta:** reproducir cada operación con precios y parámetros disponibles al corte; separar entrada técnica, alcance intradiario, costos, stop, autorización efectiva y resultado realizado/abierto; comprobar primero la fidelidad G1 y el contrato N2/N3. Contrastar contra no operar y contra las mismas ruedas y costos; no atribuir la rentabilidad total a un caso aislado. Usar ejemplos ficticios en el repositorio. El titular solicita priorizar Elder; Murphy queda registrado para después (#104). No se autoriza desarrollo en esta nota.


### Seguimiento — nueva entrada después de tres salidas protectoras (28/12/2026)

El titular observó otra compra condicionada por encima de la cotización actual en un valle y una posterior salida en pérdida que consumió casi toda la ganancia previa de la empresa. En la simulación, tres lotes de ruedas anteriores habían salido por stop con resultado neto positivo; la nueva entrada no infringía G1 por esos lotes ya cerrados. La marea horaria aún era ascendente y las dos líneas del Estocástico recién habían entrado en sobreventa; se programó el escalón encima del máximo de la barra previa (cap. 43, p. 241). El informe indicaba que la media hora reciente no confirmaba la marea, pero ese dato solo afecta el sesgo del alcance informativo aprobado, no las tres pantallas. Al cambiar la marea horaria se ejecutó la salida obligada con pérdida, permitida por el saldo realizado previo conforme a 216; el saldo del día siguió positivo. El precio de equilibrio intradiario al momento de programar ya superaba el máximo proyectado. El neto informado a la compra también era negativo (estimado con comisión ordinaria y techo técnico). Reducir el precio al observado habría reducido la pérdida, no garantizado una venta rentable ni una ejecución. Caso adicional de B07/decisión 101: separar fidelidad del gatillo, calidad de estimación, viabilidad económica de la entrada y autorización de salida. Evaluar sin cambiar al autor ni activar reglas nuevas.

### Seguimiento — frecuencia operativa, capital disponible y trazabilidad (28/12/2026)

El titular solicita verificar primero la corrección de las decisiones de Elder, no incrementar por defecto la cantidad de empresas ni alterar las tres pantallas. El relevamiento exploratorio de calibraciones muestra que predominan las esperas por marea horaria y Estocástico, seguidas por G1; la falta de saldo no aparece como motivo determinante en esa muestra. Una espera identifica el primer requisito que impidió avanzar, no necesariamente todos. No se dispone aquí del registro íntegro de la corrida ni de sus parámetros históricos por corte; la muestra no certifica rentabilidad ni fidelidad de todas las actuaciones. El máximo de acciones por orden afecta el tamaño, no la generación de señales. Aumentar el universo modifica asimismo el tope de exposición por empresa (decisión 207).

Propuesta a acordar: mantener un universo y configuración constantes durante la auditoría, reconstruir N1 → N2 → propuesta N3 → controles comunes → orden → ejecución por corte, con valores y parámetros originales, y separar fidelidad al libro, expectativa económica y resultado efectivo. Evaluar todas las ruedas de una corrida, motivos de espera y vetos, órdenes pendientes o no ejecutadas, operaciones netas de comisiones, patrimonio realizado y abierto, exposición y capital disponible. Comparar sobre iguales datos, costos y parámetros con no operar; después ensayar variantes de universo de instrumentos y cantidades de manera controlada. Ver [I-041/I-042](../fichas/log_central.md) para trazabilidad. No se aprueba un nuevo filtro económico ni modificación de autor o de límites generales en esta nota.
