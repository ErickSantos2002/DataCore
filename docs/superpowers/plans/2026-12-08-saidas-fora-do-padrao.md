# Saídas fora do padrão — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `gold.saidas_fora_do_padrao`, um alerta por linha, seis tipos, para o Midas.

**Architecture:** só dbt; um modelo gold sobre `stg_movimentos_banco` + `stg_contraparte_categoria`, um CTE por regra, `union all` no fim.

**Tech Stack:** dbt-core 1.12 + dbt-postgres.

**Spec:** `docs/superpowers/specs/2026-12-08-saidas-fora-do-padrao-design.md`

## Global Constraints

- Universo: `stg_movimentos_banco`, `lado = 'pagar'`. Chave da contraparte: raiz do CNPJ ou CPF.
- Regras por contraparte: só com documento; fora naturezas imposto, folha, tarifa, divida, importacao, cartao.
- Janela: movimentos dos últimos 90 dias; histórico até 12 meses.
- Limiares exatamente os da spec (R$ 500, 5 mil, 1 mil, 20 mil; 2×; 1,5×; 7 dias; dia 20).
- Build dev completo antes; prod completo.

## Review Focus

1. Três saídas iguais na semana ⇒ dois alertas, cada um apontando o anterior; `alerta_id` único. (Task 1, unique)
2. DARF da Receita com mesmo valor ⇒ sem alerta de duplicidade. (Task 1, filtro de natureza; conferência)
3. Mediana dos 6 meses de `acima_do_normal` exclui o próprio movimento e usa só os 6 meses ANTERIORES. (Task 1)
4. Natureza esporádica (mediana 0) ⇒ sem `natureza_fora_da_curva`. (Task 2)
5. `recorrente_faltou` some no mês seguinte (só mês corrente). (Task 2)

---

### Task 1: regras por movimento (duplicidade, contraparte_nova, acima_do_normal, pessoa_fisica_alta)

- [ ] Testes no schema: `alerta_id` unique/not_null; `tipo`, `gravidade` accepted_values; singular `saidas_fora_do_padrao_coerentes` (duplicidade com relacionado; alertas de mês sem transacao_id; alertas de movimento com transacao_id).
- [ ] Implementar `analytics/models/gold/saidas_fora_do_padrao.sql` com os 4 CTEs; build dev.
- [ ] Commit `feat(alertas): saidas fora do padrao por movimento`

### Task 2: regras de mês (recorrente_faltou, natureza_fora_da_curva)

- [ ] Adicionar os 2 CTEs; build dev; conferir volumes por tipo.
- [ ] Commit `feat(alertas): recorrente que faltou e natureza fora da curva`

### Task 3: HS.OS e entrega

- [ ] Build dev completo ⇒ ERROR=0. `docs/para-o-hsos/2026-12-08-saidas-fora-do-padrao.md` com consultas testadas.
- [ ] Commit docs; revisão final; merge, push, deploy `datacore-dbt`, build prod completo.
