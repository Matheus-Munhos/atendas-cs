"""Senhas e sessões do portal Atendas CS.

As senhas são guardadas com PBKDF2-SHA256 (200 mil iterações) e sal aleatório.
As sessões ficam no banco, com validade de 12 horas, e o token vai num cookie HttpOnly.
"""
import hashlib
import hmac
import secrets
import string
import time

ITERACOES = 200_000
VALIDADE_SESSAO = 12 * 60 * 60  # 12 horas

SENHAS_COMUNS = {
    "12345678", "123456789", "1234567890", "senha123", "password", "atendas123",
    "qwerty123", "abc12345", "11111111", "00000000", "senha1234", "mudar123",
}


def gerar_hash(senha, sal=None):
    sal = sal or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(sal), ITERACOES)
    return h.hex(), sal


def conferir_senha(senha, hash_salvo, sal):
    h, _ = gerar_hash(senha, sal)
    return hmac.compare_digest(h, hash_salvo)


def senha_provisoria():
    """Senha aleatória de 12 caracteres, com letras e números, sem caracteres ambíguos."""
    alfabeto = "".join(c for c in string.ascii_letters + string.digits if c not in "0OolI1")
    while True:
        s = "".join(secrets.choice(alfabeto) for _ in range(12))
        if any(c.isdigit() for c in s) and any(c.isalpha() for c in s):
            return s


def validar_politica(senha, nome="", email=""):
    """Política de senha do portal: 8 caracteres, não só números,
    diferente de senhas comuns e sem conter o nome. Retorna a mensagem de erro ou None."""
    if len(senha) < 8:
        return "A senha precisa ter pelo menos 8 caracteres."
    if senha.isdigit():
        return "A senha não pode ter só números."
    if senha.lower() in SENHAS_COMUNS:
        return "Essa senha é muito comum. Escolha outra."
    partes = [p for p in (nome or "").lower().split() if len(p) >= 3]
    usuario = (email or "").split("@")[0].lower()
    if len(usuario) >= 3:
        partes.append(usuario)
    if any(p in senha.lower() for p in partes):
        return "A senha não pode conter o seu nome."
    return None


def novo_token():
    return secrets.token_urlsafe(32)


def agora():
    return int(time.time())
