"""Broker V1. Primer recorrido con datos de demostración."""

import sys

if sys.platform == "win32":
    # Python trae su propia lista de certificados. En una PC de empresa, la red puede firmar las conexiones con uno que solo
    # conoce Windows: se usan los de Windows, como el navegador, sin dejar de verificar (decisión 231).
    import truststore

    truststore.inject_into_ssl()
