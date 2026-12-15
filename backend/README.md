# 📦 Tiny Integrador – API REST com FastAPI + PostgreSQL

Este projeto é uma API REST desenvolvida com **FastAPI**, conectada a um banco **PostgreSQL**, que integra os dados do sistema **Tiny ERP** para exposição em dashboards, sistemas internos ou aplicações web.

---

## 🚀 Objetivo

Automatizar a extração, transformação e disponibilização de dados do Tiny ERP (como notas fiscais, clientes e itens de venda) em uma **API robusta, segura e escalável**, rodando 24/7 em uma VPS com suporte ao consumo por aplicações como Power BI, dashboards web e sites.

---

## 🛠 Tecnologias Utilizadas

- **Python 3.11+**
- **FastAPI**
- **SQLAlchemy**
- **PostgreSQL**
- **Uvicorn + Gunicorn**
- **Docker (opcional)**
- **Easypanel** (para deploy e gerenciamento da VPS)

---

## 📂 Estrutura do Projeto

```
backend/
├── app/
│   ├── api/endpoints/         # Endpoints da API REST
│   ├── core/                  # Configurações e segurança
│   ├── models/                # Modelos SQLAlchemy (tabelas do banco)
│   ├── schemas/               # Schemas Pydantic (validação e respostas)
│   └── main.py                # Ponto de entrada da aplicação
├── .env                       # Variáveis de ambiente
├── requirements.txt           # Dependências do projeto
├── Dockerfile                 # (Opcional) Containerização com Docker
└── README.md
```

---

## 🔗 Endpoints disponíveis

- `/notas` → Listagem de notas fiscais
- `/clientes` → Dados dos clientes
- `/itens_nota` → Itens associados às notas fiscais
- `/formas_envio` → Formas de envio utilizadas
- `/enderecos_entrega` → Endereços associados às notas
- `/marcadores` → Tags/categorias vinculadas
- `/auth/login` → Autenticação JWT (obtém `access_token`)
- `/auth/me` → Dados do usuário autenticado
- `/auth/users` → Gestão de usuários (admin)

Os endpoints de dados requerem um token **Bearer** obtido em `POST /auth/login`. Com `AUTH_OBRIGATORIA=false` (padrão durante transição), requisições sem token ainda passam mas são registradas no log.

### Login com Microsoft (Entra ID)

Botão "Entrar com Microsoft" na tela de login, somado ao login por senha. Entra
quem tem usuário com o **e-mail** da conta Microsoft cadastrado; não há cadastro
automático. Spec: `docs/superpowers/specs/2026-09-24-login-microsoft-design.md`.

- Configuração: `MS_TENANT_ID`, `MS_CLIENT_ID`, `MS_CLIENT_SECRET`,
  `MS_REDIRECT_URI`, `FRONTEND_URL` (ver `.env.example`). Qualquer uma vazia
  desliga o SSO, e o front esconde o botão.
- O client secret do Entra **vence**. Quando vencer, o botão passa a devolver
  "Não foi possível entrar com a Microsoft" e o log mostra `troca do code: HTTP 401`.
  Gerar outro no portal e trocar no EasyPanel.
- O ticket entre o callback e o front mora em `auth.sso_tickets` (60 s, uso
  único), e não em memória: dá para subir workers e réplicas sem quebrar o login.
- Desativar a conta no Entra só barra logins novos: o token já emitido vale até
  vencer (8 h). Para cortar na hora, excluir o usuário aqui.

---

## 🧪 Como rodar localmente

### 1. Clone o repositório
```bash
git clone git@github.com:ErickSantos2002/DataCore.git
cd DataCore/backend
```

### 2. Instale as dependências
```bash
pip install -r requirements.txt
```

### 3. Configure o `.env`
Crie um arquivo `.env` com:

```env
DATABASE_URL=postgresql://usuario:senha@localhost:5432/tiny
SECRET_KEY=<gerar com: python -c "import secrets; print(secrets.token_urlsafe(48))">
AUTH_OBRIGATORIA=false
```
Ver `.env.example` para detalhes.

### 4. Rode a API em modo desenvolvimento
```bash
uvicorn app.main:app --reload
```

### 5. Testes
```bash
pip install -r requirements-dev.txt
docker compose -f docker-compose.test.yml up -d --wait
pytest
```

---

### 6. Migrations do schema `tiny`

SQL manual em `migrations/`, rodado no Konsole com o superusuário do cadastro central:

    bash scripts/migrar_tiny.sh 002_configuracoes_historico.sql

