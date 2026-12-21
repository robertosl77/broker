"""Crea .env a partir de .env.example y pide los datos de acceso que falten.

Lo usa scripts/instalar.bat en la primera instalación. Es repetible: solo pregunta
por las claves que siguen vacías y nunca borra lo que ya está cargado.
"""

import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

PREGUNTAS = (
    (
        "BROKER_GOOGLE_CLIENT_ID",
        "Client ID de Google de Broker (termina en .apps.googleusercontent.com)",
    ),
    (
        "BROKER_AI_ADMIN_EMAILS",
        "Correo de Google del dueño de Broker (el que configura el sistema)",
    ),
)


def vacias(lineas):
    """Claves de PREGUNTAS que figuran sin valor en .env (o que no figuran)."""
    valores = {}
    for linea in lineas:
        texto = linea.strip()
        if texto and not texto.startswith("#") and "=" in texto:
            clave, valor = texto.split("=", 1)
            valores[clave.strip()] = valor.strip()
    return [clave for clave, _ in PREGUNTAS if not valores.get(clave)]


def completar(lineas, respuestas):
    """Devuelve las líneas con las respuestas no vacías cargadas en su clave."""
    pendientes = {k: v.strip() for k, v in respuestas.items() if v and v.strip()}
    salida = []
    for linea in lineas:
        clave = linea.split("=", 1)[0].strip() if "=" in linea else ""
        if clave in pendientes and not linea.lstrip().startswith("#"):
            salida.append(f"{clave}={pendientes.pop(clave)}")
        else:
            salida.append(linea)
    salida.extend(f"{clave}={valor}" for clave, valor in pendientes.items())
    return salida


def main(raiz=RAIZ, preguntar=input):
    env = raiz / ".env"
    if not env.exists():
        shutil.copyfile(raiz / ".env.example", env)
        print("Se creó .env a partir de .env.example.")
    lineas = env.read_text(encoding="utf-8").splitlines()
    faltan = vacias(lineas)
    if not faltan:
        print(".env ya tiene los datos de acceso.")
        return 0
    print("Completá los datos (Enter para dejarlo para después):")
    textos = dict(PREGUNTAS)
    respuestas = {clave: preguntar(f"  {textos[clave]}: ") for clave in faltan}
    env.write_text("\n".join(completar(lineas, respuestas)) + "\n", encoding="utf-8")
    sin_cargar = [clave for clave in faltan if not respuestas[clave].strip()]
    if sin_cargar:
        print("Quedan sin cargar en .env: " + ", ".join(sin_cargar))
    return 0


if __name__ == "__main__":
    sys.exit(main())
