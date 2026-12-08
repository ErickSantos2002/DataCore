# Banco sem Tiny — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dois modelos gold (`banco_sem_tiny`, `banco_sem_tiny_mensal`) com todo movimento do banco sem conta no Tiny, enriquecido para o Midas, e a especificação para o HS.OS.

**Architecture:** só dbt. A natureza vem de um seed de padrões (`natureza_movimento.csv`) aplicado por um modelo intermediário `int_movimentos_banco` (universo da conciliação + natureza + casamento), que os dois gold leem. Nada muda no backend.

**Tech Stack:** dbt-core 1.12 + dbt-postgres.

**Spec:** `docs/superpowers/specs/2026-12-08-banco-sem-tiny-design.md`

## Global Constraints

- Universo = conciliação: contas `BANK` de `operacao.itens_escolhidos`, `classe = 'externo'`, `valor_caixa <> 0`.
- Sem Tiny = sem casamento `forte` na tabela atual de casamentos (última rodada, mesmo velha).
- Janela do detalhe: 180 dias; do mensal: 6 meses completos + o corrente.
- Lotes de carga fora de "lançado depois": `created_at::date` em 05/09/2026, 06/09/2026, 29/09/2026.
- Prioridade: alta = valor ≥ 10.000 ou dias_desde > 45; média = valor ≥ 1.000; baixa.
- Recorrente = mesma contraparte em ≥ 3 dos últimos 6 meses, sem Tiny, no lado.
- Build em `dev` completo antes de `prod`; build prod completo (`dbt build`), nunca parcial.

## Review Focus

1. Movimento com casamento só provável ⇒ está no detalhe, com o título provável. (Task 2, teste `banco_sem_tiny_sem_forte`)
2. Mensal fecha com o detalhe nos meses que a janela cobre inteiros. (Task 3, teste `banco_sem_tiny_mensal_fecha`)
3. Padrão de natureza que bate em dois lados ou duas regras ⇒ a de menor `ordem` ganha, uma linha só. (Task 1, teste unique em `int_movimentos_banco.transacao_id`)
4. Contraparte sem documento ⇒ histórico e categoria nulos, recorrência pela descrição normalizada. (Task 2, conferência no dev)
5. Título de lote de carga ⇒ fora da mediana de dias até lançar. (Task 3, filtro + conferência)

---

### Task 1: Seed de natureza e `int_movimentos_banco`

**Files:** Create `analytics/seeds/natureza_movimento.csv`, `analytics/models/intermediate/int_movimentos_banco.sql` (ou a pasta de intermediários que o projeto usa); Modify `analytics/seeds/schema.yml`, `analytics/models/sources.yml` (se faltar fonte), schema do modelo.

**Interfaces — Produces:** `int_movimentos_banco` (um por `transacao_id`, toda a história): `transacao_id, data, lado ('pagar'|'receber'), valor (>0), banco, descricao, contraparte_nome, contraparte_documento, contraparte_raiz, categoria_pluggy, metodo, natureza, natureza_regra, forte_titulo_id, provavel_titulo_id, provavel_criterio, provavel_valor, rodada_em`.

Seed `natureza_movimento.csv`: `ordem,lado,campo,padrao,natureza,regra` — `campo` ∈ `categoria|descricao|contraparte`, `padrao` em ILIKE. Pelos dados de 08/12: saída — Salary/PAGSAL → folha; Taxes, Income taxes, Tax on financial operations, MINISTERIO DA FAZENDA, ESTADO DE, MUNICIPIO DE, RECEITA → imposto; Bank fees, Credit card fees, Interests charged → tarifa; Loans and financing → divida; receber — `CR COB%` → cobranca_boleto; Income → rendimento; ESTORNO/DEVOL → estorno. Fallbacks no SQL: com documento → fornecedor/cliente; senão outros.

- [ ] Teste: `unique`/`not_null` em `transacao_id`; `accepted_values` em `natureza`, `lado`.
- [ ] Implementar; `dbt build -s natureza_movimento int_movimentos_banco` no dev.
- [ ] Commit `feat(banco-sem-tiny): natureza dos movimentos e base intermediaria`

### Task 2: `gold.banco_sem_tiny`

**Consumes:** `int_movimentos_banco`, `fato_contas_pagar` (`documento_fornecedor, categoria, grupo_dre, data_emissao, valor`), `stg_contas_receber` (`documento_sacado, categoria, data_emissao`).
**Produces:** colunas da spec (§ `gold.banco_sem_tiny`) + `dias_desde, contas_no_tiny_12m, ultima_conta_no_tiny, categoria_sugerida, grupo_dre_sugerido, categoria_sugerida_peso, meses_com_movimento_6m, recorrente, valor_medio_6m, prioridade, conciliacao_rodada_em, ainda_nao_conciliado`.

- [ ] Testes: `unique`/`not_null` `transacao_id`; singular `banco_sem_tiny_sem_forte` (nenhuma linha com casamento forte); `warn` `banco_sem_tiny_conciliacao_recente` (rodada ≤ 3 dias).
- [ ] Implementar; build dev.
- [ ] Commit `feat(banco-sem-tiny): detalhe por movimento com palpites`

### Task 3: `gold.banco_sem_tiny_mensal`

**Produces:** `mes, lado, natureza, movimentos, valor_total, movimentos_sem_tiny, valor_sem_tiny, valor_lancado_depois, mediana_dias_ate_lancar, pct_sem_tiny`.

- [ ] Testes: unique (mes, lado, natureza) via singular; `banco_sem_tiny_mensal_fecha` (valor_sem_tiny = soma do detalhe nos meses inteiros da janela, ±0,01).
- [ ] Implementar ("lançado depois" = forte cujo título tem `created_at::date > data` e fora dos lotes; receber pelo `created_at` de `tiny.contas_receber`); build dev.
- [ ] Commit `feat(banco-sem-tiny): resumo mensal e atraso de lancamento`

### Task 4: Conferência, HS.OS e entrega

- [ ] Build dev completo (`dbt build`) ⇒ ERROR=0. Conferir no dev: total de saídas sem Tiny 90 dias ≈ R$ 1,39 mi; o maior pagamento de fornecedor no topo com `prioridade = alta`; mediana de atraso ≈ 35 dias.
- [ ] Escrever `docs/para-o-hsos/2026-12-08-banco-sem-tiny.md` (colunas, 3 consultas prontas testadas no dev, o que a skill faz).
- [ ] Commit `docs(banco-sem-tiny): spec, plano e especificacao para o HS.OS`
- [ ] Revisão final; merge na main, push, deploy `datacore-dbt`, `dbt build` prod completo; conferir.
