"""De qué trata una noticia, por palabras y sin IA (decisión 257). Un solo tema por nota, con un valor fijo que un proceso mecánico pueda leer.

No dice si es buena o mala, y hoy no la usa ninguna estrategia. Si nada la identifica queda «sin_clasificar»: no se fuerza."""

import re

from .news_feeds import plano

SIN_TEMA = "sin_clasificar"
# (valor fijo, nombre en pantalla, palabras). Rige el primero que coincide: arriba van los que se reconocen con más seguridad.
# Las palabras son expresiones regulares sobre el texto en minúsculas y sin acentos.
TEMAS = (
    ("directivos", "Directivos", (
        r"\bnames? (a |an )?new\b", r"\bousted\b", r"\b(ceo|cfo|chairman|director|chief)\b.*\b(resigns?|steps? down|retires?|departs?|sold|sells?|donates?)\b",
        r"\binsiders? (is |are )?(selling|buying|bought|sold|sales?)\b", r"\bappoints?\b", r"\b(renuncio|renuncia|designo|designaron|nombro|nombraron)\b.*\b(presidente|director|gerente|ceo)\b",
        r"\bnuevo (presidente|ceo|gerente general|director)\b",
    )),
    ("justicia", "Justicia o delito", (
        r"\blawsuits?\b", r"\bsue[sd]?\b", r"\bsuing\b", r"\bcourts?\b", r"\bjudge\b", r"\bjury\b", r"\bclass action\b", r"\bfraud\b", r"\bdocument order\b", r"\bprobes?\b", r"\binvestigations?\b", r"\bsettlement\b",
        r"\b(la justicia|juicio|demanda judicial|demando|fallo judicial|juez|jueza|fiscalia|tribunal|corte suprema|causa judicial|sentencia|condena)\b",
        r"\b(allana|allanaron|allanamiento|detenidos?|detuvieron|captura|acusados?|profugo|atentado|explosivos?|estafa|fraude)\b", r"\bpaquetes? bomba\b", r"\b(el|la|un|una) fiscal\b", r"\blegal (tally|battle|fight|costs?)\b",
    )),
    ("dividendo", "Dividendo o recompra", (
        r"\b(declares?|raises?|hikes?|increases?|cuts?|suspends?|pays?|announces?|boosts?)\b[^.?]{0,40}\bdividends?\b(?! stock)", r"\bex-dividend\b",
        r"\b(share|stock) (buybacks?|repurchases?)\b", r"\bbuyback (program|plan)\b", r"\bstock split\b", r"\bdividendos?\b", r"\brecompra de (sus )?acciones\b",
    )),
    ("opinion", "Opinión o recomendación", (
        r"\banalysts\b", r"\banalyst (reports?|targets?|upside|ratings?|says|expects)\b", r"\bprice targets?\b", r"\btarget (price|cuts?)\b", r"\brating\b", r"\b(up|down)grade[sd]?\b", r"\bfair value\b", r"\boverweight\b", r"\bunderweight\b",
        r"\bopinion\b", r"\S+ vs\.? \S+", r"\b(better|strong|smarter|best) (ai |dividend |growth )?(stock|buy)\b", r"\ba buy\b", r"\bstocks? to buy\b", r"\bshould you (buy|sell)\b", r"\btime to (buy|sell)\b", r"\bbuy the dip\b", r"\bbulls?\b", r"\bbears\b", r"\bbest\b.*\bplay\b", r"\bbuying \w+ shares because\b", r"\bestimates are\b",
        r"\$[\d,]+ (between|in)\b",
        r"\bstill buying\b", r"\breasons\b", r"\bbull case\b", r"\bbear case\b", r"\bbullish\b", r"\bbearish\b", r"\bwhich (stock|could|is)\b", r"\bone (gets|dividend)\b",
        r"\bmichael burry\b", r"\bjim cramer\b", r"\bcathie wood\b", r"\bzacks\b", r"\bforget\b", r"\bgood investment\b", r"\bi'?m betting\b", r"\binvestors shouldn", r"\bholders sell\b",
        r"\bundervalued\b", r"\bovervalued\b", r"\bworth more by\b", r"\bdividend stock\b", r"\bwinner\b", r"\bpriced in\b",
        r"\b(analistas?|precio objetivo|recomienda[n]?|recomendacion|conviene comprar|que acciones comprar)\b",
    )),
    ("resultados", "Balance y resultados", (
        r"\bearnings\b", r"\b(quarter(ly)?|record|q[1-4]) (\w+ )?(revenues?|results|sales|profits?)\b", r"\bguid(es|ance)\b", r"\b(gross|operating|profit) margins?\b", r"\beps\b",
        r"\b(revenue|sales|profits?) (rises?|rose|falls?|fell|grows?|grew|jump(s|ed)?|drop(s|ped)?|beats?|miss(es|ed)?)\b", r"\bforecast\b", r"\b(net|quarterly) (income|loss|profit)\b",
        r"\b(balance trimestral|balance del|presento (su )?balance|resultados del|resultados trimestrales|ganancia neta|ganancias por|perdida neta|perdidas por|ebitda|facturacion|facturo)\b",
        r"\b(gano|perdio) (\$|u\$s|us\$|usd)",
    )),
    ("regulacion", "Gobierno y regulación", (
        r"\btariffs?\b", r"\bexport (\w+ )?(bill|curbs?|limits?|rules?|controls?|bans?|restrictions?)\b", r"\bchip (curbs?|law|act|equipment rules)\b", r"\bai curbs?\b",
        r"\bblacklist\b", r"\bmilitary list\b", r"\bsanctions?\b", r"\btrade deal\b", r"\bduty cut\b", r"\bantitrust\b", r"\b(digital|windfall|new) (\S+ )?tax\b", r"\brate cap\b", r"\bregulators?\b", r"\b(ftc|doj|sec) (\w+ )?(orders?|probe|charges|review)\b", r"\bfda\b", r"\bsec probe\b",
        r"\b(aranceles?|retenciones|tarifas?|tarifazo|decreto|regulacion|enargas|enre|cnv|sanciones|cepo|licitacion|privatizacion|impuestos?|concesion|subsidios?)\b",
        r"\b(gobierno|secretaria de energia|ministerio) (\w+ )?(autorizo|aprobo|oficializo|prohibio|dispuso|fijo)\b",
    )),
    ("servicio", "Fallas, paros y accidentes", (
        r"\boutages?\b", r"\brecalls?\b", r"\bworkers? strike\b", r"\bon strike\b", r"\b(cyberattack|data breach|hacked)\b", r"\b(plane|flight) (crash|emergency)\b", r"\bplant (fire|explosion)\b",
        r"\b(apagon|apagones|cortes? de (luz|energia|gas|servicio)|paro|huelga|accidente|incendio|derrame|ciberataque|sin luz)\b",
    )),
    ("negocio", "Inversiones, acuerdos y productos", (
        r"\bteams? up\b", r"\bpartner(s|ship)\b", r"\bacqui(res?|red|sition)\b", r"\bmerger\b", r"\braises (\$|rmb|us\$|€)", r"\b(\w+ )?orders for\b", r"\btakeover\b", r"\bipo\b", r"\bcapex (plan|spending|budget|estimate)\b", r"\bjoint venture\b",
        r"\bproject deals?\b", r"\b(signs?|signed|wins?|won|lands?|secures?) (\S+ ){0,5}(deal|contract|agreement|order)\b", r"\b(launches|unveils|launched)\b", r"\bbuilding\b.*\bfactor(y|ies)\b", r"\bspending estimate\b",
        r"\binvests?\b", r"\b(rigi|inversion|inversiones|invertira|adquirio|adquisicion|compro el|participacion en|oferta (\w+ )?por|fusion|acuerdo con|firmo|contrato|obligaciones negociables|emision de deuda)\b",
        r"\b(lanzo|lanzamiento|nueva planta|yacimiento|perforacion|exportacion de|gasoducto|oleoducto)\b",
    )),
    ("mercado", "Movimiento de la acción", (
        r"\b(stocks?|shares?|dow|nasdaq|market|futures)\b.*\b(falls?|fell|drops?|tumbles?|sinks?|slides?|slips?|plunges?|crash(es)?|rises?|rose|soar(s|ed)?|jumps?|jumped|surge[sd]?|rall(y|ies)|gains?|climbs?|underperformed)\b",
        r"\b(falls?|tumbles?|sinks?|slides?|slips?|plunges?|soars?|jumps?|surge[sd]?|rises?) (more|less|\d+(\.\d+)? ?%)", r"\blarger drop\b", r"\bafter a \d+% (run|rally|drop)\b",
        r"\b(worst|best) (quarter|week|month|day|year) (since|in|ever)\b", r"\bgolden cross\b", r"\b52-week (high|low)\b", r"\bis (up|down) \d", r"\bshort sellers\b", r"\bstock is \d+% off\b", r"\btechnical outlook\b", r"\bstocks? performed\b", r"\bcompanies fared\b", r"\bstock market today\b", r"\bs&p 500\b", r"\bcrushed\b",
        r"\b(acciones?|adrs?|merval|bolsa|papeles)\b.*\b(sube[n]?|subio|subieron|cae[n]?|cayo|cayeron|baja[n]?|bajo|trepa[n]?|salta[n]?|saltaron|se dispara[n]?|se hunde[n]?|retrocede[n]?|avanza[n]?)\b",
        r"\b(sube[n]?|cae[n]?|trepa[n]?|se dispara[n]?|se hunde[n]?)\b.*\b(acciones?|adrs?|merval|papeles)\b", r"\bwall street (sube|subio|cae|cayo|vuelve a|cerro|cierra|avanza|retrocede)\b",
    )),
)
NOMBRES = {**{valor: nombre for valor, nombre, _ in TEMAS}, SIN_TEMA: "Sin clasificar"}
_REGLAS = [(valor, re.compile("|".join(palabras))) for valor, _, palabras in TEMAS]


def _de(texto):
    """[(tema, las palabras que lo decidieron)] de todos los que coinciden, en orden."""
    texto = plano(texto).replace("’", "'")
    return [(valor, hallado.group().strip()) for valor, regla in _REGLAS if (hallado := regla.search(texto))]


def explicar(titulo, resumen=""):
    """(tema, palabras, «titulo» o «resumen», los otros que coincidían). Manda el título; el resumen solo cuenta si no alcanza."""
    for texto, lugar in ((titulo, "titulo"), (resumen, "resumen")):
        if hallados := _de(texto):
            return (*hallados[0], lugar, hallados[1:])
    return SIN_TEMA, None, None, []


def tema(titulo, resumen=""):
    return explicar(titulo, resumen)[0]
