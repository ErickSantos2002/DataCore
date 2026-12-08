# O mês pelo banco — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `gold.caixa_mensal_realizado` (mês × lado × linha do DRE × origem) e `gold.caixa_x_competencia_mensal` (banco × papel por mês), para o Midas.

**Architecture:** só dbt. A sugestão de categoria por contraparte sai do `banco_sem_tiny` para `silver.stg_contraparte_categoria` (usada pelos dois). O realizado lê `stg_movimentos_banco` + casamentos fortes (repartidos por `valor_titulo`) + o histórico; o comparativo junta o realizado com o `dre_mensal`.

**Tech Stack:** dbt-core 1.12 + dbt-postgres.

**Spec:** `docs/superpowers/specs/2026-12-08-mes-pelo-banco-design.md`

## Global Constraints

- Universo: contas BANK dos itens escolhidos, todas as classes menos `interno`.
- `fatura_cartao` → cartao; `socio` saída → dividendos, entrada → aporte_socio; `aplicacao` → aplicacao_financeira.
- Origem do externo, na ordem: tiny (forte) → categoria_sugerida → natureza → sem_classificacao.
- `cliente` só vira recebimento_de_clientes se a contraparte tem conta a receber no Tiny.
- `mes_completo` = mês terminado E todo banco escolhido com movimento num mês anterior.
- Pares e fórmulas do comparativo: tabela da spec, sem desvio.
- Build dev completo antes; prod `dbt build` completo.

## Review Focus

1. Movimento forte casado com várias contas de linhas diferentes ⇒ repartido, soma = valor do movimento. (Task 2, teste de fechamento)
2. Mês corrente e primeiro mês de cada banco ⇒ `mes_completo = false`. (Task 2, teste singular)
3. Categoria sugerida cujo código não está no seed `categoria_dre` ⇒ cai para natureza, não some. (Task 2, fechamento)
4. Entrada de sócio ⇒ aporte_socio, não abate dividendos. (Task 2, conferência)
5. `resultado_papel_sem_cmv` = `resultado + cmv` do `dre_mensal`. (Task 3, teste singular)

---

### Task 1: `stg_contraparte_categoria` e `banco_sem_tiny` passando a usá-lo

**Produces:** `stg_contraparte_categoria(lado, chave_doc, contas_no_tiny_12m, ultima_conta_no_tiny, categoria_sugerida, categoria_codigo_sugerido, grupo_dre_sugerido, categoria_sugerida_peso)` — a lógica dos CTEs `titulos/por_categoria/historico` do `banco_sem_tiny`, + o código da categoria (`fato_contas_pagar.categoria_codigo`; receber nulo).

- [ ] Mover a lógica; `banco_sem_tiny` faz o join no modelo novo. Teste: unique (lado, chave_doc).
- [ ] `dbt build -s stg_contraparte_categoria+` no dev ⇒ os testes do `banco_sem_tiny` seguem verdes e o total não muda.
- [ ] Commit `refactor(banco-sem-tiny): historico da contraparte em modelo compartilhado`

### Task 2: `gold.caixa_mensal_realizado`

**Produces:** `mes, lado ('entrada'|'saida'), linha_dre, origem, movimentos, valor, mes_completo`.

- [ ] Testes: `caixa_mensal_realizado_fecha_com_o_extrato` (por mês, entradas − saídas = Σ valor_caixa do universo, ±0,01); chave única; `caixa_mensal_realizado_mes_completo` (mês corrente e primeiro mês de algum banco ⇒ false).
- [ ] Implementar; build dev.
- [ ] Commit `feat(caixa): o mes pelo banco, classificado nas linhas do DRE`

### Task 3: `gold.caixa_x_competencia_mensal`

- [ ] Testes: unique `mes`; `caixa_x_competencia_papel_sem_cmv` (= resultado + cmv do dre_mensal); `variacao_saldo` = soma do realizado (entradas − saídas).
- [ ] Implementar os pares da spec; build dev.
- [ ] Commit `feat(caixa): comparativo mensal banco x papel`

### Task 4: Conferência, HS.OS e entrega

- [ ] Build dev completo ⇒ ERROR=0; conferir out/2026 e nov/2026 com números plausíveis.
- [ ] `docs/para-o-hsos/2026-12-08-mes-pelo-banco.md` com consultas testadas no dev.
- [ ] Commit docs; revisão final; merge, push, deploy `datacore-dbt`, build prod completo; recado no clipboard.
