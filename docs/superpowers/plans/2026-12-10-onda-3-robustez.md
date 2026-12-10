# Onda 3, resto — robustez Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O dbt deixa de travar por data digitada errada, a classificação e os alertas do banco param de errar nos casos medidos em 10/12, a fila do dia fica rápida e a aba Caixa mostra rótulos certos.

**Architecture:** Mudanças pequenas e independentes em `analytics/` (dbt), `backend/app/core/` e `frontend/src/pages/`. Sem migration. Cada tarefa é um commit.

**Tech Stack:** dbt-core 1.12 + Postgres; FastAPI + SQLAlchemy (pytest contra `docker-compose.test.yml`); React + TS (vitest).

**Spec:** `docs/superpowers/specs/2026-12-10-onda-3-robustez-design.md`

## Global Constraints

- Português do Brasil em código, comentário, commit. Repo público: nada de CNPJ, nome de cliente/fornecedor ou pessoa em código, teste ou doc (use dados fictícios).
- dbt: validar com `cd analytics && dbt build --target dev` (**build completo**; parcial com `--select` falha teste de fechamento por upstream defasado). Nunca `--target prod` localmente.
- Backend: `cd backend && docker compose -f docker-compose.test.yml up -d --wait && .venv/bin/pytest -q`.
- Frontend: `cd frontend && npx vitest run && npx tsc -b --noEmit` (3 erros de tipo pré-existentes em `Radio.test.tsx` e `Inadimplencia.test.tsx:531,542` e a falha "mudar qualquer filtro volta para a página 1" são antigos — não corrigir, não piorar).
- Banco real só leitura: `import bancos; bancos.conectar("datacore")`. Nunca ler `.env` nem `admin.toml`.
- `git add` por caminho, nunca `-A`.

## Review Focus

- Build manual depois das 21h de SP: `hoje_sp()` não pode deixar passar como "não futura" uma data de amanhã em SP (Task 1 testa com hoje_sp()+1).
- Hook com zero avisos: `nos_com_aviso` tem de ser `[]` válido em JSON, não vírgula sobrando (Task 2).
- Descrição `TARIFA` em **entrada** (estorno de tarifa) não pode virar `tarifa`: a regra é só `lado = pagar` (Task 3).
- Par recorrente: o primeiro mês de uma duplicidade real (sem histórico) continua sendo alerta (Task 4).
- Fila: empresa sem telefone/e-mail no título aberto mais novo continua com contato nulo, sem erro de array 2-D (Task 6).

---

### Task 1: Data futura avisa; data absurda trava (A1)

**Files:**
- Create: `analytics/macros/hoje_sp.sql`
- Create: `analytics/tests/regra_datas_futuras_absurdas.sql`
- Modify: `analytics/tests/regra_datas_nao_sao_futuras.sql`

**Interfaces:**
- Produces: macro `{{ hoje_sp() }}` → expressão SQL `((now() AT TIME ZONE 'America/Sao_Paulo')::date)`.

- [ ] **Step 1:** Criar `hoje_sp()`. Trocar `current_date` por `{{ hoje_sp() }}` em `regra_datas_nao_sao_futuras.sql` e mudar para `config(severity='warn')`, atualizando o comentário (por que warn: em 09/12 uma liquidação de amanhã pulou 23 modelos em 4 builds).
- [ ] **Step 2:** Criar `regra_datas_futuras_absurdas.sql` (severity error): as mesmas 4 uniões, condição `> {{ hoje_sp() }} + 30`.
- [ ] **Step 3:** Provar no dev: com o banco de hoje os dois passam (`dbt build --target dev` sem ERROR nos dois testes). Rodar `dbt compile -s regra_datas_futuras_absurdas` e conferir o SQL gerado com `+ 30`.
- [ ] **Step 4:** Commit `fix(dbt): data futura vira aviso e so data absurda trava o build`.

### Task 2: Aviso com nome (A2)

**Files:**
- Modify: `analytics/macros/registrar_execucao.sql`
- Modify: `frontend/src/pages/importacoes/HistoricoDeExecucoes.tsx` (+ onde `descreverContagens` mora)
- Test: o teste de `descreverContagens`/`HistoricoDeExecucoes` existente (procurar `*.test.ts*` ao lado)

