# Grafo empresarial — primera entrega N7

[Issue #139](https://github.com/robertosl77/broker/issues/139) · [Ficha I-095](../fichas/nivel7_inteligencia_contextual.md) · [Investigación de ChatGPT](../investigaciones/nivel7/README.md)

## Ver y actualizar
1. Abrir Empresas y desplegar una empresa seguida. Junto al calendario y archivo está el ícono de tres nodos unidos.
2. Abrirlo: se distingue el instrumento BYMA de su empresa, la versión, fecha real, fuentes, relaciones y estado.
3. Si no existe, pulsar **Crear grafo**. La cola persiste aun si el navegador se cierra. El motor de Broker lo prepara en segundo plano, no el navegador.
4. Seleccionar un nodo del diagrama o filtrar por rubro, producto o empresa. Las líneas continuas tienen información documentada y las punteadas son candidatas; el detalle muestra fuente y vigencia informada. No son efectos de noticias ni recomendaciones de compra/venta.
5. Pulsar **Actualizar grafo** si necesitás revisar información. Un error conserva la versión anterior y permite reintentar. Al archivar no se elimina el conocimiento.

Una nueva empresa real en seguimiento se encola automáticamente. En Simulación, los símbolos conocidos también; los inventados no se enlazan con entidades reales. La vista de Simulación muestra conocimiento actual, no histórico; no participa en sus decisiones.

## Empresas ya cargadas
Desde el directorio raíz, con el mismo entorno de Broker:
- Windows: `scripts\repair_company_graphs.bat`
- Terminal: `python -m scripts.repair_company_graphs` (o el Python de .venv).
- Para forzar también los vigentes: agregar `--force`.

El batch encola las empresas seguidas de las listas reales y simuladas, una sola vez por símbolo, sin consultar IOL ni enviar órdenes. Abrir el motor de Broker para procesarlas. Si no hay cuentas registradas, no carga nada. No ejecutarlo sobre una base equivocada: usa la misma configuración de BD de Broker. El botón individual usa la misma cola. Una búsqueda fallida se reintenta a pedido.

## Parámetros
En Parámetros del dueño → **Fuentes empresariales**, se ve el catálogo. SEC y Wikidata no requieren clave; por eso no hay campos para ellas. GLEIF, CNV y BYMA quedan pendientes de integración automática. La gestión de credenciales para proveedores registrados que requieran clave permite nombre editable, sustitución y eliminación, cifrado con el mismo mecanismo local que GNews, y muestra solo los últimos cuatro caracteres. No habilita proveedores todavía no implementados ni comprueba su acceso hasta integrar el adaptador real. Si SEC bloquea por identificación de aplicación, configurar `BROKER_SEC_USER_AGENT` con contacto válido y respetar políticas de acceso.

## Agenda
Después del grafo de noticias aparece **Grafos de empresas**, revisión informativa a partir de las 08:50. Detalla faltantes, en cola, errores y antigüedad. Una versión reciente cuenta para ese control, aun cuando la cobertura económica sea parcial. Como criterio inicial se consideran desactualizados tras 30 días. No se encolan automáticamente cada mañana ni se retrasa la apertura; tampoco se interpreta ninguna noticia. En simulación no se pretende reconstruir las relaciones conocidas al día simulado.

## Estado y límites
Primera entrega: consulta pública de SEC (identidad SIC y enlace anual) y Wikidata (candidatos, con un máximo de 60 relaciones); relaciones económicas tipadas en siete ejemplos de referencia, con documentación previa cuando está disponible. La lectura semántica de todos los informes, la identificación de proveedores desconocidos, porcentajes de exposición, reconciliación total con noticias, GLEIF/CNV/BYMA automáticos y los informes de Ollama quedan para entregas siguientes. Las versiones son inmutables por instrumento con identificadores canónicos de empresas; no hay fusión general de grafos ni propagación de impactos todavía.
