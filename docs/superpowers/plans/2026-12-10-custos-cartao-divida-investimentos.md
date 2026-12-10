# Entrega 5 — custos, cartão, dívida, investimentos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quatro grupos de tabelas novas no gold (custo bancário, cartões, dívida, investimentos) para o Midas, e a conciliação deixando de casar tarifa com título.

**Architecture:** Modelos dbt novos em `analytics/models/gold/` lendo `silver.stg_movimentos_banco` e as fontes `operacao.pluggy_*`/`tiny.contas_pagar`; um ajuste no casamento provável do backend. Sem migration, sem rota nova.

**Tech Stack:** dbt-core 1.12 + Postgres; FastAPI/pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md`

## Global Constraints

- Português do Brasil. Repo público: nada de CNPJ, nome de cliente/fornecedor/pessoa em código, teste, comentário, commit ou recado (dados fictícios; credor como "Itaú"/"Santander" pode, banco já aparece no código).
- Só contas/itens escolhidos: `operacao.itens_escolhidos` (regra única "um item por banco").
- Modelos novos no gold seguem o padrão dos vizinhos (`config`, comentário de cabeçalho explicando a regra, `schema.yml` com descrição e testes `not_null`/`unique` na chave).
- dbt: não há dbt local; validar pelo container da VPS no target dev (script dado no contrato). Build completo no fim de cada tarefa dbt: esperado ERROR=0 e os mesmos avisos de antes.
- Backend: `cd backend && docker compose -f docker-compose.test.yml up -d --wait && .venv/bin/pytest -q`.
- Banco real só leitura (`bancos.conectar("datacore")`). Nunca `.env` nem `admin.toml`.

## Review Focus

- Cartão de item abandonado (banco nulo) não pode aparecer em nenhuma tabela (Tasks 2).
- Estorno no cartão (entrada) abate o mês, não vira gasto negativo isolado (Task 2).
- Lote do Tiny já todo pago não aparece como dívida; lote parcialmente pago mostra só o aberto (Task 3).
- `investimentos_diario` rodado duas vezes no mesmo dia não duplica linha (Task 4).
- P2 continua casando saída que não é tarifa (Task 5).

---

### Task 1: `gold.custo_bancario_mensal`

**Files:** Create `analytics/models/gold/custo_bancario_mensal.sql`; Modify `analytics/models/gold/schema.yml`; Create `analytics/tests/custo_bancario_fecha_com_o_silver.sql`.

- [ ] Teste singular: por mês, `sum(valor)` do modelo = soma de `abs(valor)` em `stg_movimentos_banco` (lado pagar, `natureza = 'tarifa'` ou (`natureza = 'imposto'` e regra IOF)), tolerância 0,01. A regra IOF é a mesma que `backend/app/core/conciliacao_sql.py` usa (`REGRA_IOF`) — ler de lá o texto.
- [ ] Modelo: mês × banco × `tipo_custo` (`tarifa_conta`, `tarifa_cartao` = categoria Credit card fees, `juros` = Interests charged, `iof`), `movimentos`, `valor` (positivo). Chave única (mes, banco, tipo_custo).
- [ ] Build completo dev; conferir no dev que dez/25–dez/26 tem os 4 tipos com valores plausíveis (IOF ~R$ 6 mil/12 meses, tarifa cartão ~R$ 11 mil).
- [ ] Commit `feat(dbt): custo bancario mensal por banco e tipo`.

### Task 2: `gold.cartao_posicao` e `gold.cartao_gastos_mensal`

**Files:** Create os dois modelos; Modify `schema.yml`; testes singulares conforme abaixo.

- [ ] Testes: nenhum cartão fora de item escolhido (nos dois modelos); `cartao_gastos_mensal` fecha com as transações CREDIT `externo` cruas do mês (saída − estorno) por cartão.
- [ ] `cartao_posicao`: um por cartão vigente (conta `tipo='CREDIT'` de item escolhido): banco, nome, limite, disponível, usado (= limite − disponível), pct_usado, vencimento da fatura, lido_em.
- [ ] `cartao_gastos_mensal`: mês × conta × `categoria_pluggy` (nula vira `sem_categoria`): `compras`, `valor` (saídas − estornos), `maior_estabelecimento` (contraparte/descrição de maior valor do grupo).
- [ ] Build completo dev; commit `feat(dbt): posicao e gastos dos cartoes`.

### Task 3: `gold.divida_posicao`

**Files:** Create o modelo; Modify `schema.yml`; teste singular.

- [ ] Ler `analytics/models/gold/fato_contas_pagar.sql` (regra do lote / `mes_dre`) e reutilizar a mesma definição de lote (de preferência pelo próprio `fato_contas_pagar`, não copiando a regra).
- [ ] Testes: lote todo pago não aparece; saldo de `tiny_parcelamento` = soma do saldo aberto do lote; `extrato_giro` com `parcelas_restantes >= 0`.
- [ ] Modelo com as três origens do spec (colunas exatas do spec). Conferir no dado real a sobreposição Itaú Tiny × PARCELA GIRO; registrar a conclusão no cabeçalho do modelo e preencher `sobrepoe_tiny`.
- [ ] Build completo dev; commit `feat(dbt): posicao da divida por origem`.

### Task 4: `gold.investimentos_posicao` e `gold.investimentos_diario`

**Files:** Create os dois modelos; Modify `schema.yml`.

- [ ] `investimentos_posicao` (table): saldo > 0, item escolhido, colunas do spec.
- [ ] `investimentos_diario` (`materialized='incremental'`, `unique_key=['investimento_id','data_posicao']`, `incremental_strategy='merge'` ou `delete+insert`): uma linha por investimento e data de posição; teste `unique` na combinação.
- [ ] Rodar o build dev duas vezes seguidas e provar que a contagem não muda; commit `feat(dbt): posicao e historico diario dos investimentos`.

### Task 5: P2 não casa tarifa

**Files:** Modify `backend/app/core/conciliacao.py` e/ou `conciliacao_sql.py`; Test `backend/tests/test_conciliacao_regra.py` (ou o que cobre P2).

- [ ] Testes: saída `natureza='tarifa'` com título de mesmo valor e data → sem casamento; saída `outros` igual → continua P2.
- [ ] Implementar no ponto onde o P2 filtra candidatos.
- [ ] Suíte backend verde; medir no banco real (só leitura, se der) quantos P2 de tarifa sumiriam; commit `fix(conciliacao): provavel nao casa tarifa com titulo`.
