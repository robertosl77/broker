"""Encolar perfiles de empresas seguidas y archivadas (sin consultas IOL). python -m scripts.repair_company_graphs"""
import argparse
from backend.company_graphs import pedir_lista
from backend.store import connect, initialize, transaction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Actualizar también los perfiles vigentes.")
    args = parser.parse_args()
    db = connect()
    try:
        initialize(db)
        with transaction(db) as c:
            n = pedir_lista(c, force=args.force)
        print(f"{n} perfiles encolados; Broker los procesa en segundo plano cuando su motor esté abierto.")
    finally:
        db.dispose()


if __name__ == "__main__":
    main()
