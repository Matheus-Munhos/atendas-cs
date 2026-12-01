"""Gera uma nova senha provisória para um acesso, direto no banco.
Use quando ninguém da gestão conseguir entrar no portal.

    python ferramentas/redefinir_senha.py amandas@atendas.com.br
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "servidor"))
import banco  # noqa: E402
import seguranca  # noqa: E402


def main():
    if len(sys.argv) != 2:
        print("Uso: python ferramentas/redefinir_senha.py e-mail@atendas.com.br")
        return
    banco.preparar()
    con = banco.conectar()
    u = banco.usuario_por_email(con, sys.argv[1])
    if not u:
        print("Nenhum acesso com o e-mail", sys.argv[1])
        return
    senha = seguranca.senha_provisoria()
    banco.definir_senha(con, u["id"], senha, trocar=True)
    banco.definir_ativo(con, u["id"], True)
    banco.encerrar_sessoes_do_usuario(con, u["id"])
    print("Nova senha provisória de %s: %s" % (u["email"], senha))
    print("A pessoa troca a senha em Minha conta no próximo acesso.")


if __name__ == "__main__":
    main()
