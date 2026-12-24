"""Segunda pantalla de Elder: el Estocástico del gráfico de 10 minutos (E:30, págs. 156 a 160; E:43, pág. 240).

%K compara el cierre con el máximo y el mínimo de las últimas `periodo` barras; %D lo suaviza sumando `suavizado` barras arriba y abajo
de la cuenta. Se mira %D: Elder prefiere la versión lenta porque filtra el ruido. Debajo de `sobreventa` hay una caída para comprar; en
`sobrecompra`, una suba para vender. Elder nombra también el Índice de Fuerza, pero necesita un volumen confiable."""

from ._velas import cerradas, numero

NOMBRE, VERSION, MARCOS = "estocastico", "1", ("10min",)


def calcular(parametros, datos, corte, marco):
    periodo, suavizado = int(numero(parametros, "periodo", 2)), int(numero(parametros, "suavizado"))
    sobreventa, sobrecompra = numero(parametros, "sobreventa"), numero(parametros, "sobrecompra")
    barras, cob = cerradas(datos, marco, periodo + suavizado)

    def d(hasta):
        arriba = abajo = 0
        for i in range(hasta - suavizado, hasta):
            tramo = barras[i - periodo + 1:i + 1]
            piso, techo = min(b[1] for b in tramo), max(b[2] for b in tramo)
            arriba, abajo = arriba + barras[i][0] - piso, abajo + techo - piso
        return round(100 * arriba / abajo, 1) if abajo else 50.0
    valor = d(len(barras))
    return {"valor": valor, "anterior": d(len(barras) - 1), "sobreventa": sobreventa, "sobrecompra": sobrecompra,
            "zona": "SOBREVENTA" if valor < sobreventa else "SOBRECOMPRA" if valor >= sobrecompra else "MEDIA"}, cob