Ordem da entrega de Configurações (out/2026): `002` → deploy do backend e do front →
skill `faturamento` do HS.OS sem `MESES_ANALISE` → `003`. A `002` cria
`tiny.configuracoes_historico` (o backend novo grava nela em todo `PUT`) e a chave
`TRIMESTRE_APURACAO`; a `003` apaga `MESES_ANALISE`, que o front antigo e o HS.OS ainda leem.

---

## 🐳 Deploy com Docker (opcional)

Você pode utilizar o `Dockerfile` para rodar a aplicação em ambiente isolado:

```bash
docker build -t tiny-api .
docker run -d -p 8000:8000 tiny-api
```

---

## 🔒 Segurança e Produção

- Em produção, utilize **Gunicorn com UvicornWorker**
- Configure HTTPS na VPS via Easypanel
- Autenticação **JWT via `/auth/login`** já implementada; defina `SECRET_KEY` forte e diferente da do authapi (gere com `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- Mude `AUTH_OBRIGATORIA=true` após as logs não mostrarem mais "Acesso sem token"
- Acesso ao banco com usuário limitado e protegido por firewall

---

## 📊 Futuro

- [x] Implementar autenticação com token seguro
- [ ] Adicionar filtros e paginação nos endpoints
- [ ] Criar documentação automática com Swagger (`/docs`)
- [ ] Conectar ao dashboard em Power BI ou app web
- [ ] Criar endpoints adicionais para relatórios e métricas

---

## 🧑‍💻 Autor

**[Seu Nome ou Empresa]**  
Desenvolvido para integração com Tiny ERP e exposição de dados em tempo real.

---

---

## 🔄 Extratores do Tiny (substituem o n8n)

Carga da bronze (`schema tiny`) direto da API do Tiny, substituindo os **quatro** fluxos
do n8n. Cada um é um comando, e cada um roda sozinho:

| fluxo do n8n | comando | rodava |
|---|---|---|
| `[DATACORE] Puxar_Notas` | `python -m app.jobs.extrair_notas` | 4h e 15h |
| `[DATACORE] Puxar_Contas_Pagar` | `python -m app.jobs.extrair_contas --tipo pagar` | 10h |
| `[DATACORE] Puxar_Contas_Receber` | `python -m app.jobs.extrair_contas --tipo receber` | 12h |
| `[DATACORE] Atualizar estoque` | `python -m app.jobs.extrair_estoque` | 16h |

Todos aceitam `--dry-run` (mostra o que faria, não escreve) e `--limite N` (para testar).
Precisam de `TINY_TOKEN` e `DATABASE_URL` no ambiente.

### Notas fiscais

```bash
python -m app.jobs.extrair_notas --dias 14 --dry-run   # mostra o que faria, não escreve
python -m app.jobs.extrair_notas --dias 14             # a carga de rotina
python -m app.jobs.extrair_notas --desde 2018-01-01    # backfill histórico
python -m app.jobs.extrair_notas --id 617079728        # uma nota específica
```

Precisa de `TINY_TOKEN` e `DATABASE_URL` no ambiente.

### Por que substituir o n8n

Dois defeitos medidos em 2026-09-01, que juntos inflaram o faturamento em **R$ 226.685**
(11 notas canceladas/recusadas contando como venda):

| defeito no n8n | causa | como fica aqui |
|---|---|---|
| marcador chegava com descrição em branco | lia `marcadores.marcador.descricao` do **XML**, onde 2+ marcadores viram lista | origem é **JSON**, onde `marcadores` é sempre lista (`tiny_api`) |
| marcador posto depois da carga nunca entrava | o ramo de update só rodava se um dos 31 campos da nota mudasse, e marcador não é um deles | os filhos da nota são conferidos em **toda** passagem, independente da nota ter mudado |

### Decisões que valem saber

- **Janela de 14 dias**, igual à do n8n: nota muda depois de emitida (cancelamento,
  marcador, situação), então a carga precisa reolhar o passado recente.
- **Idempotente.** Rodar duas vezes seguidas não altera nada na segunda.
- **Curadoria local é intocável.** `CAMPOS_DE_CURADORIA_LOCAL` (hoje `tipo`) nunca é
  sobrescrito — mesma proteção que já existe para `cancelada` na NFS-e.
- **Comparação tolerante, gravação limpa.** O n8n gravava `''` em vez de `NULL` e deixava
  espaço no fim do texto. Isso não conta como alteração (senão a primeira carga
  reescreveria as 8 mil notas e esconderia as mudanças de verdade), mas o que for gravado
  daqui em diante vai normalizado. Padronizar o que já está lá é trabalho da silver.
- **Cliente existente não é atualizado**, como sempre foi. Deduplicação e regra de
  sobrevivência são trabalho da silver, não da bronze.
- **Uma transação por nota.** Falha numa nota não derruba o lote nem deixa nota pela metade.

### Contas a pagar e a receber

```bash
python -m app.jobs.extrair_contas --dry-run          # as duas
python -m app.jobs.extrair_contas --tipo pagar
python -m app.jobs.extrair_contas --desde 2018-01-01 # backfill
```

O n8n pesquisava a partir de uma **data escrita à mão dentro do nó** (30/06/2026 nas
contas a pagar, 14/03/2026 nas a receber). Isso envelhece sozinho: conta emitida antes
daquele dia nunca mais era reconferida, então conta antiga que fosse paga continuava
`aberto` no banco para sempre. Em 2026-09-03 o banco dizia **226 contas a pagar em
aberto, R$ 962.071,57** — a mais antiga de 2021 — contra **3** de verdade no Tiny.

Trocar a data fixa por uma janela móvel não resolveria: a conta muda de situação muito
depois de emitida. Por isso a carga tem duas partes:

1. **janela por emissão** (padrão 14 dias) — traz conta nova;
2. **reconferência de tudo que está em aberto**, de qualquer data — é o que percebe
   pagamento. Desligável com `--sem-reconferir`, mas aí a carga volta a ser cega a isso.

**A janela é de 90 dias, não 14.** Em 2026-09-29 faltavam **295 contas a pagar de mai–ago
(R$ 727 mil)** no banco: o financeiro lança a conta **já paga e com a emissão original**,
de 30 a 60 dias depois (as de agosto entraram no Tiny em 11-12/09 e 22-23/09). Fora da
janela e nunca em aberto, nenhuma das duas partes a via. Contas a receber não tinham o
buraco — são lançadas na emissão.

A janela larga não custa mais porque **a pesquisa já traz o resumo** (situação, valor,
saldo, vencimento, emissão) de 100 contas por chamada: conta cujo resumo bate com o banco
não recebe o `obter`, que é uma chamada por conta. Só conta nova, alterada, marcada como
excluída ou aberta no banco e ausente das pesquisas é detalhada. Aos domingos a carga
roda com `--dias 365` (`tiny-extrator-contas-varredura`), para o que vier ainda mais tarde.

### Estoque

```bash
python -m app.jobs.extrair_estoque --dry-run
python -m app.jobs.extrair_estoque --sem-saldo   # só o cadastro, sem 1 chamada por produto
```

O fluxo do n8n tinha **três blocos copiados**, um para a página 1, outro para a 2 e outro
para a 3 — paginação escrita à mão. Hoje a origem tem exatamente 3 páginas de produto: a
quarta não seria lida, e sem erro nenhum para avisar. Pior, **só o bloco da página 1
inseria produto novo** — as outras duas só atualizavam saldo, então produto das páginas 2
e 3 que ainda não estivesse no banco nunca entrava (270 no banco contra 300 na origem).

Aqui a paginação segue o `numero_paginas` que a própria API devolve, e todo produto novo
entra, de qualquer página.

### Uma armadilha da api2 que vale saber

A API **não tem uma resposta vazia só**. Às vezes devolve `status_processamento = 2`
(nenhum registro), às vezes devolve **erro** com código 20 e a mensagem "A consulta não
retornou registros". Os dois querem dizer a mesma coisa. Tratar o segundo como falha faz
a carga abortar sempre que um filtro vier vazio — foi o que aconteceu no primeiro
dry-run, procurando contas com situação "parcial" num dia em que não existia nenhuma.

### Testes

```bash
docker run -d --rm --name extrator-teste -e POSTGRES_PASSWORD=teste \
    -e POSTGRES_DB=testdb -p 55433:5432 postgres:17
python testar_extrator_notas.py
python testar_extrator_contas_estoque.py
python testar_job_importar_nfse.py
docker rm -f extrator-teste
```

Nunca aponte para produção: os scripts fazem `DROP SCHEMA tiny CASCADE`. Cobrem os bugs
do n8n um a um, idempotência, curadoria preservada e dry-run — e foram **verificados por
mutação**: reintroduzir cada bug faz o teste correspondente falhar.

### Agendamento (o que substitui os gatilhos do n8n)

Os quatro fluxos do n8n tinham horário próprio. Aqui isso vira sete timers do systemd na
VPS, em `deploy/`:

| timer | horário (UTC) | substitui |
|---|---|---|
| `tiny-extrator-notas` | 04:00 e 15:00 | `Puxar_Notas` |
| `tiny-extrator-contas` | 10:00, seg–sáb | `Puxar_Contas_Pagar` + `Puxar_Contas_Receber` |
| `tiny-extrator-contas-varredura` | 10:00, dom | nada — a mesma carga com `--dias 365` |
| `tiny-extrator-estoque` | 16:00 | `Atualizar estoque` |
| `tiny-extrator-nfse` | 04:30 | nada — antes dependia de chamar `POST /notas_servico/importar` à mão |
| `tiny-extrator-pluggy` | 15:30 | nada — reserva diária da sincronização Open Finance (`sincronizar_pluggy`), caso o webhook não chegue |
| `tiny-extrator-conciliacao` | 16:15 | nada — conciliação diária do extrato da Pluggy com contas a receber e a pagar (`conciliar_bancos`) |
| `datacore-baixas-receber` | a cada minuto | nada — atende o botão "Puxar baixas do Tiny" (fila `baixas_receber`, `atender-baixas.sh`) |
| `datacore-baixar-receber` | a cada minuto | nada — atende o botão que baixa no Tiny o a receber já casado (fila `baixar_receber`, `atender-baixar-receber.sh`); instalar: `scp deploy/atender-baixar-receber.sh deploy/rodar-job.sh <vps>:/opt/datacore-jobs/`, `scp deploy/systemd/datacore-baixar-receber.* <vps>:/etc/systemd/system/`, na VPS `systemctl daemon-reload && systemctl enable --now datacore-baixar-receber.timer` |

O `tiny-extrator-nfse` roda `python -m app.jobs.importar_nfse`: as NFS-e emitidas nos
últimos 30 dias, do ADN nacional (não do Tiny). Até 2026-09-11 a importação só existia
como endpoint e ninguém a chamava — 31 notas de 04/09 a 10/09 estavam fora do banco.
A janela larga custa o mesmo que a estreita: o ADN só se consulta por NSU, então o
serviço varre tudo e filtra a data depois. Às 04:30 para cair antes do dbt das 05:00.

Os arquivos saem da pasta `deploy/` na **raiz do repo** (não de `backend/`) e vão para a
VPS à mão — ela não tem clone do repo. `<vps>` é o alias do ssh:

```bash
# na máquina local, da raiz do DataCore
scp deploy/rodar-job.sh deploy/rodar-dbt.sh <vps>:/opt/datacore-jobs/
scp deploy/systemd/* <vps>:/etc/systemd/system/

# na VPS
systemctl daemon-reload
systemctl enable --now tiny-extrator-notas.timer tiny-extrator-contas.timer tiny-extrator-estoque.timer \
    tiny-extrator-nfse.timer tiny-extrator-contas-varredura.timer tiny-extrator-pluggy.timer tiny-extrator-conciliacao.timer
journalctl -u 'tiny-extrator@*' -f     # acompanhar
```

Fila do botão "Puxar baixas do Tiny" (a atualização completa tem a sua, `datacore-atualizacao-manual`).

**Ordem de entrega (importa):** 1) migration `022_pedidos_por_tipo.sql`; 2) deploy do
`datacore-api` no EasyPanel; 3) só então copiar `deploy/` e habilitar o timer. O
`atender-pedidos.sh` novo usa `pegar --tipo`, que a API antiga não conhece — copiar antes
quebra a fila da atualização completa.

```bash
# na máquina local, da raiz do DataCore
scp deploy/atender-baixas.sh deploy/atender-pedidos.sh deploy/rodar-job.sh <vps>:/opt/datacore-jobs/
scp deploy/systemd/datacore-baixas-receber.* <vps>:/etc/systemd/system/

# na VPS
systemctl daemon-reload
systemctl enable --now datacore-baixas-receber.timer
journalctl -u datacore-baixas-receber -f     # acompanhar
```

O `rodar-job.sh` acha o container **pelo prefixo do nome**, não pelo nome inteiro: o
EasyPanel troca o sufixo (`erick_datacore-api.1.<hash>`) a cada publicação, então nome
fixo quebraria no primeiro deploy.

### Ritmo das chamadas

A API informa o teto do plano no cabeçalho `x-limit-api` — **20 por minuto** no plano da
empresa. O cliente lê esse cabeçalho e ajusta o intervalo sozinho, usando 85% do teto.
Andar no limite cravado (3s = 20/min exatos) é o que fez a primeira carga levar
`API Bloqueada`: a conta é por janela de minuto, e qualquer atraso de rede empurra duas
chamadas para o mesmo minuto. Ao ser bloqueado, o cliente espera 1, 2 e 4 minutos antes
de desistir, em vez de insistir de imediato.
