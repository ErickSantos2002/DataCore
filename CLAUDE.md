# CLAUDE.md

DataCore — sistema de dados do Tiny ERP da Health & Safety: extrai o Tiny para o Postgres,
modela com dbt e expõe num painel (DataCoreHS) para comercial, financeiro e diretoria.
Também é a fonte de dados que os agentes do HS.OS consultam. Um repo, quatro partes.
Código, comentários, interface e commit em **português do Brasil**.

## Mapa

| Pasta | O que é | Serviço (Easypanel, projeto `erick`) |
|---|---|---|
| `frontend/` | Painel React 19 + TypeScript + Vite 7 + Tailwind 3 (o "DataCoreHS"), servido por nginx | `datacore-sistema`, path `/frontend/` |
| `backend/` | API FastAPI + SQLAlchemy 2.0 (o "tinyapi"), auth, jobs de extração em `app/jobs/` | `datacore-api`, path `/backend/` |
| `analytics/` | dbt-postgres 1.11: `tiny` → `silver` → `gold` | `datacore-dbt`, path `/analytics/` |
| `deploy/` | timers do systemd e scripts que disparam jobs/dbt na VPS | — (copiados para `/opt/datacore-jobs/`) |
| `scripts/` | `varrer.sh`: varredura de segredo antes do push | — |
| `docs/` | specs/planos (`superpowers/`), notas para o HS.OS (`para-o-hsos/`), `open-finance.md` | — |

Cada pasta tem as próprias regras: `frontend/CLAUDE.md`, `backend/CLAUDE.md`,
`analytics/README.md`. Comandos de teste e build rodam **de dentro** da pasta.

## Serviços na VPS (`ssh hs-apps`, Docker Swarm do Easypanel)

Produção (projeto `erick`):
- `erick_datacore-api`, `erick_datacore-sistema`, `erick_datacore-dbt` — os três deste repo.
  O `datacore-dbt` não é servidor: fica em `sleep infinity` e o timer roda `docker exec`.
- `erick_datacore-banco` — Postgres 17, o banco `datacore` (schemas abaixo).
- `erick_datacore-contas-api` — **não é deste repo**: é o authapi (repo `login-hs`), que
  ainda atende o login do HealthScore. O DataCoreHS deixou de usá-lo em 23/09/2026.
- `erick_datacore-contas` — Postgres 17 do authapi (de onde
  `backend/scripts/copiar_usuarios_authapi.py` copiou os usuários uma vez).

Homologação (projeto `erick-homo`): só `erick-homo_datacore-banco` e
`erick-homo_datacore-contas` (Postgres). Não há API nem painel de homologação (confirmar
se esses bancos ainda são usados).

**Deploy é manual** (botão "Implantar" do Easypanel, `autoDeploy: false`, sem webhook).
Push na `main` não publica. Os timers acham os containers pelo **prefixo** do nome
(`erick_datacore-api`, `erick_datacore-dbt`), porque o Swarm troca o sufixo a cada deploy.

**`deploy/` não se atualiza sozinho:** mudou `deploy/`, copiar à mão para
`/opt/datacore-jobs/` e `/etc/systemd/system/` na VPS e `systemctl daemon-reload`
(passo a passo por timer em `backend/README.md`, seção dos timers).

## Banco (`datacore`, Postgres 17)

| Schema | Dono | Como muda a estrutura |
|---|---|---|
| `tiny` (bronze) | extratores (`backend/app/jobs/`) | SQL manual em `backend/migrations/`, via `scripts/migrar_tiny.sh` |
| `operacao` | backend (filas, execuções, avisos, configurações, Open Finance) | idem, `backend/migrations/` |
| `auth` | backend (usuários, papéis, tickets SSO) | Alembic (`backend/alembic/`), via `scripts/migrar.sh` |
| `silver`, `gold`, `snapshots` | dbt (`analytics/`) | modelo dbt; roda pelo timer `datacore-dbt` |

- Regra da casa: dado se altera pela API do sistema; banco direto só para estrutura
  (migração) e leitura.
- Consulta fora da API: cadastro central `~/projetos/bancos` →
  `bancos.consultar("datacore", sql)`. Não montar conexão na mão.
- Migração nunca roda no startup da API.

## Integrações

- **Tiny ERP**: extração de notas, contas e estoque; baixa e lançamento no Tiny a partir
  do painel (`backend/app/services/tiny_*.py`, `app/core/baixa_tiny.py`).
- **Login Microsoft (Entra ID)** no backend (`/auth/microsoft*`), casando por e-mail.
- **HS.OS**: agentes (Iris, Guardis) leem rotas fechadas com token EdDSA próprio
  (`backend/app/core/agente.py`); detalhes em `backend/CLAUDE.md`.
- **Pluggy (Open Finance)**: extrato bancário, conciliação e caixa (`docs/open-finance.md`).
- **NFS-e nacional (ADN)**: importação das notas de serviço do Recife, com mTLS.

## Regras transversais

- **Repo público.** Rodar `scripts/varrer.sh` antes de todo push; `git add` por caminho,
  nunca `-A`. Senha, string de conexão, IP de VPS, valor absoluto de faturamento e dado
  de pessoa não entram — nem em `.md`. No `analytics/`, também `scripts/verificar_sem_valores.sh`.
- **Git:** equipe pequena; commit e push direto na `main`, sem branch nem PR. Mensagem em
  português descrevendo o efeito (ex.: `fix(contas): ordenar volta para a primeira pagina`).

## Dev local

`docker compose up` na raiz sobe backend (8000) e frontend (5174) apontando um pro
outro; o backend precisa de `backend/.env` (ver `backend/.env.example`). Onde não há
Docker, o front roda com `npm run dev` e, sem `frontend/.env`, fala direto com a API de
**produção** — cuidado com escrita. A conferência de integração é feita em produção.

## Origem

Nasceu em 23/09/2026 da junção de `DataCoreHS` (front) e `tiny-integrador` (back,
analytics, deploy), sem histórico — os repos antigos ficaram privados.
Apoio do Claude em `docs/claude/` (ex.: `frontend-fase-3.md`, a receita de migração de tela).