**Interfaces:**
- Produces: `contagens.nos_com_aviso: string[]` gravado só em `dbt_build`.

- [ ] **Step 1:** No macro, coletar `r.node.name` dos `warn` e gravar `"nos_com_aviso": [..]` no JSON de `contagens` (nomes entre aspas duplas; lista vazia = `[]`). `dbt compile` para conferir que o SQL gerado é JSON válido com 0 e com N nomes (testar o laço com `jinja` à mão se preciso).
- [ ] **Step 2: teste do front que falha:** execução com `contagens: {avisos: 2, nos_com_aviso: ["teste_a", "teste_b"]}` → o texto "2 avisos" tem `title` contendo `teste_a, teste_b`. Sem `nos_com_aviso` (execuções antigas) → sem `title`.
- [ ] **Step 3:** Implementar; vitest verde.
- [ ] **Step 4:** Commit `feat(importacoes): nome dos nos com aviso do dbt`.

### Task 3: Tarifa do Santander não é imposto (A3)

**Files:**
- Modify: `analytics/seeds/natureza_movimento.csv`
- Modify: `backend/app/core/conciliacao_sql.py` (`NATUREZA_DO_MOVIMENTO`) — ler como ela usa o seed antes de mudar; se lê o seed do banco, nada a espelhar.
- Test: `analytics/tests/tarifa_nao_e_imposto.sql` (novo); teste backend em `backend/tests/test_conciliacao_regra.py` se a regra existir em Python/SQL do backend.

- [ ] **Step 1:** Teste dbt singular: nenhum movimento `lado='pagar'` com descrição `ilike 'TARIFA %'` e `natureza <> 'tarifa'` em `stg_movimentos_banco`. Rodar no dev: FAIL (247 linhas).
- [ ] **Step 2:** Linha no seed com ordem **15** (antes de `Taxes`/IOF): `15,pagar,descricao,TARIFA %,tarifa,descricao TARIFA (Pluggy rotula tarifa de titulo vencido como IOF)`. Espelhar no backend se a regra estiver duplicada lá, com teste.
- [ ] **Step 3:** `dbt build --target dev` verde; backend pytest verde.
- [ ] **Step 4:** Commit `fix(bancos): tarifa rotulada como IOF pela Pluggy volta a ser tarifa`.

### Task 4: Saídas fora do padrão — par recorrente, vírgula, fuso (A4, A5, A7 duplicidade)

**Files:**
- Modify: `analytics/models/gold/saidas_fora_do_padrao.sql` (`:29,61,84,101,119,138-139,164-228,243,256`)
- Modify: `analytics/tests/saidas_fora_do_padrao_coerentes.sql`
- Create: `analytics/tests/saidas_razao_com_virgula.sql`

- [ ] **Step 1: testes que falham:**
  - `saidas_razao_com_virgula`: `select * from saidas_fora_do_padrao where explicacao ~ '\d\.\d×'` → hoje 9 linhas.
  - `saidas_fora_do_padrao_coerentes`: para `tipo='duplicidade'`, juntar o movimento e o relacionado em `stg_movimentos_banco` e falhar se chave (`coalesce(contraparte_raiz, contraparte_documento)`) difere, valor difere, relacionado não é anterior (`r.data > m.data or (r.data = m.data and r.transacao_id >= m.transacao_id)`) ou distância > 7 dias.
  - Teste singular `saidas_duplicidade_sem_par_recorrente`: nenhuma duplicidade cuja (chave, valor) teve 2+ saídas no mesmo dia em 2+ meses anteriores → hoje 3 linhas.
- [ ] **Step 2:** No modelo: razão com `replace(to_char(round(x,1),'FM9990.0'),'.',',')`; `current_date` → `{{ hoje_sp() }}`; na duplicidade, excluir o par quando a (chave, valor) for par recorrente (definição acima).
- [ ] **Step 3:** `dbt build --target dev` verde; conferir no dev que sobram 15 alertas e nenhum de duplicidade da corretora.
- [ ] **Step 4:** Commit `fix(dbt): duplicidade ignora par que se repete todo mes e razao com virgula`.

