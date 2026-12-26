# Roberto IA — Proyección direccional intradiaria (0.3.0)

**Estado:** implementación para revisión y calibración. No es aprobación de integración ni de operación real.

**Origen:** auditoría del titular de una rueda de simulación (26/12/2026), relacionada con [#104](https://github.com/robertosl77/broker/issues/104). La decisión 124 separa las adaptaciones RI1 y RI2 de Murphy; la 198 mejora los extremos mostrados por Murphy y Elder, no esta variante de Roberto IA.

## Defecto y alcance

1. RI1 utilizaba un recorrido aleatorio simétrico aunque RI2 clasificara la dirección como alcista o bajista.
2. En la barra que completaba los 12 retornos, la volatilidad histórica diaria se sustituía por la intradiaria, generando discontinuidad.
3. N1 tenía disponible tendencia en 5 min, pero el template no la solicitaba. Con la ventana de 5 barras y dos pivotes confirmados por lado, puede faltar cobertura incluso cuando una trayectoria visual parece tendencial. No se modifica el detector compartido ni se fuerzan soportes.

## Implementación

- Template: `roberto_ia.json` 0.3.0, con `proyeccion_direccional: true` y tendencia en 5 min. Murphy, Elder, Aziz y Connors no habilitan esta bandera.
- N2 mecánico: `backend/nivel2/python.py`. Con datos históricos suficientes y dos o más retornos intradiarios, calcula la raíz de la mezcla de varianzas, con peso intradiario creciente hasta 95% (24 retornos). Se conserva un prior histórico de 5% para no colapsar ante un tramo plano. Si no existe histórica válida, se sigue exigiendo un mínimo de 12 retornos intradiarios y desvío positivo.
- Sea `A = sigma * sqrt(barras_restantes) * sqrt(2/pi)`. Sea `s` el sesgo de la dirección RI2, entre -0,5 y +0,5, producto de: signo, límite 0,5, consenso absoluto de las señales, confirmación por eficiencia reciente y cobertura de hasta 12 retornos. La eficiencia es el retorno neto dividido por la suma de los retornos absolutos. La confirmación es `(1 + signo * eficiencia)/2`. La desviación inferior es `A*(1-s)`, la superior `A*(1+s)`. Se convierten a precios mediante las exponenciales sobre el último precio.
- Si hay soporte/resistencia al alcance, prevalece el nivel. Si no, se usa el extremo correspondiente. Para la salida posterior al mínimo se aplica el alcance de suba al tiempo restante, limitado por el techo global. Los horarios siguen siendo estimaciones de recorrido, no predicciones de orden de extremos ni garantías.
- Dirección neutra/indeterminada: alcance simétrico. Contradicción intradiaria: reduce el sesgo. El sesgo y la fuente de volatilidad se explican en el registro.
- No se cambia ninguna regla, parámetro ni módulo de N3; en venta sus objetivos pueden cambiar al recibir una proyección diferente. No se modifica la configuración de las demás estrategias ni la lógica común cuando la bandera está desactivada.

Los coeficientes y ventanas son criterios técnicos de esta entrega; **no se atribuyen a Murphy ni representan una probabilidad validada**.

## Validación

`python -m unittest discover -s tests -p test_roberto_proyeccion.py -v` permite ejecutar las pruebas aisladas sin DB ni servicios externos. Cubren mezcla, falta de datos, tramo plano, dirección/fuerza, soportes, cobertura de tendencia, causalidad, cierre y compatibilidad sin bandera.

La prueba local del intervalo auditado con precios de la exportación y contexto técnico reconstruido mostró menor error medio de los extremos, pero no mejora en todos los cortes. El histórico estaba redondeado; no equivale a la reproducción integral de la jornada. Falta validar sobre varias empresas y fechas fuera de la muestra, incluyendo sesiones laterales y cambios de dirección; comparar MAE de ambos extremos contra la versión anterior, cobertura y resultados netos de costes, sin modificar las reglas de N3. No se incorporan los datos de esa exportación al repositorio.
