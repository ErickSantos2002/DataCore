# Caixa projetado com saldo real — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `gold.caixa_semanal` entrega saldo inicial real, saldo projetado (normal e pessimista), piso sugerido e a semana que fura o piso, sem contar duas vezes o que já foi pago no banco.

**Architecture:** o Python grava `disponivel` na foto diária (regra única em `app/core/bancos.py`) e uma view `operacao.itens_escolhidos` passa a ser a única definição de "um item por banco". O dbt lê as duas, monta `gold.caixa_saldo_inicial` (uma linha: saldo, frescor, piso, início da projeção) e o macro `caixa_projetado` ganha `pela_conciliacao` e a data de início.

**Tech Stack:** Postgres, FastAPI/SQLAlchemy (pytest em banco real), dbt-core 1.12 + dbt-postgres.

**Spec:** `docs/superpowers/specs/2026-12-08-caixa-com-saldo-real-design.md`

## Global Constraints

- Código, comentários e commit em português do Brasil; repo público (`scripts/varrer.sh` antes do push).
- Frescor: banco com `pluggy_itens.atualizado_na_pluggy` > 3 dias ⇒ `saldo_inicial` nulo com `saldo_motivo`.
- Projeção começa em `saldo_lido_em` (fuso America/Sao_Paulo) + 1 dia; com saldo nulo, `current_date`.
- Só casamento `forte` (rodada ≤ 3 dias) muda a projeção, nos dois lados.
- A pagar casado: sai da saída conhecida (aberto e vencido) e CONTINUA descontando o ritmo.
- Backtest (`caixa_semanal_backtest`) inalterado: `pela_conciliacao=false`.
- Piso: mediana das somas de 4 semanas seguidas de saída (`valor_caixa < 0`, contas `BANK` dos itens escolhidos, classes `externo` e `fatura_cartao`) nas últimas 26 semanas; < 8 semanas de extrato ⇒ nulo.
- Build do dbt só em `dev` antes de `prod` (regra 4 do `analytics/README.md`).

## Review Focus

1. Um banco parado e os outros dois frescos ⇒ saldo nulo (nunca a soma parcial). (Task 2, teste dbt `saldo_nulo_quando_banco_parado`)
2. Banco desconectado com foto regravada hoje ⇒ continua parado (frescor pelo item, não pela foto). (Task 2, mesmo teste, com foto de hoje)
3. Saldo lido hoje ⇒ semana 0 começa amanhã; saldo de ontem ⇒ começa hoje. (Task 3, teste `inicio_projecao`)
4. A pagar casado com chave/semana que tem ritmo ⇒ fluxo cai exatamente o valor da conta (não volta pelo estimado). (Task 3, conferência no build dev: `saida_ja_paga_no_banco` > 0 e `saida_total` menor no mesmo valor que a versão sem conciliação)
5. Backtest com e sem a mudança ⇒ idêntico. (Task 3, conferência no build dev)

---

### Task 1: Disponível na foto e view dos itens escolhidos (backend)

**Files:**
- Create: `backend/migrations/020_caixa_saldo_disponivel.sql`
- Modify: `backend/app/services/pluggy_sincronizacao.py` (`_gravar_foto_do_dia`)
- Modify: `backend/app/core/conciliacao_sql.py` (`_ITENS_ESCOLHIDOS` passa a ler a view)
- Test: `backend/tests/test_pluggy_sincronizacao.py`, `backend/tests/test_conciliar_bancos.py`

**Interfaces:**
- Produces: coluna `operacao.pluggy_saldos_diarios.disponivel numeric`; view `operacao.itens_escolhidos (item_id, banco, status, erro, atualizado_na_pluggy, consentimento_expira)` com o SQL atual de `_ITENS_ESCOLHIDOS` (mesmo `DISTINCT ON`, mesmo `'Banco desconhecido'`), com SELECT para os mesmos papéis que leem `pluggy_itens` (padrão de permissões da 019).

- [ ] **Step 1: Testes que falham**
  - `test_foto_grava_disponivel_pela_regra_do_banco`: sincronizar um item Santander com `balance=100`, `automaticallyInvestedBalance=50` ⇒ `disponivel == 150`; Itaú com os mesmos ⇒ `100`; banco desconhecido ⇒ `None`.
  - `test_020_cria_coluna_e_view` (aplica 020 sobre 018/019): a view devolve um item por banco, ignorando removido e item sem conta (mesmos casos do `test_job_ignora_item_nao_escolhido`).
