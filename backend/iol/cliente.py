"""Cliente de la API de IOL Inversiones (v1, api.iolinversiones.com), solo lectura (decisión 135).

Única escritura: pedir el token de acceso con usuario y clave (vence en minutos y se renueva). Todo lo demás son consultas GET a
rutas de una lista cerrada; cualquier otra se rechaza acá, antes de salir a la red. Los mensajes de error nunca incluyen la
clave, el token ni la respuesta completa de IOL."""

import re
import threading
import time

import requests

BASE = "https://api.iolinversiones.com"
ESPERA = (5, 15)  # segundos: conexión y respuesta
MARGEN = 60  # el token se renueva un minuto antes de vencer
PLAZO = "T1"  # liquidación en 24 horas: donde se opera la mayor parte de las acciones y CEDEARs
PERMITIDAS = tuple(re.compile(p) for p in (
    r"/broker/market-data/[A-Z0-9.]{1,12}/quote",
    r"/broker/market-data/[A-Z0-9.]{1,12}/bars",
    r"/broker/assets/[A-Z0-9.]{1,12}",
    r"/broker/accounts/AR/positions",
    r"/broker/accounts/AR/balances",
    r"/broker/accounts/activities/operations",
    r"/broker/watchlists",
))


class IolError(Exception):
    """`codigo`: CREDENCIALES, SIN_PERMISO, LIMITE, RED, RESPUESTA o NO_EXISTE. El texto se puede mostrar al usuario."""

    def __init__(self, codigo, texto):
        super().__init__(texto)
        self.codigo = codigo


