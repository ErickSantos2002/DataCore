# CLAUDE.md — backend

API REST (FastAPI + SQLAlchemy 2.0, Python 3.11) do DataCore, o "tinyapi": lê os dados do
Tiny ERP gravados no Postgres e o gold do dbt, e escreve nas filas e tabelas próprias
(`operacao`, `auth`) — conciliação, cobrança, baixa e lançamento no Tiny, Open Finance,
importação de NFS-e. Também abriga os jobs de extração (`app/jobs/`). Consumida pelo
DataCoreHS (`../frontend/`) e pelos agentes do HS.OS. Visão geral, serviços e schemas: `../CLAUDE.md`.

## Comandos

```bash
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload            # dev · http://localhost:8000/docs
docker compose -f docker-compose.test.yml up -d --wait   # Postgres dos testes (porta 55432)
pytest                                    # a suíte inteira (tests/)
python testar_importacao_nfse.py         # script manual: POST /notas_servico/importar numa API rodando
AUTH_APP_DB_USER=<usuario_app> bash scripts/migrar.sh     # Alembic do schema auth
bash scripts/migrar_tiny.sh 024_baixas_tiny.sql             # um SQL de migrations/ (tiny/operacao)
```

As duas migrações usam o superusuário do `admin.toml` e são rodadas **pelo Erick no
terminal dele** — o Claude não lê o `admin.toml`; prepare o SQL e peça para rodar.

Precisa de `.env` (ver `.env.example`; nunca abrir/imprimir o real) com `DATABASE_URL` e
`SECRET_KEY` (≥32 caracteres). A suíte roda contra o Postgres de `docker-compose.test.yml`,
**nunca** contra o `datacore`. Sem Docker local, não dá para rodar o `pytest` que usa banco.

Jobs (`app/jobs/`: `extrair_notas`, `extrair_contas`, `extrair_estoque`, `importar_nfse`,
`sincronizar_pluggy`, `conciliar_bancos`, `baixar_receber`, `pedido_atualizacao`) rodam
dentro do container da API, disparados por `../deploy/rodar-job.sh` a partir dos timers
do systemd (`../deploy/systemd/`). Horários e instalação: `README.md`, seção dos timers.

## Arquitetura

**O app não é dono do schema `tiny`.** É populado pelos extratores; aqui só há
`declarative_base()` sem `create_all`. Consequências:

- Modelo novo = espelhar coluna que **já existe** no banco. Confira antes de escrever.
- DDL de `tiny` e `operacao` vira SQL manual numerado em `migrations/`
  (`NNN_descricao.sql`), rodado por `scripts/migrar_tiny.sh`. Sem Alembic ali.
- Coluna do banco em português com acento é mapeada explicitamente:
  `numero_nfse = Column("nº_da_nota_fiscal_eletrônica", ...)` em `models/nota_servico.py`.
  Nunca renomeie o primeiro argumento do `Column`.
- Todo modelo do Tiny carrega `__table_args__ = {"schema": "tiny"}`.

**Exceção: o schema `auth` é do app**, versionado com **Alembic** (`alembic/`, `env.py`
só enxerga o `auth`). Migration roda pelo `scripts/migrar.sh`, nunca no startup.

**Camadas:** `models/` (SQLAlchemy) → `schemas/` (Pydantic, `from_attributes=True`) →
`api/endpoints/` (um `APIRouter` por recurso, com `prefix` e `tags`) → `main.py`. Regra de
negócio pura em `core/`, integração externa em `services/`. Endpoint novo: criar
`api/endpoints/x.py` expondo `router`, reexportar em `api/endpoints/__init__.py` e
`app.include_router(endpoints.x, dependencies=PROTEGIDO)` em `main.py`. Cada arquivo de
endpoint redefine sua própria `get_db()` — padrão vigente em todos; siga-o.

**Regras de faturamento vivem em `app/core/faturamento.py`.** CFOPs de venda,
`SITUACAO_EMITIDA` e `MARCADORES_RUINS` são fonte única — `nota_fiscal.py` e
`centro_custo.py` importam de lá. Já houve bug de cópias divergentes (comparação sem
`lower()` deixava "NF cancelada" entrar no faturamento); não reimplemente o filtro. As
entradas de `MARCADORES_RUINS` ficam todas em minúsculo. O faturamento das telas novas
vem pronto do gold do dbt (`endpoints/faturamento.py`, que só agrega).

**NFS-e — dois serviços, um contrato.** `services/nfse_recife_nacional.py`
(`NFSeRecifeNacionalService`) é o caminho ativo: ADN nacional via GET paginado por NSU com
mTLS, XML gzip+base64 no leiaute `sped.fazenda.gov.br/nfse`. `nfse_recife.py` (SOAP/ABRASF
na prefeitura) é o legado, parou de receber notas do Emissor Nacional, mas segue exportado
em `services/__init__.py`. Os dois devolvem `consultar_nfse()` com **exatamente as mesmas
chaves** — o endpoint de importação faz `setattr` genérico, então renomear uma chave quebra
a gravação em silêncio. A importação agendada é o job `importar_nfse` (timer
`tiny-extrator-nfse`); `NFSE_IMPORTACAO.md` documenta o endpoint, e a parte do N8N é
histórica.

