# Estrategias de proyección por empresa

[Mapa de ideas](../ideas.md) · [Proyección](proyeccion.md) · [Calibración](calibracion.md)

## Objetivo

Estimar el siguiente precio objetivo de una sola empresa y el plazo en que podría alcanzarlo. Para una venta se estudia el próximo pico alcanzable y para una compra, el próximo valle. El horizonte inicial es intradiario. La modalidad de la orden se evalúa después. El barrido de empresas queda fuera de esta capa.

## Entradas y responsabilidades

1. Recibir la intención de compra o venta, la curva intradiaria hasta el corte, la última cotización con su hora y las [grafo de noticias](noticias.md#grafo-de-noticias) de la empresa disponibles al corte. El nivel superior identifica la empresa. La proyección individual no exige su nombre ni su identificador. Queda pendiente decidir si se requiere el tipo de instrumento.
2. El coordinador Python invoca las [técnicas habilitadas](ADI.md) para ese intervalo y reúne sus respuestas JSON. Python calcula y valida los valores numéricos.
3. La configuración selecciona una estrategia de interpretación mediante el patrón Strategy. El modelo local ejecutado con Ollama interpreta en conjunto los JSON de las técnicas y el grafo de noticias recibido, considerando impactos directos e indirectos, positivos, negativos o inciertos, según los criterios de esa estrategia. Explicita las señales que coinciden, las que se contradicen y la evidencia faltante.
4. Todas las estrategias reciben los mismos datos y devuelven la misma estructura: estrategia y versión, corte, precio de referencia, precio objetivo estimado, horizonte, dirección y fundamentos. Si la evidencia no permite estimar un precio, devolver el objetivo vacío y explicar qué falta.

El grafo es una entrada obligatoria del nivel dos (I-008). Su diseño se definirá en el bloque Noticias; todas las estrategias reciben el mismo grafo disponible al corte.

## Estrategias intercambiables

- **Roberto–ChatGPT** conserva los criterios propios elaborados en el proyecto.
- **Murphy** se basará en *Análisis técnico de los mercados financieros*, de John J. Murphy. Falta documentar las reglas concretas de interpretación y distinguir los criterios del autor de las adaptaciones propias.
- **Futuras estrategias** se incorporan con el mismo contrato. Una vez registradas, se puede cambiar de estrategia por configuración sin reescribir las técnicas, el coordinador ni la integración con Ollama.

## Historial

2026-12-19 · Se acuerda separar el cálculo de cada técnica de la interpretación intercambiable para comparar proyecciones por empresa. Quedan pendientes el modelo local concreto y las reglas detalladas de cada estrategia.
