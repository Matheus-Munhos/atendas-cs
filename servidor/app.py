"""Servidor local do portal Atendas CS.

Só usa a biblioteca padrão do Python (3.8 ou mais novo): não precisa instalar nada.

    python servidor/app.py                 # abre em http://127.0.0.1:8080
    python servidor/app.py --porta 9000
    python servidor/app.py --rede          # libera para outros computadores da rede

Rotas da API (todas em JSON):
    POST  /api/login                      entrar com e-mail e senha
    POST  /api/logout                     sair
    GET   /api/me                         quem está logado
    GET   /api/dados                      dados que o perfil pode ver (CS: só a própria regional)
    POST  /api/registros                  registrar atendimento
    POST  /api/upsell                     nova oportunidade
    PATCH /api/upsell/<id>                mudar a etapa da oportunidade
    POST  /api/comentarios                comentários da semana para a diretoria
    POST  /api/conta/senha                trocar a própria senha
    GET   /api/usuarios                   (gestão) listar acessos
    POST  /api/usuarios                   (gestão) criar acesso
    PATCH /api/usuarios/<id>              (gestão) ativar ou desativar acesso
    POST  /api/usuarios/<id>/senha        (gestão) gerar nova senha provisória
    GET   /api/backup                     (gestão) cópia do banco em JSON
"""
import argparse
import datetime
import json
import mimetypes
import os
import re
import sys
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco  # noqa: E402
import seguranca  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(RAIZ, "public")
COOKIE = "atendas_sessao"

CANAIS = ["Reunião gravada", "Reunião sem gravação", "Ligação", "WhatsApp", "E-mail", "Visita"]
DESFECHOS_REUNIAO = ["Realizada", "Não compareceu", "Reagendada"]
DESFECHOS_CONTATO = ["Com retorno", "Sem retorno"]
STATUS = ["Resolvido", "Em andamento", "Pendente", "Escalado", "Aguardando retorno"]
ASSUNTOS = ["Acompanhamento e feedback", "Onboarding e treinamento", "Upsell e novos produtos", "Suporte técnico",
            "Apresentação", "Cobrança e financeiro", "Retenção e cancelamento", "Outro"]
TEMAS = ["KYC", "Distribuição de mensagens", "Mensagens de outras unidades", "Acessos e credenciais",
         "Custos, faturas e relatórios", "Lentidão ou instabilidade", "Suporte e chamados", "Janelas e conversas paradas",
         "Telefonia e discadora", "Interesse em API ou discadora", "Treinamento da equipe"]
MOTIVOS_NOTA_BAIXA = ["Demora do suporte", "Problema não resolvido", "Instabilidade da plataforma", "KYC",
                      "Custos e cobrança", "Falta de treinamento", "Mensagens e distribuição", "Outro motivo"]
ETAPAS = ["Nova oportunidade", "Reunião", "Negociação", "Contratação", "Declinada"]
CS_NOMES = ["Giovanna", "Camila", "Rafaela", "Jéssica", "Maria Eduarda"]

_tentativas = {}
_trava_tentativas = threading.Lock()
LIMITE_TENTATIVAS = 5
JANELA_BLOQUEIO = 15 * 60


class ErroApi(Exception):
    def __init__(self, status, mensagem):
        super().__init__(mensagem)
        self.status = status
        self.mensagem = mensagem


def _bloqueado(chave):
    with _trava_tentativas:
        lista = [t for t in _tentativas.get(chave, []) if t > time.time() - JANELA_BLOQUEIO]
        _tentativas[chave] = lista
        return len(lista) >= LIMITE_TENTATIVAS


def _falhou(chave):
    with _trava_tentativas:
        _tentativas.setdefault(chave, []).append(time.time())


def _limpar(chave):
    with _trava_tentativas:
        _tentativas.pop(chave, None)


def _data_valida(texto, campo):
    try:
        d = datetime.date.fromisoformat(texto or "")
    except ValueError:
        raise ErroApi(400, "Informe uma data válida em %s." % campo)
    if d > datetime.date.today() + datetime.timedelta(days=1):
        raise ErroApi(400, "A data do atendimento não pode ser no futuro.")
    if d.year < 2025:
        raise ErroApi(400, "Confira a data do atendimento.")
    return d.isoformat()


