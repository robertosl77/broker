"""Decisión 213: ingreso con Google, con credenciales firmadas de verdad."""

import time
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from google.auth import crypt, jwt
from google.auth.exceptions import TransportError
from google.oauth2 import id_token

from backend import api

CLIENTE = "prueba.apps.googleusercontent.com"


@pytest.fixture(scope="module")
def llave():
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "prueba")])
    ahora = datetime.now(UTC)
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nombre)
        .issuer_name(nombre)
        .public_key(clave.public_key())
        .serial_number(1)
        .not_valid_before(ahora - timedelta(days=1))
        .not_valid_after(ahora + timedelta(days=1))
        .sign(clave, hashes.SHA256())
    )
    privada = clave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    publica = certificado.public_bytes(serialization.Encoding.PEM).decode()
    return crypt.RSASigner.from_string(privada, "k"), publica


@pytest.fixture
def credencial(llave, monkeypatch):
    firmante, publica = llave
    monkeypatch.setattr(id_token, "_fetch_certs", lambda *_: {"k": publica})

    def crear(desfase=0, audiencia=CLIENTE):
        emitida = int(time.time()) + desfase
        datos = {
            "iss": "https://accounts.google.com",
            "aud": audiencia,
            "sub": "1",
            "iat": emitida,
            "exp": emitida + 3600,
        }
        return jwt.encode(firmante, datos).decode()

    return crear


@pytest.mark.parametrize("desfase", [0, 5, 45, -3630])
def test_tolera_poca_diferencia_de_hora(credencial, desfase):
    assert api.verify(credencial(desfase), CLIENTE)["sub"] == "1"


@pytest.mark.parametrize(
    "desfase, audiencia, texto",
    [
        (600, CLIENTE, "atrasada"),
        (-4200, CLIENTE, "adelantada"),
        (0, "otra.apps.googleusercontent.com", "otra aplicación"),
    ],
)
def test_rechazo_dice_el_motivo(credencial, desfase, audiencia, texto):
    with pytest.raises(ValueError) as error:
        api.verify(credencial(desfase, audiencia), CLIENTE)
    codigo, motivo = api.rechazo_google(error.value)
    assert codigo == 401
    assert texto in motivo


def test_sin_conexion_con_google():
    codigo, motivo = api.rechazo_google(TransportError("sin red"))
    assert codigo == 503
    assert "conectarse con Google" in motivo


def test_motivo_generico_no_repite_el_error():
    codigo, motivo = api.rechazo_google(ValueError("Wrong number of segments: b'secreto'"))
    assert codigo == 401
    assert "secreto" not in motivo
