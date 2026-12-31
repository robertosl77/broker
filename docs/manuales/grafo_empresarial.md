# Grafo empresarial — primera entrega N7

[Issue #139](https://github.com/robertosl77/broker/issues/139) · [Ficha I-095](../fichas/nivel7_inteligencia_contextual.md) · [Investigación de ChatGPT](../investigaciones/nivel7/README.md)

## Ver y actualizar
1. Abrir Empresas y desplegar una empresa seguida. Junto al calendario y archivo está el ícono de tres nodos unidos.
2. Abrirlo: se distingue el instrumento BYMA de su empresa, la versión, fecha real, fuentes, relaciones y estado.
3. Si no existe, pulsar **Crear grafo**. La cola persiste aun si el navegador se cierra. El motor de Broker lo prepara en segundo plano, no el navegador.
4. Seleccionar un nodo para centrar el visor en sus vecinos directos, incluidos los que provengan de otros perfiles disponibles del seguimiento y archivo de esa cuenta y modo. Seleccionar otro para continuar. **Atrás** vuelve al anterior; **Inicio** vuelve a la empresa original. El filtro busca por etiqueta o clase del nodo. La leyenda encima del esquema distingue continua (documentada), punteada (candidata) y color histórico (fin de vigencia informado que ya pasó). El detalle muestra dirección, fuentes, fechas y perfiles de origen. No son efectos de noticias ni recomendaciones de compra/venta. Si no aparecen otros vecinos, faltan relaciones registradas: no se genera información nueva por hacer clic: solo si se solicita explícitamente o está encolada por la agenda.
5. Al seleccionar un nodo de una empresa propia seguida o archivada, el detalle ofrece **Obtener grafo**, **Actualizar grafo** o **Reintentar**, según su estado. Si solo coincide el nombre exacto y único con el catálogo, el aviso lo identifica como candidato; al pedirlo no se fusionan identidades por nombre. El visor relee las relaciones durante el trabajo; si los identificadores no se pudieron reconciliar, **Explorar perfil propio** permite consultarlo por separado sin perder el recorrido, sin inventar relaciones.
6. Pulsar **Actualizar grafo** si necesitás revisar información. Un error conserva la versión anterior y permite reintentar. Al archivar no se elimina el conocimiento. Desde el filtro Archivadas se puede abrir el mismo visor, crear o actualizar el grafo sin reactivar el seguimiento.

Una nueva empresa real en seguimiento se encola automáticamente. En Simulación, los símbolos conocidos también; los inventados no se enlazan con entidades reales. La vista de Simulación muestra conocimiento actual, no histórico; no participa en sus decisiones.

## Empresas ya cargadas
En la línea de tiempo, **Grafos de empresas → Actualizar todo** encola los perfiles faltantes, vencidos o con error de las empresas propias del modo visible (incluidas archivadas). Omite los vigentes sanos y trabajos pendientes/en curso. No es necesario ejecutar el batch: la acción usa el mismo servicio. El paso informa cuántos perfiles están disponibles, faltan, están en cola o tienen error; si algún error persiste se puede reintentar.

La reparación por terminal sigue disponible desde el directorio raíz, con el mismo entorno de Broker:
- Windows: `scripts\repair_company_graphs.bat`
- Terminal: `python -m scripts.repair_company_graphs` (o el Python de .venv).
- Para forzar también los vigentes: agregar `--force`.

El batch encola las empresas seguidas y archivadas de las listas reales y simuladas, una sola vez por símbolo, sin consultar IOL ni enviar órdenes. Abrir el motor de Broker para procesarlas. Si no hay cuentas registradas, no carga nada. No ejecutarlo sobre una base equivocada: usa la misma configuración de BD de Broker. El botón individual usa la misma cola. Una búsqueda fallida se puede reintentar a pedido; la agenda puede volver a solicitarla el siguiente día bursátil.

## Parámetros
En Parámetros del dueño → **Fuentes empresariales**, se ve el catálogo. SEC y Wikidata no requieren clave; por eso no hay campos para ellas. GLEIF, CNV y BYMA quedan pendientes de integración automática. La gestión de credenciales para proveedores registrados que requieran clave permite nombre editable, sustitución y eliminación, cifrado con el mismo mecanismo local que GNews, y muestra solo los últimos cuatro caracteres. No habilita proveedores todavía no implementados ni comprueba su acceso hasta integrar el adaptador real. Si SEC bloquea por identificación de aplicación, configurar `BROKER_SEC_USER_AGENT` con contacto válido y respetar políticas de acceso.

## Agenda
Después del grafo de noticias aparece **Grafos de empresas**. Desde las 08:50 de la agenda Real, comprueba una vez al día y encola perfiles seguidos y archivados faltantes, con versión de al menos 30 días o con error, si hoy no se solicitó ya su actualización y no están en cola. El paso muestra hora real de comprobación y faltantes, en cola, errores y antigüedad. Una versión reciente cuenta para ese control, aun cuando la cobertura económica sea parcial. Desde la decisión 290, crea también los ausentes automáticamente desde esa revisión. El trabajo corre en la misma cola asíncrona y no retrasa la apertura; tampoco interpreta noticias. Si falla, se conserva la última versión. En Simulación no se ejecuta por reloj ficticio ni se pretende reconstruir relaciones al día simulado.

## Estado y límites
Primera entrega: consulta pública de SEC (identidad SIC y enlace anual) y Wikidata (candidatos, con un máximo de 60 relaciones); relaciones económicas tipadas en siete ejemplos de referencia, con documentación previa cuando está disponible. La lectura semántica de todos los informes, la identificación de proveedores desconocidos, porcentajes de exposición, reconciliación total con noticias, GLEIF/CNV/BYMA automáticos y los informes de Ollama quedan para entregas siguientes. Las versiones son inmutables por instrumento con identificadores canónicos de empresas; el visor reúne vecinos registrados cuando comparten identificadores (no modifica versiones); no hay fusión general con noticias ni propagación de impactos todavía. [#141](https://github.com/robertosl77/broker/issues/141), [#143](https://github.com/robertosl77/broker/issues/143). SEC: observación pendiente [#142](https://github.com/robertosl77/broker/issues/142).

Desde decisión 289 ([#144](https://github.com/robertosl77/broker/issues/144)), la línea de tiempo y la vecindad incluyen el archivo propio; identifica cuántos perfiles archivados están disponibles o vigentes. No añade empresas al seguimiento ni a las consultas de precios. El alcance de noticias e interpretación de oportunidades de archivadas corresponde a las futuras entregas del Nivel 7.