def _me(usuario):
    return {"id": usuario["id"], "nome": usuario["nome"], "email": usuario["email"], "perfil": usuario["perfil"],
            "cs": usuario["cs_nome"], "regional": usuario["regional"], "trocarSenha": bool(usuario["trocar_senha"])}


class Portal(BaseHTTPRequestHandler):
    server_version = "AtendasCS/1.0"
    con = None

    # ------------------------------------------------------------ utilidades
    def log_message(self, fmt, *args):
        sys.stdout.write("[%s] %s %s\n" % (datetime.datetime.now().strftime("%H:%M:%S"), self.address_string(), fmt % args))

    def _cabecalhos_seguranca(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' data: https://fonts.gstatic.com; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )

    def _json(self, status, corpo, extra_headers=None):
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or []):
            self.send_header(k, v)
        self._cabecalhos_seguranca()
        self.end_headers()
        self.wfile.write(dados)

    def _corpo(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho > 1_000_000:
            raise ErroApi(413, "Envio grande demais.")
        if tamanho == 0:
            return {}
        try:
            return json.loads(self.rfile.read(tamanho).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ErroApi(400, "Envio inválido.")

    def _token(self):
        c = cookies.SimpleCookie(self.headers.get("Cookie") or "")
        return c[COOKIE].value if COOKIE in c else ""

    def _usuario(self, obrigatorio=True):
        u = banco.usuario_da_sessao(self.con, self._token())
        if obrigatorio and not u:
            raise ErroApi(401, "Sua sessão terminou. Entre de novo.")
        return u

    def _gestao(self):
        u = self._usuario()
        if u["perfil"] != "gestao":
            raise ErroApi(403, "Só a gestão pode fazer isso.")
        return u

    def _checar_origem(self):
        # Proteção contra requisições de outros sites: o portal sempre envia este cabeçalho,
        # e o cookie de sessão é SameSite=Strict.
        if self.headers.get("X-Atendas") != "1":
            raise ErroApi(403, "Requisição recusada.")

    # ------------------------------------------------------------ roteamento
    def do_GET(self):
        self._despachar("GET")

    def do_POST(self):
        self._despachar("POST")

    def do_PATCH(self):
        self._despachar("PATCH")

    def _despachar(self, metodo):
        caminho = urlparse(self.path).path
        try:
            if caminho.startswith("/api/"):
                if metodo != "GET":
                    self._checar_origem()
                self._api(metodo, caminho)
            elif metodo == "GET":
                self._estatico(caminho)
            else:
                raise ErroApi(405, "Método não permitido.")
        except ErroApi as e:
            self._json(e.status, {"erro": e.mensagem})
        except Exception as e:  # noqa: BLE001
            self.log_error("Erro inesperado: %r", e)
            self._json(500, {"erro": "Erro inesperado no servidor. Tente de novo."})

    def _estatico(self, caminho):
        if caminho in ("", "/"):
            caminho = "/index.html"
        alvo = os.path.normpath(os.path.join(PUBLIC, caminho.lstrip("/")))
        if not alvo.startswith(PUBLIC + os.sep) or not os.path.isfile(alvo):
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self._cabecalhos_seguranca()
            self.end_headers()
            self.wfile.write("Página não encontrada.".encode("utf-8"))
            return
        tipo = mimetypes.guess_type(alvo)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo in ("application/javascript", "application/json"):
            tipo += "; charset=utf-8"
        with open(alvo, "rb") as f:
            dados = f.read()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-cache")
        self._cabecalhos_seguranca()
        self.end_headers()
        self.wfile.write(dados)

    def _api(self, metodo, caminho):
        rotas = [
            ("POST", r"/api/login$", self.api_login),
            ("POST", r"/api/logout$", self.api_logout),
            ("GET", r"/api/me$", self.api_me),
            ("GET", r"/api/dados$", self.api_dados),
            ("POST", r"/api/registros$", self.api_registro),
            ("POST", r"/api/upsell$", self.api_upsell_novo),
            ("PATCH", r"/api/upsell/(\d+)$", self.api_upsell_etapa),
            ("POST", r"/api/comentarios$", self.api_comentario),
            ("POST", r"/api/conta/senha$", self.api_trocar_senha),
            ("GET", r"/api/usuarios$", self.api_usuarios),
            ("POST", r"/api/usuarios$", self.api_usuario_novo),
            ("PATCH", r"/api/usuarios/(\d+)$", self.api_usuario_ativo),
            ("POST", r"/api/usuarios/(\d+)/senha$", self.api_usuario_senha),
            ("GET", r"/api/backup$", self.api_backup),
            ("GET", r"/api/listas$", self.api_listas),
        ]
        for m, padrao, func in rotas:
            achou = re.match(padrao, caminho)
            if achou and m == metodo:
                return func(*achou.groups())
        raise ErroApi(404, "Rota não encontrada.")

    # ------------------------------------------------------------ acesso
    def api_login(self):
        corpo = self._corpo()
        email = (corpo.get("email") or "").strip().lower()
        senha = corpo.get("senha") or ""
        chave = "%s|%s" % (self.client_address[0], email)
        if _bloqueado(chave):
            raise ErroApi(429, "Muitas tentativas. Espere 15 minutos e tente de novo.")
        u = banco.usuario_por_email(self.con, email)
        if not u or not seguranca.conferir_senha(senha, u["senha_hash"], u["sal"]):
            _falhou(chave)
            raise ErroApi(401, "E-mail ou senha incorretos.")
        if not u["ativo"]:
            raise ErroApi(403, "Seu acesso ainda não foi liberado. Fale com a gestão de CS.")
        _limpar(chave)
        token = seguranca.novo_token()
        validade = seguranca.VALIDADE_SESSAO * (14 if corpo.get("permanecer") else 1)
        banco.criar_sessao(self.con, u["id"], token, validade)
        c = "%s=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d" % (COOKIE, token, validade)
        self._json(200, {"usuario": _me(u)}, [("Set-Cookie", c)])

    def api_logout(self):
        token = self._token()
        if token:
            banco.encerrar_sessao(self.con, token)
        self._json(200, {"ok": True}, [("Set-Cookie", "%s=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0" % COOKIE)])

    def api_me(self):
        self._json(200, {"usuario": _me(self._usuario())})

    def api_listas(self):
        self._usuario()
        self._json(200, {"canais": CANAIS, "desfechosReuniao": DESFECHOS_REUNIAO, "desfechosContato": DESFECHOS_CONTATO,
                         "status": STATUS, "assuntos": ASSUNTOS, "temas": TEMAS, "motivosNotaBaixa": MOTIVOS_NOTA_BAIXA,
                         "etapas": ETAPAS, "cs": CS_NOMES})

    def api_dados(self):
        u = self._usuario()
        self._json(200, banco.dados_para(self.con, u))

    # ------------------------------------------------------------ registros
    def api_registro(self):
        u = self._usuario()
        c = self._corpo()
        fr = banco.franquia(self.con, (c.get("franquia") or "").strip())
        if not banco.pode_ver_franquia(u, fr):
            raise ErroApi(400, "Escolha uma franquia da sua carteira.")
        d = _data_valida(c.get("data"), "Data do atendimento")
        canal = c.get("canal")
        if canal not in CANAIS:
            raise ErroApi(400, "Escolha o tipo de contato.")
        desfecho = c.get("desfecho")
        gravada = canal == "Reunião gravada"
        validos = DESFECHOS_REUNIAO if canal.startswith("Reunião") else DESFECHOS_CONTATO
        if desfecho not in validos:
            raise ErroApi(400, "Escolha o desfecho do contato.")
        assunto = c.get("assunto")
        if assunto not in ASSUNTOS:
            raise ErroApi(400, "Escolha o assunto.")
        temas = [t for t in (c.get("temas") or []) if t in TEMAS]
        resumo = (c.get("resumo") or "").strip()
        if len(resumo) < 10:
            raise ErroApi(400, "Escreva um resumo do atendimento (pelo menos 10 caracteres).")
        link = (c.get("link") or "").strip()
        realizada = gravada and desfecho == "Realizada"
        if realizada and not re.match(r"^https?://\S+$", link):
            raise ErroApi(400, "Cole o link da gravação no Read AI. Sem ele, a reunião não conta como contato realizado.")
        nota = c.get("nota")
        if nota in ("", None):
            nota = None
        else:
            try:
                nota = float(str(nota).replace(",", "."))
            except ValueError:
                raise ErroApi(400, "A nota precisa ser um número de 0 a 10.")
            if not 0 <= nota <= 10:
                raise ErroApi(400, "A nota precisa ser de 0 a 10.")
        if realizada and nota is None and not banco.nota_no_mes(self.con, fr["nome"], d):
            raise ErroApi(400, "É a primeira reunião gravada do mês com esta franquia: a nota geral é obrigatória.")
        motivo_nota = c.get("motivoNota")
        if nota is not None and nota < 5:
            if motivo_nota not in MOTIVOS_NOTA_BAIXA:
                raise ErroApi(400, "Para nota abaixo de 5, escolha o motivo.")
        status = c.get("status")
        if desfecho == "Não compareceu":
            status = "Não compareceu"
        elif desfecho == "Reagendada":
            status = "Reagendar"
        elif desfecho == "Sem retorno":
            status = "Sem retorno"
        elif status not in STATUS:
            raise ErroApi(400, "Escolha a situação do atendimento.")
        proxima = (c.get("proxima") or "").strip()
        proxima_data = c.get("proximaData") or ""
        if proxima_data:
            try:
                proxima_data = datetime.date.fromisoformat(proxima_data).isoformat()
            except ValueError:
                raise ErroApi(400, "Confira a data da próxima ação.")
        texto = resumo
        if nota is not None and nota < 5:
            texto += "\nMotivo da nota abaixo de 5: " + motivo_nota
            if motivo_nota == "Outro motivo" and (c.get("motivoNotaTexto") or "").strip():
                texto += " (" + c["motivoNotaTexto"].strip()[:200] + ")"
        if proxima:
            texto += "\nPróxima ação: " + proxima + (" (até " + proxima_data[8:10] + "/" + proxima_data[5:7] + ")" if proxima_data else "")
        registro = {
            "d": d, "canal": "Reunião" if canal.startswith("Reunião") else canal,
            "cat": assunto, "st": status, "nota": nota, "temas": temas, "txt": texto[:4000],
            "contato": (c.get("contato") or "").strip()[:200], "reuniao": realizada,
            "retorno": None if canal.startswith("Reunião") else (1 if desfecho == "Com retorno" else 0),
            "onb": bool(c.get("onboarding")) and realizada, "link": link[:500],
            "proxima": proxima[:300], "proxima_data": proxima_data,
        }
        rid = banco.inserir_registro(self.con, u, fr, registro)
        self._json(201, {"id": rid, "franquia": fr["nome"]})

    # ------------------------------------------------------------ upsell
    def api_upsell_novo(self):
        u = self._usuario()
        c = self._corpo()
        fr = banco.franquia(self.con, (c.get("franquia") or "").strip())
        if not banco.pode_ver_franquia(u, fr):
            raise ErroApi(400, "Escolha uma franquia da sua carteira.")
        etapa = c.get("etapa") or "Nova oportunidade"
        if etapa not in ETAPAS:
            raise ErroApi(400, "Etapa inválida.")
        produto = (c.get("produto") or "").strip()
        if len(produto) < 3:
            raise ErroApi(400, "Informe o produto ou serviço da oportunidade.")
        oid = banco.inserir_upsell(self.con, u, fr, etapa, produto[:300])
        self._json(201, {"id": oid})

    def api_upsell_etapa(self, oid):
        u = self._usuario()
        c = self._corpo()
        op = banco.oportunidade(self.con, int(oid))
        if not op or (u["perfil"] != "gestao" and op["reg"] != u["regional"]):
            raise ErroApi(404, "Oportunidade não encontrada.")
        etapa = c.get("etapa")
        if etapa not in ETAPAS:
            raise ErroApi(400, "Etapa inválida.")
        banco.mudar_etapa(self.con, int(oid), etapa)
        self._json(200, {"ok": True})

    # ------------------------------------------------------------ comentários da semana
    def api_comentario(self):
        u = self._usuario()
        c = self._corpo()
        reg = c.get("regional")
        if u["perfil"] != "gestao" and reg != u["regional"]:
            raise ErroApi(403, "Você só pode comentar a sua regional.")
        if not re.match(r"^\d{4}-W\d{2}$", c.get("semana") or ""):
            raise ErroApi(400, "Semana inválida.")
        campos = [(c.get(k) or "").strip()[:4000] for k in ("destaques", "riscos", "proximos")]
        banco.salvar_comentario(self.con, u, reg, c["semana"], *campos)
        self._json(200, {"ok": True})

    # ------------------------------------------------------------ conta
    def api_trocar_senha(self):
        u = self._usuario()
        c = self._corpo()
        if not seguranca.conferir_senha(c.get("atual") or "", u["senha_hash"], u["sal"]):
            raise ErroApi(400, "A senha atual não confere.")
        nova = c.get("nova") or ""
        erro = seguranca.validar_politica(nova, u["nome"], u["email"])
        if erro:
            raise ErroApi(400, erro)
        if nova == c.get("atual"):
            raise ErroApi(400, "A nova senha precisa ser diferente da atual.")
        banco.definir_senha(self.con, u["id"], nova, trocar=False)
        banco.encerrar_sessoes_do_usuario(self.con, u["id"], exceto=self._token())
        self._json(200, {"ok": True})

    # ------------------------------------------------------------ usuários (gestão)
    def api_usuarios(self):
        self._gestao()
        self._json(200, {"usuarios": banco.listar_usuarios(self.con)})

    def api_usuario_novo(self):
        self._gestao()
        c = self._corpo()
        nome = (c.get("nome") or "").strip()
        email = (c.get("email") or "").strip().lower()
        perfil = c.get("perfil")
        if len(nome) < 2:
            raise ErroApi(400, "Informe o nome.")
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            raise ErroApi(400, "Informe um e-mail válido.")
        if perfil not in ("gestao", "cs"):
            raise ErroApi(400, "Escolha o perfil.")
        if banco.usuario_por_email(self.con, email):
            raise ErroApi(400, "Já existe um acesso com esse e-mail.")
        cs_nome = regional = None
        if perfil == "cs":
            cs_nome = c.get("cs")
            if cs_nome not in CS_NOMES:
                raise ErroApi(400, "Escolha de qual carteira é a CS.")
            regional = banco.regional_da_cs(self.con, cs_nome)
        senha = seguranca.senha_provisoria()
        uid = banco.criar_usuario(self.con, nome, email, perfil, cs_nome, regional, senha)
        self._json(201, {"id": uid, "senhaProvisoria": senha})

    def api_usuario_ativo(self, uid):
        g = self._gestao()
        c = self._corpo()
        if int(uid) == g["id"] and not c.get("ativo"):
            raise ErroApi(400, "Você não pode desativar o seu próprio acesso.")
        if not banco.usuario_por_id(self.con, int(uid)):
            raise ErroApi(404, "Acesso não encontrado.")
        banco.definir_ativo(self.con, int(uid), bool(c.get("ativo")))
        self._json(200, {"ok": True})

    def api_usuario_senha(self, uid):
        self._gestao()
        if not banco.usuario_por_id(self.con, int(uid)):
            raise ErroApi(404, "Acesso não encontrado.")
        senha = seguranca.senha_provisoria()
        banco.definir_senha(self.con, int(uid), senha, trocar=True)
        banco.encerrar_sessoes_do_usuario(self.con, int(uid))
        self._json(200, {"senhaProvisoria": senha})

    def api_backup(self):
        self._gestao()
        nome = "backup-atendas-cs-%s.json" % datetime.date.today().isoformat()
        self._json(200, banco.exportar(self.con), [("Content-Disposition", 'attachment; filename="%s"' % nome)])


def main():
    p = argparse.ArgumentParser(description="Servidor local do portal Atendas CS")
    p.add_argument("--porta", type=int, default=8080)
    p.add_argument("--rede", action="store_true", help="aceita acessos de outros computadores da rede local")
    a = p.parse_args()
    senhas = banco.preparar()
    Portal.con = banco.conectar()
    host = "0.0.0.0" if a.rede else "127.0.0.1"
    srv = ThreadingHTTPServer((host, a.porta), Portal)
    print("=" * 66)
    print(" Portal Atendas CS rodando em http://127.0.0.1:%d" % a.porta)
    if a.rede:
        print(" Liberado na rede local: outros computadores usam o IP desta máquina.")
    if senhas:
        print("\n Banco criado agora. Senhas provisórias (também em dados/senhas_iniciais.txt):\n")
        for linha in senhas:
            print("   " + linha)
    print("\n Para parar, feche esta janela ou aperte Ctrl+C.")
    print("=" * 66)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")


if __name__ == "__main__":
    main()
