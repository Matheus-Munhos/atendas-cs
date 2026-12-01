# Portal Atendas CS

Portal do time de Customer Success da Atendas para acompanhar a carteira de franquias da rede Cartão de TODOS: atendimentos, saúde da base, alertas, notas, upsell, onboarding mensal, pilotos e o resumo semanal para a diretoria.

Esta versão roda **no computador**, com servidor e banco de dados próprios. Só precisa do **Python 3.8 ou mais novo**; nenhuma biblioteca extra é instalada.

## Como iniciar

**Windows:** dê dois cliques em `iniciar.bat`.
**macOS ou Linux:** rode `./iniciar.sh` no terminal.

Ou, em qualquer sistema:

```
python servidor/app.py
```

O portal abre em http://127.0.0.1:8080. Para usar outra porta: `python servidor/app.py --porta 9000`.

### Primeiro acesso

Na primeira vez, o servidor cria o banco (`dados/atendas_cs.db`), carrega os dados iniciais e gera uma **senha provisória para cada acesso**. As senhas aparecem na janela do servidor e ficam em `dados/senhas_iniciais.txt`. Repasse cada senha à pessoa e **apague esse arquivo** depois.

Acessos criados (edite `dados/seed/usuarios.json` antes da primeira execução se algum e-mail estiver diferente):

| E-mail | Perfil | O que vê |
|---|---|---|
| amandas@atendas.com.br | Gestão | Todas as regionais e as telas de gestão |
| giovanna.boraczynski@atendas.com.br | CS | SP Minas |
| camila.rodrigues@atendas.com.br | CS | SP Interior |
| rafaela@atendas.com.br | CS | Centro Sul |
| jessica.gianini@atendas.com.br | CS | Costa Leste |
| mariaeduarda@atendas.com.br | CS | Equatorial |

Os e-mails da Camila, da Rafaela e da Maria Eduarda são suposições: confira. No primeiro acesso, o portal pede para trocar a senha (em Minha conta). A gestão cria, desativa e gera nova senha para os acessos em **Configurações**.

### Usar em mais de um computador

```
python servidor/app.py --rede
```

