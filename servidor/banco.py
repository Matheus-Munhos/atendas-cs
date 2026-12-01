"""Banco de dados do portal Atendas CS (SQLite).

Na primeira execução o banco é criado em dados/atendas_cs.db e preenchido com
dados/seed/dados.json (base de franquias, atendimentos dos relatórios das CSs,
oportunidades, pilotos, elogios e sugestões, comentários semanais) e
dados/seed/usuarios.json (acessos iniciais).
"""
import datetime
import json
import os
import sqlite3
import threading

from seguranca import gerar_hash, senha_provisoria, agora

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_DADOS = os.path.join(RAIZ, "dados")
ARQ_BANCO = os.path.join(PASTA_DADOS, "atendas_cs.db")
ARQ_SEED = os.path.join(PASTA_DADOS, "seed", "dados.json")
ARQ_USUARIOS = os.path.join(PASTA_DADOS, "seed", "usuarios.json")
ARQ_SENHAS = os.path.join(PASTA_DADOS, "senhas_iniciais.txt")

_trava = threading.Lock()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nome TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  senha_hash TEXT NOT NULL,
  sal TEXT NOT NULL,
  perfil TEXT NOT NULL CHECK (perfil IN ('gestao', 'cs')),
  cs_nome TEXT,
  regional TEXT,
  ativo INTEGER NOT NULL DEFAULT 1,
  trocar_senha INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessoes (
  token TEXT PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  expira INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS franquias (
  nome TEXT PRIMARY KEY,
  regional TEXT NOT NULL,
  cs TEXT NOT NULL,
  cidade TEXT,
  equipe TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS registros (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fonte TEXT, reg TEXT, cs TEXT, f TEXT, fraw TEXT,
  d TEXT, sem TEXT, canal TEXT, cat TEXT, st TEXT,
  nota REAL, temas TEXT NOT NULL DEFAULT '[]', txt TEXT, contato TEXT,
  reuniao INTEGER NOT NULL DEFAULT 0, retorno INTEGER,
  agendado TEXT, onb INTEGER NOT NULL DEFAULT 0,
  link TEXT, proxima TEXT, proxima_data TEXT,
  criado_por INTEGER, criado_em TEXT
);
CREATE INDEX IF NOT EXISTS idx_registros_f ON registros(f);
CREATE INDEX IF NOT EXISTS idx_registros_reg ON registros(reg);
CREATE TABLE IF NOT EXISTS upsell (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  f TEXT NOT NULL, reg TEXT, cs TEXT, etapa TEXT NOT NULL,
  produto TEXT, fonte TEXT, criado_por INTEGER, atualizado_em TEXT
);
CREATE TABLE IF NOT EXISTS pilotos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  projeto TEXT NOT NULL, f TEXT NOT NULL, reg TEXT, status TEXT, inicio TEXT, obs TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tipo TEXT, f TEXT, reg TEXT, txt TEXT
);
CREATE TABLE IF NOT EXISTS comentarios (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reg TEXT NOT NULL, cs TEXT, sem TEXT NOT NULL,
  destaques TEXT, riscos TEXT, proximos TEXT,
  atualizado_por INTEGER, atualizado_em TEXT,
  UNIQUE (reg, sem)
);
CREATE TABLE IF NOT EXISTS config (
  chave TEXT PRIMARY KEY,
  valor TEXT
);
"""


def agora_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def conectar():
    con = sqlite3.connect(ARQ_BANCO, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def semana_iso(data_iso):
    try:
        d = datetime.date.fromisoformat((data_iso or "")[:10])
    except ValueError:
        return ""
    ano, semana, _ = d.isocalendar()
    return "%d-W%02d" % (ano, semana)


def preparar():
    """Cria o banco e carrega os dados iniciais, se ainda não existir.
    Retorna as linhas de senhas provisórias geradas (lista vazia se o banco já existia)."""
    os.makedirs(PASTA_DADOS, exist_ok=True)
    novo = not os.path.exists(ARQ_BANCO)
    con = conectar()
    con.executescript(ESQUEMA)
    linhas = []
    if novo:
        with open(ARQ_SEED, encoding="utf-8") as f:
            seed = json.load(f)
        with open(ARQ_USUARIOS, encoding="utf-8") as f:
            usuarios = json.load(f)
        carregar_seed(con, seed)
        for u in usuarios:
            senha = senha_provisoria()
            h, sal = gerar_hash(senha)
            con.execute(
                "INSERT INTO usuarios (nome, email, senha_hash, sal, perfil, cs_nome, regional, ativo, trocar_senha, criado_em)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?)",
                (u["nome"], u["email"].lower(), h, sal, u["perfil"], u.get("cs_nome"), u.get("regional"), agora_iso()),
            )
            linhas.append("%-45s %s" % (u["email"].lower(), senha))
        con.commit()
        with open(ARQ_SENHAS, "w", encoding="utf-8") as f:
            f.write("Senhas provisórias geradas na criação do banco.\n")
            f.write("Cada pessoa troca a senha em Minha conta no primeiro acesso.\n")
            f.write("Apague este arquivo depois de repassar as senhas.\n\n")
            f.write("\n".join(linhas) + "\n")
    con.close()
    return linhas


def carregar_seed(con, seed):
    for fr in seed["franquias"]:
        con.execute(
            "INSERT OR REPLACE INTO franquias (nome, regional, cs, cidade, equipe) VALUES (?, ?, ?, ?, ?)",
            (fr["f"], fr["reg"], fr["cs"], fr.get("cidade"), json.dumps(fr.get("equipe") or [], ensure_ascii=False)),
        )
    for r in seed["registros"]:
        con.execute(
            "INSERT INTO registros (fonte, reg, cs, f, fraw, d, sem, canal, cat, st, nota, temas, txt, contato,"
            " reuniao, retorno, agendado, onb, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
            (
                r.get("fonte"), r.get("reg"), r.get("cs"), r.get("f"), r.get("fraw"), r.get("d"), r.get("sem"),
                r.get("canal"), r.get("cat"), r.get("st"), r.get("nota"),
                json.dumps(r.get("temas") or [], ensure_ascii=False), r.get("txt"), r.get("contato"),
                1 if r.get("reuniao") else 0,
                None if r.get("retorno") is None else (1 if r.get("retorno") else 0),
                r.get("agendado"), "importado dos relatórios",
            ),
        )
    for u in seed["upsell"]:
        if u.get("f"):
            con.execute(
                "INSERT INTO upsell (f, reg, cs, etapa, produto, fonte, atualizado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (u["f"], u.get("reg"), u.get("cs"), u["etapa"], u.get("produto"), u.get("fonte"), "importado dos relatórios"),
            )
    for projeto, itens in seed["pilotos"].items():
        for p in itens:
            if p.get("f"):
                con.execute(
                    "INSERT INTO pilotos (projeto, f, reg, status, inicio, obs) VALUES (?, ?, ?, ?, ?, ?)",
                    (projeto, p["f"], p.get("reg"), p.get("status"), p.get("inicio"), p.get("obs")),
                )
    for fb in seed["feedback"]:
        con.execute("INSERT INTO feedback (tipo, f, reg, txt) VALUES (?, ?, ?, ?)", (fb.get("tipo"), fb.get("f"), fb.get("reg"), fb.get("txt")))
    for c in seed["comentarios"]:
        con.execute(
            "INSERT OR REPLACE INTO comentarios (reg, cs, sem, destaques, riscos, proximos, atualizado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (c["reg"], c.get("cs"), c["sem"], c.get("destaques"), c.get("riscos"), c.get("proximos"), "importado dos relatórios"),
        )
    con.execute("INSERT OR REPLACE INTO config (chave, valor) VALUES ('cobertura', ?)",
                (json.dumps(seed.get("cobertura") or {}, ensure_ascii=False),))


# ---------------------------------------------------------------- leitura

def escopo(usuario):
    """Regional que o usuário pode ver (None = todas). A regra vale no servidor:
    uma CS nunca recebe dados de outra regional, mesmo chamando a API direto."""
    return None if usuario["perfil"] == "gestao" else usuario["regional"]


def dados_para(con, usuario):
    reg = escopo(usuario)
    filtro, args = ("WHERE reg = ?", (reg,)) if reg else ("", ())
    franquias = []
    q = "SELECT * FROM franquias" + (" WHERE regional = ?" if reg else "") + " ORDER BY nome"
    for r in con.execute(q, (reg,) if reg else ()):
        franquias.append({"f": r["nome"], "reg": r["regional"], "cs": r["cs"], "cidade": r["cidade"],
                          "equipe": json.loads(r["equipe"] or "[]")})
    registros = []
    for r in con.execute("SELECT * FROM registros %s ORDER BY d DESC, id DESC" % filtro, args):
        registros.append({
            "id": r["id"], "fonte": r["fonte"], "reg": r["reg"], "cs": r["cs"], "f": r["f"], "fraw": r["fraw"],
            "d": r["d"] or "", "sem": r["sem"] or semana_iso(r["d"]), "canal": r["canal"] or "", "cat": r["cat"] or "",
            "st": r["st"] or "", "nota": r["nota"], "temas": json.loads(r["temas"] or "[]"), "txt": r["txt"] or "",
            "contato": r["contato"] or "", "reuniao": bool(r["reuniao"]),
            "retorno": None if r["retorno"] is None else bool(r["retorno"]),
            "agendado": r["agendado"] or "", "onb": bool(r["onb"]), "link": r["link"] or "",
            "proxima": r["proxima"] or "", "proximaData": r["proxima_data"] or "",
        })
    upsell = [dict(r) for r in con.execute("SELECT id, f, reg, cs, etapa, produto, fonte FROM upsell %s ORDER BY id" % filtro, args)]
    pilotos = {"Minha Atendas": [], "POC RCS": []}
    for r in con.execute("SELECT * FROM pilotos %s ORDER BY id" % filtro, args):
        pilotos.setdefault(r["projeto"], []).append({"f": r["f"], "reg": r["reg"], "status": r["status"],
                                                      "inicio": r["inicio"] or "", "obs": r["obs"] or ""})
    feedback = [dict(r) for r in con.execute("SELECT tipo, f, reg, txt FROM feedback %s ORDER BY id" % filtro, args)]
    comentarios = [dict(r) for r in con.execute(
        "SELECT reg, cs, sem, destaques, riscos, proximos FROM comentarios %s ORDER BY sem" % filtro, args)]
    row = con.execute("SELECT valor FROM config WHERE chave = 'cobertura'").fetchone()
    cobertura = json.loads(row["valor"]) if row else {}
    if reg:
        cobertura = {reg: cobertura.get(reg, "")}
    return {
        "geradoEm": agora_iso(), "franquias": franquias, "registros": registros, "upsell": upsell,
        "pilotos": pilotos, "feedback": feedback, "comentarios": comentarios, "cobertura": cobertura,
    }


def franquia(con, nome):
    return con.execute("SELECT * FROM franquias WHERE nome = ?", (nome,)).fetchone()


def pode_ver_franquia(usuario, fr):
    return fr is not None and (usuario["perfil"] == "gestao" or fr["regional"] == usuario["regional"])


def nota_no_mes(con, nome_franquia, data_iso):
    """True se a franquia já tem nota registrada no mês da data informada."""
    row = con.execute("SELECT 1 FROM registros WHERE f = ? AND substr(d, 1, 7) = ? AND nota IS NOT NULL LIMIT 1",
                      (nome_franquia, (data_iso or "")[:7])).fetchone()
    return row is not None


# ---------------------------------------------------------------- escrita

def inserir_registro(con, usuario, fr, dados):
    with _trava:
        cur = con.execute(
            "INSERT INTO registros (fonte, reg, cs, f, fraw, d, sem, canal, cat, st, nota, temas, txt, contato, reuniao,"
            " retorno, agendado, onb, link, proxima, proxima_data, criado_por, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "Portal", fr["regional"], usuario["cs_nome"] or usuario["nome"], fr["nome"], fr["nome"],
                dados["d"], semana_iso(dados["d"]), dados["canal"], dados["cat"], dados["st"], dados["nota"],
                json.dumps(dados["temas"], ensure_ascii=False), dados["txt"], dados["contato"],
                1 if dados["reuniao"] else 0, dados["retorno"], None, 1 if dados["onb"] else 0,
                dados["link"], dados["proxima"], dados["proxima_data"], usuario["id"], agora_iso(),
            ),
        )
        con.commit()
        return cur.lastrowid


def inserir_upsell(con, usuario, fr, etapa, produto):
    with _trava:
        cur = con.execute(
            "INSERT INTO upsell (f, reg, cs, etapa, produto, fonte, criado_por, atualizado_em) VALUES (?, ?, ?, ?, ?, 'Portal', ?, ?)",
            (fr["nome"], fr["regional"], usuario["cs_nome"] or usuario["nome"], etapa, produto, usuario["id"], agora_iso()),
        )
        con.commit()
        return cur.lastrowid


def oportunidade(con, oid):
    return con.execute("SELECT * FROM upsell WHERE id = ?", (oid,)).fetchone()


def mudar_etapa(con, oid, etapa):
    with _trava:
        con.execute("UPDATE upsell SET etapa = ?, atualizado_em = ? WHERE id = ?", (etapa, agora_iso(), oid))
        con.commit()


def salvar_comentario(con, usuario, reg, sem, destaques, riscos, proximos):
    with _trava:
        con.execute(
            "INSERT INTO comentarios (reg, cs, sem, destaques, riscos, proximos, atualizado_por, atualizado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(reg, sem) DO UPDATE SET destaques = excluded.destaques, riscos = excluded.riscos,"
            " proximos = excluded.proximos, atualizado_por = excluded.atualizado_por, atualizado_em = excluded.atualizado_em",
            (reg, usuario["cs_nome"] or usuario["nome"], sem, destaques, riscos, proximos, usuario["id"], agora_iso()),
        )
        con.commit()


# ---------------------------------------------------------------- usuários e sessões

def usuario_por_email(con, email):
    return con.execute("SELECT * FROM usuarios WHERE email = ?", ((email or "").strip().lower(),)).fetchone()


def usuario_por_id(con, uid):
    return con.execute("SELECT * FROM usuarios WHERE id = ?", (uid,)).fetchone()


def criar_sessao(con, usuario_id, token, validade):
    with _trava:
        con.execute("DELETE FROM sessoes WHERE expira < ?", (agora(),))
        con.execute("INSERT INTO sessoes (token, usuario_id, expira) VALUES (?, ?, ?)", (token, usuario_id, agora() + validade))
        con.commit()


def usuario_da_sessao(con, token):
    if not token:
        return None
    return con.execute(
        "SELECT u.* FROM sessoes s JOIN usuarios u ON u.id = s.usuario_id WHERE s.token = ? AND s.expira > ? AND u.ativo = 1",
        (token, agora()),
    ).fetchone()


def encerrar_sessao(con, token):
    with _trava:
        con.execute("DELETE FROM sessoes WHERE token = ?", (token,))
        con.commit()


def encerrar_sessoes_do_usuario(con, uid, exceto=None):
    with _trava:
        if exceto:
            con.execute("DELETE FROM sessoes WHERE usuario_id = ? AND token != ?", (uid, exceto))
        else:
            con.execute("DELETE FROM sessoes WHERE usuario_id = ?", (uid,))
        con.commit()


def listar_usuarios(con):
    return [
        {"id": r["id"], "nome": r["nome"], "email": r["email"], "perfil": r["perfil"], "cs": r["cs_nome"],
         "regional": r["regional"], "ativo": bool(r["ativo"]), "trocarSenha": bool(r["trocar_senha"]),
         "criadoEm": r["criado_em"]}
        for r in con.execute("SELECT * FROM usuarios ORDER BY perfil DESC, nome")
    ]


def criar_usuario(con, nome, email, perfil, cs_nome, regional, senha):
    h, sal = gerar_hash(senha)
    with _trava:
        cur = con.execute(
            "INSERT INTO usuarios (nome, email, senha_hash, sal, perfil, cs_nome, regional, ativo, trocar_senha, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?)",
            (nome, email.lower(), h, sal, perfil, cs_nome, regional, agora_iso()),
        )
        con.commit()
        return cur.lastrowid


def definir_senha(con, uid, senha, trocar):
    h, sal = gerar_hash(senha)
    with _trava:
        con.execute("UPDATE usuarios SET senha_hash = ?, sal = ?, trocar_senha = ? WHERE id = ?", (h, sal, 1 if trocar else 0, uid))
        con.commit()


def definir_ativo(con, uid, ativo):
    with _trava:
        con.execute("UPDATE usuarios SET ativo = ? WHERE id = ?", (1 if ativo else 0, uid))
        con.commit()
    if not ativo:
        encerrar_sessoes_do_usuario(con, uid)


def regional_da_cs(con, cs_nome):
    row = con.execute("SELECT regional FROM franquias WHERE cs = ? LIMIT 1", (cs_nome,)).fetchone()
    return row["regional"] if row else None


def exportar(con):
    """Cópia completa do banco em JSON (sem senhas), usada pelo backup."""
    out = {}
    for t in ("franquias", "registros", "upsell", "pilotos", "feedback", "comentarios", "config"):
        out[t] = [dict(r) for r in con.execute("SELECT * FROM %s" % t)]
    out["usuarios"] = listar_usuarios(con)
    return out
