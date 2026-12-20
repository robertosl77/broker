# Nivel 1 · Técnicas de análisis

Estado: primera entrega (decisiones 51 a 54, issue #40). Sin interfaz todavía.

## Qué hace
Calcula técnicas determinísticas en Python sobre datos que recibe y devuelve un JSON por técnica. No sabe si los datos son simulados o reales. No decide ni interpreta: el nivel 2 interpreta los resultados válidos.

## Estructura
```
backend/nivel1/
  contrato.py     formato de entrada y salida, estados, serie conocida al corte
  registro.py     catálogo de técnicas disponibles
  ejecutor.py     ejecuta una técnica o las que declara una estrategia
  tecnicas/       un módulo por técnica (hoy: medias_moviles)
backend/simulation_inputs.py   traduce el escenario simulado al formato de entrada
```

## Entrada
```
{tecnica, parametros, corte, instrumento{simbolo, moneda},
 datos{ultimo{precio,hora}, intradiaria{marco,barras[]}, anual{marco,normalizada,version,barras[]}, grafo}}
```

## Salida
```
{tecnica, version, marco, parametros, corte, instrumento,
 estado: VALIDO | OMITIDO | FALLIDO, incidencia, codigo, motivo, cobertura{marco,requeridas,disponibles,desde,hasta},
 resultado, referencias_evidencia}
```

## Reglas
1. Las técnicas y sus parámetros las declara la estrategia (`nivel_1.tecnicas`, ver `docs/estrategias/murphy.json`).
2. Sin parámetro declarado la técnica se omite; no hay valores por defecto atribuidos al autor.
3. Solo se usa información disponible al corte: en 1D, días cerrados anteriores al del corte.
4. Lo declarado que aún no existe en el catálogo se omite con motivo.
5. Un fallo en una técnica no detiene las demás.
6. Todo resultado distinto de VALIDO es una incidencia (`incidencia: true`) con `codigo` (PARAMETRO_AUSENTE, DATOS_AUSENTES, COBERTURA_INSUFICIENTE, ULTIMO_AUSENTE, TECNICA_NO_REGISTRADA, MARCO_NO_ADMITIDO, ERROR_INTERNO) y motivo. La gravedad no la decide la técnica sino la estrategia (obligatoria o complementaria). Registro central: #50.

## Técnicas disponibles
| Técnica | Marco | Parámetros | Resultado |
|---|---|---|---|
| medias_moviles | 1D | `periodos` (lista de enteros) | medias, posición del último valor respecto de cada una, orden de la corta y la larga |

Pendientes: resto del catálogo (#43), marcos 1W, 1M y 5min (#44), persistencia y log (#45), grafo (#46), ejecución puntual visible (#47), nivel 2 (#48).

## Cómo probar
1. Instalar dependencias de desarrollo: `pip install -r requirements-dev.txt`.
2. Ejecutar `python3 -m pytest -q tests/test_nivel1.py`.
3. Verificar que pasan los 9 casos (cálculo, parámetro ausente, cobertura insuficiente, sin información posterior, técnica no registrada, fallo interno, estrategia de Murphy y datos simulados).