O portal fica disponível na rede local, pelo IP do computador que roda o servidor (ex.: http://192.168.0.10:8080). Use só em rede interna da Atendas: nesse modo a conexão não é criptografada (sem HTTPS). Para uso fora da empresa, publique em um servidor com HTTPS (veja "Próximos passos").

## O que funciona

- **Login** com e-mail e senha, sessão de 12 horas (ou 14 dias com "Permanecer conectado"), bloqueio de 15 minutos depois de 5 tentativas erradas.
- **Permissões no servidor:** a CS só recebe os dados da própria regional, mesmo chamando a API direto; as telas de gestão não abrem para a CS.
- **Registrar atendimento:** grava no banco e atualiza na hora a ficha da franquia, a saúde, os alertas, as notas e as metas. Regras aplicadas:
  - reunião gravada realizada exige o link do Read AI (só ela conta como contato realizado);
  - na primeira reunião gravada do mês com a franquia, a nota geral é obrigatória;
  - nota abaixo de 5 exige o motivo;
  - "Onboarding conferido" conta no Onboarding mensal.
- **Upsell:** criar oportunidade, mover de etapa, declinar e reabrir.
- **Resumo da semana:** editar destaques, riscos e próximos passos de cada semana.
- **Configurações (gestão):** criar acessos, ativar e desativar, gerar nova senha provisória, baixar backup em JSON.
- **Minha conta:** trocar a senha, com a política da plataforma (8 caracteres, não só números, diferente de senhas comuns e sem o nome).
- **Filtros de mês e regional** lembrados entre as telas; os meses se criam sozinhos conforme o tempo passa.

## Dados iniciais

`dados/seed/dados.json` foi montado a partir dos relatórios das CSs até 30/11/2026:

| Regional | CS | Fonte | Período |
|---|---|---|---|
| SP Minas | Giovanna | Relatório semanal (artifact) | 21/09 a 25/11 |
| SP Interior | Camila | Painel de novembro e relatório da semana 48 | 01/11 a 30/11 |
| Centro Sul | Milena, depois Rafaela | Relatório da Milena e apoio da Camila | 21/09 a 26/10, mais 23 e 25/11 |
| Costa Leste | Jéssica | Relatório semanal (artifact) | 21/09 a 27/11 |
| Equatorial | Maria Eduarda | Arquivo do relatório semanal | 05/10 a 13/11 |

Base: 420 franquias e as equipes da planilha de cadastro (nomes e funções, sem telefones e e-mails). São cerca de 690 atendimentos, 70 oportunidades, 19 franquias em pilotos e 50 elogios e sugestões.

Telas ainda sem fonte de dados mostram o que vão exibir e de onde virá o dado: Aderência aos produtos, Inadimplência, Cancelamentos e retenção, Comunicação, Agenda das franqueadoras, King Post, Atendas Vision, Biblioteca, Central de aprovações e Registrar dados do projeto. Receita, inadimplência e retenção dependem do Financeiro (Omie).

> Os dados incluem nomes de pessoas das franquias e o conteúdo dos atendimentos. Use e compartilhe só dentro da Atendas.

## Backup e manutenção

- **Backup do banco:** `python ferramentas/backup.py` (cria uma cópia em `dados/backups/`, funciona com o servidor ligado). A gestão também baixa um backup em JSON em Configurações.
- **Esqueceu a senha da gestão:** `python ferramentas/redefinir_senha.py amandas@atendas.com.br` gera uma nova senha provisória.
- **Recomeçar do zero com novos dados iniciais:** pare o servidor, faça backup, apague `dados/atendas_cs.db` (e os arquivos `-wal` e `-shm`), atualize `dados/seed/` e inicie de novo. Isso apaga tudo o que foi registrado pelo portal.

## Estrutura das pastas

```
atendas-cs/
├── iniciar.bat            Inicia no Windows
├── iniciar.sh             Inicia no macOS e Linux
├── README.md
├── servidor/
│   ├── app.py             Servidor HTTP e rotas da API
│   ├── banco.py           Banco SQLite: esquema, carga inicial, consultas
│   └── seguranca.py       Senhas (PBKDF2), sessões e política de senha
├── public/
│   ├── index.html         Portal: menu, telas e o motor que desenha as telas
│   ├── login.html         Tela de entrada
│   └── js/
│       ├── lib.js         Cálculos: saúde, alertas, filtros de mês e regional
│       └── app.js         Inicialização: sessão, dados do perfil, menu
├── dados/
│   ├── seed/dados.json    Dados iniciais (franquias e relatórios das CSs)
│   ├── seed/usuarios.json Acessos iniciais
│   └── atendas_cs.db      Banco (criado na primeira execução)
└── ferramentas/
    ├── backup.py          Cópia de segurança do banco
    └── redefinir_senha.py Nova senha provisória por linha de comando
```

## API

Todas as rotas usam JSON. As de escrita exigem o cabeçalho `X-Atendas: 1` e o cookie de sessão (`HttpOnly`, `SameSite=Strict`).

| Método | Rota | Quem | O que faz |
|---|---|---|---|
| POST | /api/login | Todos | Entra com `email`, `senha`, `permanecer` |
| POST | /api/logout | Logado | Sai |
| GET | /api/me | Logado | Dados do acesso |
| GET | /api/listas | Logado | Listas do registro (canais, assuntos, temas, motivos, etapas) |
| GET | /api/dados | Logado | Franquias, atendimentos, upsell, pilotos, comentários (CS: só a regional dela) |
| POST | /api/registros | Logado | Registra atendimento |
| POST | /api/upsell | Logado | Nova oportunidade |
| PATCH | /api/upsell/{id} | Logado | Muda a etapa |
| POST | /api/comentarios | Logado | Comentários da semana |
| POST | /api/conta/senha | Logado | Troca a própria senha |
| GET, POST | /api/usuarios | Gestão | Lista e cria acessos |
| PATCH | /api/usuarios/{id} | Gestão | Ativa ou desativa |
| POST | /api/usuarios/{id}/senha | Gestão | Nova senha provisória |
| GET | /api/backup | Gestão | Banco em JSON |

## Próximos passos

1. **Publicar com HTTPS** (servidor da empresa ou nuvem) para uso fora da rede interna.
2. **Login com Google Workspace** (@atendas.com.br): exige criar o app "interno" no Google Cloud pela TI; o botão já aparece desativado na tela de entrada.
3. **Integrações:** Read AI (reuniões e gravações), Yungas (chamados), Financeiro/Omie (MRR, boletos, cancelamentos), Operações (uso da plataforma), API Oficial (envios e leituras).
4. **Telas que faltam ligar a dados:** aderência, inadimplência, retenção, comunicação, conteúdo e aprovações.