- [ ] **Step 2: Rodar e ver falhar** — `cd backend && .venv/bin/pytest -q tests/test_pluggy_sincronizacao.py tests/test_conciliar_bancos.py`.
- [ ] **Step 3: Implementar** — migration (ALTER TABLE ADD COLUMN IF NOT EXISTS; CREATE OR REPLACE VIEW; dono/grants como na 019; cabeçalho POR QUÊ/O QUE MUDA/REVERSÃO); `_gravar_foto_do_dia` recebe o banco do item e grava `bancos.disponivel(banco, saldo, aplicacao)`; `_ITENS_ESCOLHIDOS = "SELECT * FROM operacao.itens_escolhidos"`. As fixtures `migration_018`/`migration_019` dos testes passam a aplicar também a 020 onde a conciliação/bancos é usada (`tests/semente_titulos.py`, `tests/semente_conciliacao.py`).
- [ ] **Step 4: Rodar** — os dois arquivos + `tests/test_financeiro_bancos.py tests/test_financeiro_conciliacao.py tests/test_inadimplencia_pago_no_banco.py` ⇒ PASS.
- [ ] **Step 5: Commit** — `feat(bancos): disponivel na foto diaria e view dos itens escolhidos`

---

### Task 2: `gold.caixa_saldo_inicial` (dbt)

**Files:**
- Modify: `analytics/models/sources.yml` (fonte `operacao`: `pluggy_saldos_diarios`, `pluggy_contas`, `pluggy_transacoes`, `itens_escolhidos`, `conciliacao_casamentos`, `conciliacao_rodadas`)
- Create: `analytics/models/gold/caixa_saldo_inicial.sql`
- Modify: `analytics/models/gold/schema.yml`
- Create: `analytics/tests/caixa_saldo_nulo_quando_banco_parado.sql` (teste singular)

**Interfaces:**
- Produces (uma linha): `saldo_inicial numeric` (nulo se algum banco escolhido parado ou sem foto com `disponivel`), `saldo_lido_em timestamptz` (o `atualizado_na_pluggy` mais antigo), `saldo_motivo text` (nulo quando ok; senão "Itaú sem atualização desde DD/MM"), `bancos_somados text`, `inicio_projecao date`, `piso_sugerido numeric`, `semanas_de_extrato int`.

- [ ] **Step 1: Teste singular que falha** — `caixa_saldo_nulo_quando_banco_parado.sql`: devolve linha (falha) se `saldo_inicial is not null` e existe banco escolhido com `atualizado_na_pluggy < now() - interval '3 days'`; e se `saldo_inicial is null and saldo_motivo is null`. Teste genérico: `inicio_projecao` not_null; `accepted_range`/expressão: `inicio_projecao between current_date and current_date + 1`.
- [ ] **Step 2: Implementar o modelo** — foto mais recente por conta (`distinct on (conta_id) order by dia desc`) das contas `BANK` dos itens de `itens_escolhidos`; frescor pelo item; piso pelas regras da Global Constraints (semanas por `date_trunc('week', data)`, janela móvel `rows 3 preceding` só quando há 4 semanas na janela).
- [ ] **Step 3: Build dev** — ver Task 4 (é lá que o dbt roda contra dado real). Antes, `dbt parse` local para pegar erro de compilação: `cd analytics && dbt parse` (se o profile local não existir, pular para a Task 4).
- [ ] **Step 4: Commit** — `feat(caixa): saldo inicial real, frescor e piso sugerido`

---

### Task 3: Macro `pela_conciliacao` e colunas novas da `caixa_semanal`

**Files:**
- Modify: `analytics/macros/caixa_projetado.sql`
- Modify: `analytics/models/gold/caixa_semanal.sql` (+ cabeçalho: tirar "o saldo bancário não chega ao DataCore")
- Modify: `analytics/models/gold/schema.yml`