class Cliente:
    def __init__(self, usuario, clave, sesion=None):
        self._usuario, self._clave = usuario, clave
        self._http = sesion or requests.Session()
        self._candado = threading.Lock()
        self._token = self._renovar = None
        self._vence = 0.0

    # --- acceso ---------------------------------------------------------------------------------------
    def _pedir_token(self, datos):
        try:
            r = self._http.post(BASE + "/auth/token", json=datos, timeout=ESPERA, allow_redirects=False)
        except requests.RequestException:
            raise IolError("RED", "No se pudo llegar a IOL. Revisá la conexión a internet.") from None
        if r.status_code in (400, 401, 422):
            raise IolError("CREDENCIALES", "IOL rechazó el usuario o la clave.")
        if r.status_code == 403:
            raise IolError("SIN_PERMISO", "IOL no permite el acceso por API con esta cuenta.")
        if r.status_code != 200:
            raise IolError("RED", f"IOL no está respondiendo ({r.status_code}).")
        cuerpo = _datos(r)
        if not isinstance(cuerpo, dict) or not cuerpo.get("access_token"):
            raise IolError("RESPUESTA", "IOL devolvió una respuesta de acceso inesperada.")
        self._token, self._renovar = cuerpo["access_token"], cuerpo.get("refresh_token")
        self._vence = time.monotonic() + max(60, int(cuerpo.get("expires_in") or 900)) - MARGEN

    def _acceso(self, forzar=False):
        with self._candado:
            if self._token and not forzar and time.monotonic() < self._vence:
                return self._token
            if self._renovar:
                renovar, self._renovar = self._renovar, None
                try:
                    self._pedir_token({"refresh_token": renovar, "grant_type": "refresh_token"})
                    return self._token
                except IolError as e:
                    if e.codigo != "CREDENCIALES":  # el de renovación también vence: se entra de nuevo con la clave
                        raise
            self._pedir_token({"username": self._usuario, "password": self._clave, "grant_type": "password"})
            return self._token

    def _get(self, ruta, params=None):
        if not any(p.fullmatch(ruta) for p in PERMITIDAS):
            raise PermissionError("Ruta de IOL no permitida: Broker solo consulta.")
        for intento in (0, 1):
            token = self._acceso(forzar=intento == 1)
            try:
                r = self._http.get(BASE + ruta, params=params, timeout=ESPERA, allow_redirects=False,
                                   headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
            except requests.RequestException:
                raise IolError("RED", "IOL no respondió a tiempo.") from None
            if r.status_code != 401:
                break
        if r.status_code in (401, 403):
            raise IolError("SIN_PERMISO", "IOL no permite esa consulta con esta cuenta. Consultalo con IOL.")
        if r.status_code == 429:
            raise IolError("LIMITE", "IOL pidió esperar: demasiadas consultas seguidas.")
        if r.status_code in (400, 404, 422):
            raise IolError("NO_EXISTE", f"IOL no reconoce esa consulta ({r.status_code}).")
        if r.status_code != 200:
            raise IolError("RED", f"IOL no está respondiendo ({r.status_code}).")
        return _datos(r)

    # --- consultas ------------------------------------------------------------------------------------
    def cotizacion(self, simbolo):
        r = self._get(f"/broker/market-data/{simbolo}/quote", {"market": "BCBA", "term": PLAZO})
        if not isinstance(r, dict) or not isinstance(r.get("prices"), dict):
            raise IolError("RESPUESTA", f"IOL no devolvió la cotización de {simbolo}.")
        return r

    def empresa(self, simbolo):
        """Nombre, tipo y moneda de lo que opera en Buenos Aires con ese símbolo."""
        r = self._get(f"/broker/assets/{simbolo}", {"market": "BCBA"})
        if not isinstance(r, dict) or str(r.get("symbol") or simbolo).upper() != simbolo:
            raise IolError("NO_EXISTE", f"IOL no encuentra {simbolo}.")
        return r

    def historia(self, simbolo, desde, hasta):
        """Una barra por día. IOL no ofrece barras más chicas: las del día las arma Broker con las cotizaciones."""
        r = self._get(f"/broker/market-data/{simbolo}/bars", {"market": "BCBA", "from": f"{desde} 00:00:00", "to": f"{hasta} 23:59:59"})
        return _lista(r, "bars")

    def tenencias(self):
        return _lista(self._get("/broker/accounts/AR/positions"), "positions")

    def saldos(self):
        """Dinero en pesos de la cuenta, por plazo de liquidación."""
        r = self._get("/broker/accounts/AR/balances")
        if not isinstance(r, dict) or not isinstance(r.get("ars"), dict):
            raise IolError("RESPUESTA", "IOL devolvió el saldo con un formato inesperado.")
        return r["ars"]

    def favoritos(self):
        """Símbolos de Buenos Aires de todas las listas de favoritos, en su orden y sin repetir. IOL no documenta la forma exacta."""
        r = self._get("/broker/watchlists")
        if isinstance(r, dict):
            r = next((r[k] for k in ("watchlists", "items", "results") if isinstance(r.get(k), list)), None)
        if not isinstance(r, list):
            raise IolError("RESPUESTA", "IOL devolvió los favoritos con un formato inesperado.")
        sueltos = [x for e in r if isinstance(e, dict) for x in (e["items"] if isinstance(e.get("items"), list) else [e])]
        return list(dict.fromkeys(str(x["symbol"]).strip().upper() for x in sueltos
                                  if isinstance(x, dict) and x.get("symbol") and str(x.get("market") or "BCBA").upper() == "BCBA"))

    def operaciones(self, desde, hasta):
        r = self._get("/broker/accounts/activities/operations", {"start_date": desde, "end_date": hasta, "country": "AR", "state": "all"})
        return _lista({"operaciones": r}, "operaciones")


def _datos(r):
    """El contenido de `data`: toda respuesta de IOL viene como {meta, data, error}."""
    try:
        cuerpo = r.json()
    except ValueError:
        raise IolError("RESPUESTA", "IOL devolvió una respuesta que no se pudo leer.") from None
    if not isinstance(cuerpo, dict) or cuerpo.get("error") or "data" not in cuerpo:
        raise IolError("RESPUESTA", "IOL devolvió una respuesta inesperada.")
    return cuerpo["data"]


def _lista(r, clave):
    if not isinstance(r, dict) or not isinstance(r.get(clave), list):
        raise IolError("RESPUESTA", "IOL devolvió una lista con un formato inesperado.")
    return r[clave]
