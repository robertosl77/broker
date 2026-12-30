# Biblioteca de referencia de Broker

Inventario consolidado el 22/12/2026 en `version-1`: revisión de las 13 ramas remotas visibles y de los cuatro commits históricos de `books/`. Se encontraron cuatro títulos y seis archivos distintos. Se conservan los formatos y las traducciones de Murphy; no se elimina material.

| Autor | Obra | Archivo |
| --- | --- | --- |
| John J. Murphy | Análisis técnico de los mercados financieros | [PDF en español](../../books/Murphy_Analisis_Tecnico_ES.pdf) |
| John J. Murphy | Technical Analysis of the Financial Markets | [PDF en inglés](../../books/Murphy_Technical_Analysis_EN.pdf) · [EPUB en inglés](../../books/Murphy_Technical_Analysis_EN.epub) |
| Alexander Elder | Trading for a Living | [PDF](../../books/Elder_Trading_for_a_Living.pdf) |
| Perry J. Kaufman | Trading Systems and Methods | [DJVU](../../books/Kaufman_Trading_Systems_and_Methods.djvu) |
| Kevin J. Davey | Algo Trading Cheat Codes | [EPUB](../../books/Davey_Algo_Trading_Cheat_Codes.epub) |

## Faltantes para auditar estrategias implementadas

Según los JSON de [Aziz](aziz.json) y [Connors](connors.json), sus fuentes principales son:

- Andrew Aziz: *How to Day Trade for a Living*, tercera edición. No se encontró el archivo en las ramas revisadas.
- Larry Connors y Cesar Alvarez: *Short Term Trading Strategies That Work* (2008). No se encontró el libro completo ni el resumen como archivo en las ramas revisadas.

[Elder](elder.json) se hizo con el libro completo de la tabla (decisión 191).

## Trazabilidad

Se renombraron los archivos sin alterar sus bytes; se reutilizó el SHA de cada objeto Git. Los nombres se identificaron por los nombres anteriores y datos bibliográficos; esta tarea no certifica el contenido, la edición, la integridad editorial ni la cobertura de los libros.

| Archivo actual | SHA Git original |
| --- | --- |
| `books/Murphy_Analisis_Tecnico_ES.pdf` | `c9c83bea0cb243120e11af46180ac78d8ae00475` |
| `books/Murphy_Technical_Analysis_EN.pdf` | `f8354208e6317d0ba25ed906efe884c44202e154` |
| `books/Davey_Algo_Trading_Cheat_Codes.epub` | `f3dbdfbe30562ad4e3b36691b997d5b825bf4cd8` |
| `books/Murphy_Technical_Analysis_EN.epub` | `c100b1a0d17f8ef22774e358305c0ec6f6a55ba9` |
| `books/Kaufman_Trading_Systems_and_Methods.djvu` | `09fff3cdf7aa13e1b70b5f5b9da671145091bb8d` |
| `books/Elder_Trading_for_a_Living.pdf` | `cfb8dbb6466ce4ff586bed9bc3685072ed23bb8f` |
