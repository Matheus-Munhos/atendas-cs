"""Cópia de segurança do banco do portal Atendas CS.

    python ferramentas/backup.py

Cria dados/backups/atendas_cs_AAAA-MM-DD_HHMM.db usando a cópia segura do SQLite
(funciona com o servidor ligado).
"""
import datetime
import os
import sqlite3

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGEM = os.path.join(RAIZ, "dados", "atendas_cs.db")
PASTA = os.path.join(RAIZ, "dados", "backups")


def main():
    if not os.path.exists(ORIGEM):
        print("Banco não encontrado em", ORIGEM, "- inicie o servidor uma vez para criá-lo.")
        return
    os.makedirs(PASTA, exist_ok=True)
    destino = os.path.join(PASTA, "atendas_cs_%s.db" % datetime.datetime.now().strftime("%Y-%m-%d_%H%M"))
    origem = sqlite3.connect(ORIGEM)
    copia = sqlite3.connect(destino)
    with copia:
        origem.backup(copia)
    copia.close()
    origem.close()
    print("Backup criado em", destino)


if __name__ == "__main__":
    main()
