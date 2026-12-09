# Reconexão de banco sem perder histórico — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O histórico de saldo sobrevive à reconexão de um banco e o caixa de hoje ignora conta que sumiu da Pluggy.

**Architecture:** View `operacao.contas_bancarias` (migration 023) dá a cada `conta_id` uma chave estável (`banco|tipo|subtipo|numero`) e as flags `escolhida`/`vigente`. O dbt (`caixa_saldo_inicial`, `semana_pelo_banco`) e a rota `saldo-diario` da aba Bancos leem saldo por ela.

**Tech Stack:** Postgres (view SQL), dbt, FastAPI + SQLAlchemy `text()`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-09-reconexao-de-banco-design.md`

## Global Constraints

- Português; `git add` por caminho; repo público (contas fictícias nos testes).
- `chave` = `banco || '|' || tipo || '|' || coalesce(subtipo, '') || '|' || coalesce(numero, conta_id::text)`; `banco` = `coalesce(pluggy_contas.banco, pluggy_itens.banco, 'Banco desconhecido')`.
- `vigente` = item em `operacao.itens_escolhidos` e `lido_em >= max(lido_em) das contas do mesmo item - interval '1 hour'`.
- Por `(chave, dia)` vale a foto de `lido_em` mais recente.
- Extrato, conciliação e os outros modelos dbt continuam pelo `itens_escolhidos` — não mexer.
- Migration no molde da 020: `BEGIN/COMMIT`, cabeçalho POR QUÊ / O QUE MUDA / REVERSÃO, dono = dono de `execucoes_job`, GRANT SELECT a quem lê `pluggy_itens`. Quem aplica em produção é o controlador, com autorização do Erick.
- dbt: `dbt build` completo para validar (build parcial falha teste de fechamento por upstream defasado).

## Review Focus

1. Reconexão: item antigo removido com fotos de 3 dias + item novo com a mesma conta e foto de hoje → `saldo-diario` devolve os 4 dias, um saldo por dia (sem somar as duas contas no mesmo dia). (Task 1, `test_saldo_diario_atravessa_reconexao`.)
2. Mesmo dia com foto nas duas contas (dia da reconexão) → vale a de `lido_em` mais recente, não a soma. (Task 1.)
3. Conta que sumiu da leitura do item (lido_em 2 dias antes das irmãs) → `vigente = false`, fora do saldo de hoje. (Task 1 na view; Task 2 no dbt.)
4. Conta sem número → chave própria, comportamento igual ao de hoje. (Task 1.)
5. Cartão (CREDIT) com o mesmo número de uma BANK não junta (tipo faz parte da chave). (Task 1.)

---

### Task 1: View `contas_bancarias` e saldo diário da aba Bancos

**Files:**
- Create: `backend/migrations/023_contas_bancarias.sql`, `backend/tests/test_contas_bancarias.py`
- Modify: `backend/app/api/endpoints/financeiro_bancos.py` (`saldo_diario`), `backend/tests/test_pluggy.py` (fixture `migration_017`: derrubar a view nova antes das tabelas e reaplicar a 023 junto com 017/018/020), outras fixtures que derrubam `itens_escolhidos` (grep `DROP VIEW IF EXISTS operacao.itens_escolhidos`)

**Interfaces:**
- Produces: view `operacao.contas_bancarias(conta_id, item_id, banco, tipo, numero, chave, escolhida bool, vigente bool)`.

- [ ] **Step 1: Testes que falham** em `test_contas_bancarias.py` (aplicar 017, 018, 020, 023 no molde de `migration_017`; inserir itens/contas/fotos fictícios):
  - `test_chave_e_vigente`: duas contas BANK do mesmo item, uma com `lido_em` 2 dias antes → só a recente `vigente`; ambas `escolhida`.
  - `test_conta_sem_numero_tem_chave_propria`: `numero` nulo → `chave` termina no `conta_id`.
  - `test_cartao_nao_junta_com_conta`: CREDIT e BANK com o mesmo `numero` → chaves diferentes.
  - `test_item_removido_nao_e_escolhido`: contas do item com `removido_em` → `escolhida = false`, mesma `chave` da conta nova.
  - `test_saldo_diario_atravessa_reconexao` (rota `GET /financeiro/bancos/saldo-diario`, banco "Itaú", que tem regra de saldo = só saldo): item antigo removido com fotos D-3, D-2, D-1 (saldo 100, 110, 120) e item novo com a mesma conta e fotos D-1 (125, `lido_em` mais novo) e D (130) → 4 dias, D-1 = 125, `total` preenchido em todos.
- [ ] **Step 2:** `cd backend && .venv/bin/pytest tests/test_contas_bancarias.py -q` → falham.
- [ ] **Step 3:** Migration 023 conforme o spec e as constraints. `saldo_diario`: trocar o `JOIN pluggy_contas … JOIN escolhidos` por fotos de contas cuja `chave` está entre as chaves de contas `vigente` e `tipo = 'BANK'`, com `DISTINCT ON (chave, dia) … ORDER BY chave, dia, lido_em DESC`; `esperados` continua vindo dos itens escolhidos.
- [ ] **Step 4:** testes passam; `tests/test_pluggy.py`, `tests/test_pluggy_sincronizacao.py` e a suíte inteira sem regressão.
- [ ] **Step 5: Commit** `feat(bancos): conta com chave estavel para o saldo atravessar reconexao`.

### Task 2: dbt lê saldo pela chave estável

**Files:**
- Modify: `analytics/models/sources.yml` (source `contas_bancarias` com descrição), `analytics/models/gold/caixa_saldo_inicial.sql` (CTE `contas`), `analytics/models/gold/semana_pelo_banco.sql` (CTEs `contas`/`fotos`/`saldo`)
- Create: `analytics/tests/saldo_por_chave_um_por_dia.sql`

**Interfaces:**
- Consumes: view da Task 1.

- [ ] **Step 1:** Teste singular `saldo_por_chave_um_por_dia`: a CTE de fotos usada pela `semana_pelo_banco` não tem duas linhas por `(chave, dia)` (escrever como consulta sobre `contas_bancarias` + `pluggy_saldos_diarios` que devolve as duplicatas depois do `distinct on`; esperado vazio) — `severity: error`.
- [ ] **Step 2:** `caixa_saldo_inicial`: `contas` = `contas_bancarias` com `vigente and tipo = 'BANK'` (o `banco` e o `atualizado_na_pluggy` continuam vindo do `itens_escolhidos`); `ultima_foto` e `saidas_semanais` seguem por `conta_id` dessas contas. `semana_pelo_banco`: `contas` = chaves vigentes BANK; `fotos` por `(chave, dia)` com a foto de `lido_em` mais recente; `contas_com_foto` contado por chave contra o número de chaves vigentes.
- [ ] **Step 3:** Validar contra a base de dev do dbt conforme `analytics/README.md` (`dbt build` completo; se a view 023 não existir no alvo de dev, registrar e validar só com `dbt compile` + `dbt parse`, deixando o build para o controlador depois da migration). Números de hoje não podem mudar: nenhuma reconexão aconteceu ainda, então `caixa_saldo_inicial.saldo_inicial` e o saldo das semanas da `semana_pelo_banco` devem ser iguais aos de antes.
- [ ] **Step 4: Commit** `feat(caixa): saldo pela chave estavel da conta`.

### Task 3: Entrega (controlador)

- [ ] **Step 1:** Merge local, `scripts/varrer.sh`, push.
- [ ] **Step 2:** Migration 023 em produção — script que lê o `admin.toml` sozinho, rodado pelo Erick no Konsole (ou pelo Claude com autorização explícita do Erick nesta tarefa).
- [ ] **Step 3:** Deploy `datacore-api` e `datacore-dbt`; `dbt build` completo em produção; conferir saldo de hoje e da `semana_pelo_banco` iguais aos de antes.
- [ ] **Step 4:** Depois da reconexão do Santander: conferir que `saldo-diario` mantém os dias anteriores.