**Interfaces:**
- Consumes: `gold.caixa_saldo_inicial` (Task 2).
- Produces: assinatura `caixa_projetado(data_ref, ..., pela_conciliacao=false)`; colunas novas na `caixa_semanal`: `entrada_ja_recebida_no_banco`, `saida_ja_paga_no_banco` (semana 0; 0 nas outras), `saldo_inicial`, `saldo_lido_em`, `saldo_motivo`, `saldo_projetado`, `saldo_projetado_conservador`, `piso_sugerido`, `semana_abaixo_do_piso`.

- [ ] **Step 1: Testes dbt** no `schema.yml`: `entrada_ja_recebida_no_banco >= 0`, `saida_ja_paga_no_banco >= 0`; `saldo_projetado is null` ⇔ `saldo_inicial is null`; `semana_abaixo_do_piso between 0 and 12` quando não nulo; `data_referencia = (select inicio_projecao from caixa_saldo_inicial)` (teste singular `caixa_inicio_projecao.sql`).
- [ ] **Step 2: Implementar o macro** — com `pela_conciliacao`:
  - CTE `pagos_no_banco` (lado, titulo_id) = casamentos `forte` da rodada com `iniciada_em >= now() - interval '3 days'`;
  - a receber: em `abertos`, só para `e_referencia`, excluir `id in pagos(receber)`; somar o excluído em `entrada_ja_recebida_no_banco`;
  - a pagar: em `pagar_aberto`, marcar `pago_no_banco`; `saida_conhecida` e `vencido_aberto` ignoram os marcados; `saida_aberta` (o desconto do ritmo) CONTINUA com eles; somar em `saida_ja_paga_no_banco`.
  - Com `pela_conciliacao=false`, SQL gerado idêntico ao de hoje (as CTEs novas só existem dentro do `{% if %}`).
- [ ] **Step 3: `caixa_semanal`** — chamar `caixa_projetado('(select inicio_projecao from ' ~ ref('caixa_saldo_inicial') ~ ')', pela_conciliacao=true)`; juntar a linha do saldo; `saldo_projetado = saldo_inicial + fluxo_acumulado`, idem conservador; `semana_abaixo_do_piso = min(semana) filter (saldo_projetado_conservador < piso_sugerido)`.
- [ ] **Step 4: Commit** — `feat(caixa): projecao sem dupla contagem, saldo projetado e piso`

---

### Task 4: Build dev, conferência com dado real, especificação para o HS.OS

**Files:**
- Create: `docs/para-o-hsos/2026-12-08-caixa-com-saldo-real.md`

- [ ] **Step 1: Migration 020 em produção** (autorizada desde 07/12: `scp` → `docker cp` → `psql -v ON_ERROR_STOP=1`), depois deploy do `datacore-api` (sem carga rodando) e uma sincronização Pluggy (job `tiny-extrator-pluggy` ou esperar a das 15:30 UTC) para gravar o primeiro `disponivel`.
- [ ] **Step 2: Build dev** no container `erick_datacore-dbt` (cópia de `analytics/` para `/tmp`, profile com target dev, schemas `dbt_dev_erick_*`): `dbt build --select +caixa_semanal+ caixa_saldo_inicial` ⇒ PASS, sem WARN novo.
- [ ] **Step 3: Conferir** (consultas read-only no dev):
  - `saldo_inicial` = "disponível" da aba Bancos no mesmo momento (± o que mudou entre as leituras);
  - `piso_sugerido` ≈ 611 mil (medido 08/12);
  - `entrada_ja_recebida_no_banco` ≈ soma dos casados fortes abertos com vencimento até a semana 12 (≤ R$ 328 mil);
  - Review Focus 4 e 5: comparar `saida_total` e `fluxo_acumulado` com `pela_conciliacao=false` (build temporário) e o backtest dev contra o de prod (iguais).
- [ ] **Step 4: Especificação para o HS.OS** — o que mudou na `gold.caixa_semanal`, as colunas novas com significado, e o que a skill `caixa-projetado` deve fazer (spec seção 6). Consulta 2 reescrita usando `saldo_inicial` (com fallback para o saldo informado quando nulo).
- [ ] **Step 5: Commit** — `docs(caixa): especificacao do caixa com saldo real para o HS.OS`
- [ ] **Step 6: Entrega** — merge na main, push, deploy `datacore-dbt` + build prod (`dbt build --select +caixa_semanal+ caixa_saldo_inicial`); conferir `data_referencia` e `saldo_inicial` em prod.