### Task 5: Classificação rápida e testes que provam (A6, A7, A8)

**Files:**
- Modify: `analytics/models/silver/stg_movimentos_banco.sql` (`config(materialized='table')`; `:45` `sum`→`max` em `provavel_valor`)
- Modify: `analytics/models/silver/stg_movimentos_classificados.sql:62-71,90-91` (`greatest(cc.valor_titulo, 0)` no peso)
- Modify: `analytics/models/silver/stg_contraparte_categoria.sql:30` (`coalesce(situacao,'') <> 'cancelada'`)
- Modify: `analytics/tests/semana_pelo_banco_fecha.sql`
- Create: `analytics/tests/stg_movimentos_classificados_reparte_fecha.sql`

- [ ] **Step 1:** Medir antes: `time dbt build --target dev -s stg_movimentos_banco+` (anotar).
- [ ] **Step 2:** Testes: `reparte_fecha` (por `transacao_id`, `abs(sum(valor) - abs(valor do movimento)) > 0.01` ou alguma parte `< 0` falha); `semana_pelo_banco_fecha` passa a comparar a variação semanal com `operacao.pluggy_transacoes` cru (contas BANK escolhidas — usar a mesma fonte/regra de `operacao.itens_escolhidos`/`contas_bancarias` que o silver usa, `date_trunc('week', data)`, tolerância 0,01).
- [ ] **Step 3:** Aplicar as 4 mudanças de modelo.
- [ ] **Step 4:** `dbt build --target dev` completo verde; medir de novo (esperado: classificação em segundos, não 210 s). Registrar os dois tempos no commit.
- [ ] **Step 5:** Commit `perf(dbt): movimentos do banco como tabela e testes de fechamento de verdade`.

### Task 6: Fila do dia sem subconsulta correlata (B1, B2)

**Files:**
- Modify: `backend/app/core/inadimplencia.py:224-225` (nome) e `SQL_FILA` (~`:957-997`)
- Test: `backend/tests/test_inadimplencia_fila.py`, `backend/tests/test_inadimplencia_consultas.py`

- [ ] **Step 1: testes que falham:** `test_nome_vem_do_titulo_com_nome` (título aberto mais novo com `cliente_nome` vazio e um mais antigo com nome → lista e fila trazem o nome do antigo); `test_contato_vem_do_aberto_mais_novo` (dois abertos com fones diferentes → contato do mais novo; sem fone → `None` no fone sem erro).
- [ ] **Step 2:** Nome: `(array_agg(NULLIF(trim(cliente_nome),'') ORDER BY em_aberto DESC, emissao DESC, id DESC) FILTER (WHERE NULLIF(trim(cliente_nome),'') IS NOT NULL))[1]`. Fila: CTE `por_empresa` com `virou_com`, `fone`, `email` (duas agregações separadas, não `array_agg(array[...])`) e `LEFT JOIN`; o `CASE` do motivo calculado uma vez numa CTE e reutilizado no WHERE/ORDER BY.
- [ ] **Step 3:** Toda a suíte backend verde. Medir contra o banco real só leitura (`EXPLAIN ANALYZE` com os params da fila): esperado < 300 ms (antes ~800 ms).
- [ ] **Step 4:** Commit `perf(inadimplencia): fila do dia sem subconsulta correlata e nome nunca vazio`.

### Task 7: Aba Caixa — rótulos (C)

**Files:**
- Modify: `frontend/src/pages/financeiro/BlocoDoCaixa.tsx:231`, `AlertasDeSaida.tsx:23-26,96`, `caixa.ts:156-157`
- Test: os `*.test.tsx` vizinhos

- [ ] **Step 1: testes que falham:** confiança `media` → texto "Média" (`alta`→"Alta", `baixa`→"Baixa", nulo→"—"); contagem com gravidades `["alta","media","baixa"]` → 1 alta, 1 média; mês com resultado nulo → ponto `null` no gráfico.
- [ ] **Step 2:** Implementar.
- [ ] **Step 3:** vitest + tsc sem erro novo.
- [ ] **Step 4:** Commit `fix(caixa): rotulos de confianca, contagem por gravidade e mes sem resultado`.
