# Nivel 3 · La decisión del autor

Estado: proponente mecánico, Ollama, Ollama express o Gemini, a elección del dueño en «Parámetros» (decisiones 66, 67 y 85; issues #53 y #55). Las órdenes las envía el nivel 4.

## Qué hace
Para un instrumento y una intención (VENTA o COMPRA) en un corte: pide la proyección al nivel 2 y devuelve lo que haría el autor según su libro, con precio, cantidad y motivo. No aprueba ni envía nada: el pedido pasa al [nivel 4](nivel4.md), que cuida el dinero (decisión 230).

## Proponentes
| Proponente | Qué hace |
|---|---|
| mecánico | Python, sin IA (decisión 120). Aplica las reglas de Murphy de la estrategia: no compra contra la tendencia, compra en el retroceso, exige stop protector y beneficio/riesgo de 3 a 1 (en precios, sin comisiones; decisión 124), solo agrega a posiciones ganadoras y con tamaño decreciente. Ver [Intérprete Python](interprete_python.md). |
| ollama / gemini | El modelo local (Ollama) o la conexión de IA del dueño (Gemini, decisión 90), con las mismas instrucciones. El modelo configurado en «Inteligencia local (Ollama)» propone acción, modalidad, precio, cantidad y lote con un motivo breve. Se precalcula antes de bloquear la base, como el nivel 2. Una respuesta inadmisible interrumpe el corte (I-040). |
| ollama express | El mismo modelo local, con la consulta y la respuesta en pocas líneas de texto (decisión 155). Mismas reglas, validaciones y controles que `ollama`. Con una estrategia de Aziz conviene elegirlo en los dos niveles: el proponente mecánico espera siempre si la proyección viene de una IA. |

El objetivo del nivel 2 es el mínimo defendible para COMPRA y el máximo para VENTA. La salida prevista es el mayor precio del recorrido del nivel 2 después del corte (decisión 85); desde la decisión 101 es solo informativa para la compra.

## Estados
| Estado | Significa |
|---|---|
| DECIDIDA | Hubo evaluación. Acción final COMPRAR, VENDER o ESPERAR (la espera fundada también es una decisión). Al revisar una orden pendiente: MANTENER, MODIFICAR o CANCELAR (decisión 106). |
| NO_EVALUABLE | No se pudo evaluar: evidencia insuficiente, el nivel 2 no entregó objetivo o el horizonte no está habilitado. |
| INTERRUMPIDA | Falló el nivel 2 o el proponente. Incidencia crítica; el corte se detiene. |

Validación de una propuesta: APROBADA, AJUSTADA (se redujo la cantidad al máximo y se revalidó) o VETADA (la acción final pasa a ESPERAR y se conserva la propuesta original).

## Ventas obligadas del autor
Aziz y Elder venden sin esperar una proyección cuando el precio toca el stop, cambia la tendencia o termina la rueda (`salidas.py`, decisiones 127 y 191). El nivel 3 solo dice qué lotes manda vender el autor. Si tus límites lo permiten lo resuelve el [nivel 4](nivel4.md#controles).

## Espera propia para comprar
Una estrategia puede declarar `configuracion.parametros.espera_compra_min`: hasta que pasen esos minutos desde la apertura no compra, y el corte dice «La estrategia no compra hasta las …» (`espera.py`, decisión 239). Hoy ninguna la declara. La espera general es del [nivel 4](nivel4.md#espera-tras-la-apertura).

## Cómo probar
1. Ejecutar `python3 -m pytest -q tests/test_nivel3.py tests/test_nivel3_ollama.py tests/test_ollama_express.py tests/test_revision.py tests/test_settings.py`.
2. Iniciar sesión como dueño y abrir «Parámetros › Inteligencia local (Ollama)».
3. Elegir `ollama`, `ollama express` o `gemini` en «Intérprete del nivel 2» y en «Quién propone en el nivel 3». Ollama necesita el modelo definido; Gemini, la conexión de IA activa en Parámetros › Motor de interpretación.
4. Iniciar una simulación y mirar la consola donde corre Broker: «IA: corte HH:MM preparado, N consultas» cuenta las del nivel 2 y las del nivel 3.
5. Tocar un corte en el gráfico de una empresa: el recuadro muestra la decisión, el valor estimado por el nivel 2 y el motivo que escribió el modelo.

### Aziz 0.5: venta existente sin un nuevo máximo

Ante falta de evidencia N2 (no un fallo de motor), la decisión de venta
de Aziz tiene un camino determinista común a los cuatro proponentes.
Una orden pendiente se conserva, una meta persistida puede evaluarse
sin proyección nueva, y no se repite la primera mitad si no hay evidencia
del segundo nivel. Un lote sin meta aplicable espera; los stops y el cierre
siguen teniendo prioridad, sujetos a la configuración de pérdidas.
Comisiones, delta y controles de una orden nueva siguen activos.
El rango informativo N2 nunca se usa como meta. Ver
[auditoría Aziz](../estrategias/aziz_auditoria_n2_n3.md).

## Delta de pérdida diaria por empresa (I-080, #117)

En Parámetros › Nivel 4 · Cuidado del dinero (junto a las ganancias mínimas), reemplaza «Permitir vender en pérdida». El importe se carga en pesos. Se consideran ventas confirmadas del mismo instrumento y rueda, netas de comisiones de compra y venta, asignando el costo residual proporcional a parciales. **Con delta $0 nunca se vende perdiendo ni por debajo de la ganancia mínima, aunque lo ganado hoy lo cubra** (decisión 229): el lote espera, también si tocó el stop o termina la rueda. Con delta $100, las ventas en pérdida de la empresa pueden sumar hasta $100 en el día, haya ganado o no (decisión 299): tras ganar $2.000, un stop puede perder hasta $100. Una venta por ganancia (Estocástico, canal, objetivo) siempre espera la ganancia mínima, sea cual sea el delta. El presupuesto se revalida al precio y cantidad de ejecución; no incluye ganancias previstas ni otros instrumentos. No veta compras por sí solo. Un stop que excede ese presupuesto queda retenido; el lote sigue expuesto a caída. No es garantía de pérdida máxima de la posición. Preferencias explícitas anteriores: Sí = vacío (sin límite); No = cero. Sin preferencia previa se propone cero. La opinión sobre lotes manuales sin saldo confirmado no autoriza pérdidas presupuestadas.

Si el límite retiene un lote, los demás de la empresa se siguen vendiendo (decisión 227). El corte dice por qué vendería el autor, cuánto perdería, cuánto perdió hoy la empresa y cuál es el límite. Prueba: `python -m pytest -q tests/test_delta_perdida_diaria.py tests/test_aziz.py tests/test_elder.py`.

## Con qué técnica se decide (decisión 283)

`backend/tecnica.py`. Cada pedido del autor lleva `tecnica`: `{nombre, tipo, nivel1}`. `tipo` es `TECNICA` (lectura del gráfico), `REGLA` (norma del autor o de Broker) o `SIN_DATO`; `nivel1`, las técnicas que la sostienen, como «módulo marco». El nivel 4 agrega `freno` si un límite de dinero impidió el pedido y lo guarda en `detail.tecnica` y en la columna `technique` del log central.

Una regla nueva en un proponente tiene que marcar la suya: `_esperar(motivo, tecnica.es("Nombre", "modulo 10min"))` o `tecnica.regla("Nombre")`. El nombre va en hasta 40 caracteres. Sin marca, la decisión sale como «no informada por el motor». Prueba: `python -m pytest -q tests/test_tecnica.py`.

## Elder · Comparación de ondas (decisiones 296–297, #148)

La selección ya no se hace en Parámetros. Con cualquier combinación de motores,
N3 pide cuatro proyecciones con el mismo contrato y evalúa las reglas por
alternativa. Si N3 es mecánico usa las muestras prospectivas que ya terminaron en esa
corrida para comparar esperanza neta; si ninguna es positiva, espera.
Sin evidencia suficiente para establecer una comparación usa la propuesta estocástica técnicamente válida como respaldo, sujeta a N4. Las salidas obligadas y el seguimiento de órdenes
pendientes mantienen sus restricciones. Si N3 es Gemini, Ollama u Ollama Express,
compara las cuatro alternativas admisibles en una consulta conjunta, puede esperar
o elegir sin muestras suficientes justificando incertidumbre. El precálculo incluye
ambos niveles si requieren IA; se registra el proveedor y los cuatro motivos.
Ver [base Elder](../estrategias/elder.md).
En el detalle del corte se indica la elección por intención y en auditoría
se despliegan los cuatro escenarios. Los importes están en centavos;
probabilidades/factores son frecuencias y resultados históricos de muestras
virtuales, no previsiones garantizadas.