**Cancelamento de NFS-e vem do Evento do ADN**, não da nota: `extrair_cancelamentos()` lê
`e101101`/`e105102` e `aplicar_cancelamentos()` (`services/nfse_importacao.py`) marca
`cancelada`, casando pela chave de 50 dígitos. `cancelada` fica fora do dicionário da nota
de propósito, senão a regravação desfaria a marcação. Notas anteriores a 18/06/2026 (número
e código do Recife) não têm essa chave; o cancelamento delas fica na seed
`analytics/seeds/nfse_cancelada_curada.csv`. Para casar nota nacional com linha antiga, use
o nº do DPS (`número_do_rps` = `nDPS`). O `SessionLocal` tem `autoflush=False`: consulta
logo depois de `db.add` precisa de `flush()` antes.

Certificados da NFS-e: caminho local (`NFSE_CERT_PATH`/`NFSE_KEY_PATH`) ou base64
(`NFSE_CERT_BASE64`/`NFSE_KEY_BASE64`, usado em produção), que `Settings.get_cert_paths()`
materializa em arquivo temporário.

## Pontos de atenção

- **Autenticação JWT (`core/security.py`), rotas em `/auth`.** Substituiu o authapi para o
  DataCoreHS. As rotas de dados passam por `exigir_usuario` via `PROTEGIDO` no `main.py`;
  router novo **precisa** entrar com `dependencies=PROTEGIDO` (`tests/test_protecao.py`
  falha se não entrar). Única exceção: `pluggy_webhook` (quem chama é a Pluggy, com segredo
  no header). `AUTH_OBRIGATORIA=false` deixa passar anônimo com `WARNING`; `true` bloqueia.
  Senha e e-mail são definidos só por admin.
- **Login com Microsoft (Entra ID)** em `/auth/microsoft*` e `/auth/sso/*`
  (`core/microsoft.py`, `core/sso_tickets.py`). Casa a conta pelo **e-mail**, sem cadastro
  automático. O ticket entre callback e front mora em `auth.sso_tickets` (hash +
  usuario_id, 60 s), não em memória: pode ter réplica. Os testes zeram as `MS_*` no
  `conftest.py`; SSO ligado só pela fixture `sso`. Spec:
  `../docs/superpowers/specs/2026-09-24-login-microsoft-design.md`.
- **Token de agente do HS.OS** (`core/agente.py`, Iris e Guardis): JWT EdDSA, `iss=hsos`,
  `aud=datacore`, `exp` ≤ 600 s, chave em `HSOS_AGENTE_CHAVE_PUBLICA`. O `sub` (e-mail) vira
  o usuário de `auth.usuarios` e vale o que o login dele valeria. Só é aceito em **GET** das
  rotas de `ROTAS_DO_AGENTE` (`core/security.py`, lista fechada, espelho de
  `app/datacore_consultas.py` do HS.OS); fora dela, 403 — rota nova nasce fechada. A lista é
  a chave de `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`, de onde sai `GET /agente/capacidades` (só
  token de agente; login → 404). Rota nova no agente declara quem passa;
  `tests/test_agente_capacidades.py` confere a tabela contra as rotas.
- **Papéis no backend** (`core/security.py`: `COMERCIAL`, `SERVICOS`, `FINANCEIRO`,
  `DIRETORIA`) espelham `frontend/src/auth/permissoes.ts` nas rotas que o agente lê. Mudou
  a matriz lá, muda aqui. `DIRETORIA` é por **id** (1, 3, 4), não por papel, de propósito.
  Rotas fora da lista do agente também conferem papel (ex.: `/centro_custo/config/`,
  listas `/contas_*/`, `PATCH /notas_fiscais/{id}/tipo`, escritas de `/estoque/`, GETs
  administrativos de `/operacao/`, `POST /notas_servico/importar`) — conferir no endpoint;
  `tests/test_papeis_rotas_irmas.py` trava o conjunto. Só com login, de propósito:
  `GET /configuracoes/` e `GET /operacao/atualizacao-manual`, que o Dashboard lê.
- **Notas de entrada** (`core/notas_entrada.py`): entrada = item com CFOP 1/2/3, nunca
  `tipo_nota`. Mesmo critério de "CFOP do item decide" da régua de venda do dbt.
- **Log sem query string:** o `Dockerfile` roda gunicorn **sem** `--access-logfile` de
  propósito (jogaria CPF/CNPJ no log); quem registra acesso é o middleware do `main.py`,
  só com o caminho. Não religar.
- O `Dockerfile` copia apenas `app/` e `requirements.txt`; `migrations/`, `scripts/` e os
  `testar_*.py` da raiz não entram na imagem.
- `sqlalchemy` fica `<2.1` (a 2.1 troca o driver padrão para psycopg 3, que a imagem não tem).
