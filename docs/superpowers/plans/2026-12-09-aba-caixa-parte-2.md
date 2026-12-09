# Aba Caixa (Parte 2) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A aba Caixa mostra a semana e o mês pelo banco contra o Tiny, o Balancete ganha a visão "pelo banco" e cada alerta de saída abre o extrato.

**Architecture:** Três rotas novas de leitura em `app/core/caixa.py` + `financeiro_caixa.py` (molde da Parte 1). No front, `services/caixa.ts` ganha os tipos; dois blocos novos na `AbaCaixa`; seletor no `AbaBalancete`; `GerenciamentoFinanceiro` passa um filtro inicial para a `AbaBancos`.

**Tech Stack:** FastAPI, SQLAlchemy `text()`, Pydantic, pytest; React + TypeScript, recharts, Vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-09-aba-caixa-parte-2-design.md`

## Global Constraints

- Português; commits do frontend sem acento; `git add` por caminho; repo público (dados fictícios em teste).
- Rotas só `DIRETORIA` e em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` com `DIRETORIA_IDS` (e no conjunto espelho de `tests/test_token_agente.py`).
- Sem gold (tabela ausente, `to_regclass` nulo) → 200 com lista vazia e `dbt_em` como na Parte 1.
- A API só lê e formata: nenhuma conta nova de negócio. Números vêm como estão no gold.
- Design system: só classes que existem em `frontend/tailwind.config.js` (texto: `text-conteudo`, `text-conteudo-heading`, `text-conteudo-muted`, `text-conteudo-faint`, `text-danger`, `text-success`…); sem hex, sem paleta crua; `prettier --check` limpo nos arquivos tocados.
- Falha de rede de cada bloco = `Alert variant="danger"` só naquele bloco.
- Datas em Brasília pelos helpers existentes (`diaEMes` de `lib/datas.ts`, `diaEHora` de `pages/contas/lancarNoTiny.ts`); dinheiro por `formatarMoeda`.
- Gráficos recharts no padrão de `AbaBalancete.tsx` (`useTemaDoGrafico`, `corDaSerie`); ler a skill `dataviz` antes.

## Review Focus

1. Semana: média das 4 anteriores usa só semanas **completas**; com menos de 4 completas, média das que houver, e com 0 nenhuma comparação ("sem histórico"). (Task 2, helper `comparacaoDaSemana`.)
2. Divisão por média zero → "—" no %, nunca `Infinity`/`NaN`. (Task 2.)
3. Mês incompleto e papel provisório sempre visíveis na linha, e fora do gráfico (gráfico só meses completos). (Task 3.)
4. Balancete pelo banco num ano sem dado → mensagem "Sem extrato bancário neste ano." em vez de tabela vazia. (Task 4.)
5. Link do extrato com contraparte nula → abre só com a data. (Task 5.)

---

### Task 1: Rotas semana, mês e realizado

**Files:**
- Modify: `backend/app/core/caixa.py`, `backend/app/api/endpoints/financeiro_caixa.py`, `backend/app/core/security.py`, `backend/tests/test_token_agente.py`, `backend/tests/test_financeiro_caixa.py`
- Create: `docs/para-o-hsos/2026-12-09-aba-caixa-parte-2.md`

**Interfaces:**
- Produces (JSON):
  - `GET /financeiro/caixa/semana` → `{ semanas: [SemanaPeloBanco], dbt_em }`, mais nova primeiro. `SemanaPeloBanco` = todas as colunas de `gold.semana_pelo_banco` (datas ISO, numéricos como number|null, contagens int|null).
  - `GET /financeiro/caixa/mes` → `{ meses: [MesPeloBanco], dbt_em }`, mais novo primeiro. `MesPeloBanco` = todas as colunas de `gold.caixa_x_competencia_mensal`.
  - `GET /financeiro/caixa/realizado?ano=AAAA` (ano obrigatório, 2000–2100) → `{ linhas: [{ mes: date, lado: "entrada"|"saida", linha_dre: str, valor: number, movimentos: int, mes_completo: bool }], dbt_em }` — `sum(valor)`, `sum(movimentos)`, `bool_and(mes_completo)` agrupados por `(mes, lado, linha_dre)` do ano, ordenados por mes, lado, linha_dre.

- [ ] **Step 1: Testes que falham** (fixture de gold no molde da Parte 1; para `semana_pelo_banco` e `caixa_x_competencia_mensal` a fixture cria **todas** as colunas do gold real, com os tipos dele, porque o modelo Pydantic declara todas):
  - `test_semana_ordem_e_campos`: 3 semanas → mais nova primeiro, `semana_completa` e `pago_sem_tiny_valor` presentes.
  - `test_mes_ordem_e_marcas`: 2 meses → mais novo primeiro, `mes_completo`, `papel_provisorio`, `diferenca_resultado` presentes.
  - `test_realizado_agrega_por_linha`: duas linhas de origem diferente no mesmo (mes, lado, linha_dre) → uma linha com a soma; outro ano fica fora.
  - `test_realizado_ano_invalido`: `ano=1999` → 422.
  - `test_sem_gold_parte_2`: tabelas ausentes → 200 e listas vazias nas três.
  - `test_acesso_parte_2`: fora da diretoria → 403; token de agente da diretoria → 200.
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar `semana(db)`, `mes(db)`, `realizado(db, ano)` + modelos Pydantic; rotas no router existente; entradas em `security.py` e no espelho do teste.
- [ ] **Step 4:** Recado HS.OS (formato do `2026-12-09-aba-caixa.md`): as três rotas, campos e quem acessa.
- [ ] **Step 5:** testes do arquivo + `test_agente_capacidades.py` + `test_token_agente.py`; suíte inteira sem regressão.
- [ ] **Step 6: Commit** `feat(financeiro): rotas da semana e do mes pelo banco`.

### Task 2: Bloco "Semana pelo banco"

**Files:**
- Modify: `frontend/src/services/caixa.ts`, `frontend/src/pages/financeiro/caixa.ts`, `frontend/src/pages/financeiro/caixa.test.ts`, `frontend/src/pages/financeiro/AbaCaixa.tsx`, `frontend/src/pages/financeiro/AbaCaixa.test.tsx`
- Create: `frontend/src/pages/financeiro/SemanaPeloBanco.tsx`

**Interfaces:**
- Consumes: Task 1.
- Produces: `fetchSemanaPeloBanco()`, `fetchMesPeloBanco()`, `fetchRealizado(ano)` e os tipos em `services/caixa.ts`; helper `comparacaoDaSemana(semanas: SemanaPeloBanco[]): { ultima: SemanaPeloBanco | null; media: Record<CampoDaSemana, number> | null; corrente: SemanaPeloBanco | null }` em `pages/financeiro/caixa.ts`, com `CampoDaSemana` = `"entradas_clientes" | "saidas_operacionais" | "impostos" | "amortizacao_de_divida" | "importacao" | "dividendos" | "variacao_extrato"`; `variacaoPercentual(atual: number, media: number): number | null` (null se média 0).

- [ ] **Step 1: Testes que falham:**
  - helpers: 6 semanas (1 incompleta + 5 completas) → `ultima` = completa mais nova, `media` = média das 4 seguintes, `corrente` = a incompleta; 2 completas → média de 1; 1 completa → `media` null; `variacaoPercentual(110, 100) === 10`; `variacaoPercentual(5, 0) === null`.
  - `AbaCaixa.test.tsx`: bloco com título "Semana pelo banco", linha "Entradas de clientes" com valor da semana, média e "+10%"; "Pago sem conta no Tiny: 54 · R$ …"; "Recebido sem baixa: 4 · R$ …"; "Alertas: 1 novo · 1 alto"; média nula → "Sem histórico para comparar."; falha da rota → Alert "Não foi possível carregar a semana pelo banco. Tente de novo em instantes." e os outros blocos seguem.
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar. Rótulos das linhas: Entradas de clientes, Saídas operacionais, Impostos, Dívida (amortização), Importação, Dividendos, Variação do extrato. `AbaCaixa` busca a rota ao montar, com erro isolado como os outros blocos. Cabeçalho do bloco: "Semana de DD/MM a DD/MM contra a média das 4 anteriores".
- [ ] **Step 4:** vitest dos arquivos (TZ=UTC e TZ=America/Sao_Paulo), vitest inteiro, `tsc --noEmit`, `npm run lint`, `prettier --check` nos tocados — sem falha nova (pré-existentes: teste "mudar qualquer filtro volta para a página 1"; 3 erros de tsc em Radio.test/Inadimplencia.test; 1 erro de lint em OpenFinance.tsx).
- [ ] **Step 5: Commit** `feat(financeiro): semana pelo banco na aba caixa`.

### Task 3: Bloco "Mês pelo banco × Tiny"

**Files:**
- Create: `frontend/src/pages/financeiro/MesPeloBanco.tsx`
- Modify: `frontend/src/pages/financeiro/AbaCaixa.tsx`, `frontend/src/pages/financeiro/AbaCaixa.test.tsx`, `frontend/src/pages/financeiro/caixa.ts`, `frontend/src/pages/financeiro/caixa.test.ts`

**Interfaces:**
- Consumes: `fetchMesPeloBanco`, `MesPeloBanco` (Task 2).
- Produces: helper `pontosDoMes(meses: MesPeloBanco[]): { rotulo: string; banco: number; papel: number }[]` — só `mes_completo`, últimos 12, ordem cronológica, `rotulo` "MMM/AA" (abreviação de `MESES` em `pages/financeiro/financeiro.ts`), `banco = resultado_caixa`, `papel = resultado_papel_sem_cmv`.

- [ ] **Step 1: Testes que falham:**
  - `pontosDoMes`: 13 meses com o mais novo incompleto → 12 pontos, sem o incompleto, em ordem cronológica.
  - `AbaCaixa.test.tsx`: título "Mês pelo banco × Tiny"; linha de novembro com "Entradas de clientes" e "Receita no Tiny", "Resultado pelo banco" e "Resultado no Tiny (sem CMV)", "Diferença"; selo "mês incompleto" no mês aberto e "papel provisório" onde `papel_provisorio`; texto de qualidade "Saídas: 1% pelo Tiny · 81% por palpite · 9% sem classificação"; falha → Alert "Não foi possível carregar o mês pelo banco. Tente de novo em instantes.".
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar: tabela (um mês por linha, mais novo em cima) + `BarChart` de 12 meses completos (banco × Tiny) + frase fixa: "O banco mostra o dinheiro que entrou e saiu; o Tiny mostra o que foi vendido e gasto no mês. A diferença costuma estar no que ainda vai ser recebido, na dívida e na importação, e no que ainda não foi lançado no Tiny." Selos com `Badge` (`warning` para incompleto e provisório).
- [ ] **Step 4:** verificações como na Task 2.
- [ ] **Step 5: Commit** `feat(financeiro): mes pelo banco contra o tiny na aba caixa`.

### Task 4: Balancete pelo banco

**Files:**
- Modify: `frontend/src/pages/financeiro/AbaBalancete.tsx`, `frontend/src/pages/financeiro/financeiro.ts` (rótulos), um teste existente do balancete ou novo `frontend/src/pages/financeiro/BalancetePeloBanco.test.tsx`
- Create: `frontend/src/pages/financeiro/BalancetePeloBanco.tsx`

**Interfaces:**
- Consumes: `fetchRealizado(ano)` (Task 2).
- Produces: `ROTULO_DA_LINHA_DO_BANCO: Record<string, string>` em `financeiro.ts` com: recebimento_de_clientes "Recebimento de clientes", aplicacao_financeira "Aplicação financeira", cartao "Cartão", estorno "Estorno", sem_classificacao "Sem classificação", amortizacao_de_divida "Amortização de dívida", dividendos "Dividendos", encargos_da_folha "Encargos da folha", equipamentos "Equipamentos", gerais "Gerais", importacao "Importação", impostos "Impostos", impostos_sobre_lucro "Impostos sobre o lucro", impostos_sobre_venda "Impostos sobre a venda", materiais "Materiais", outros_tributos_diretos "Outros tributos diretos", pessoal "Pessoal", sede "Sede", servicos_de_apoio "Serviços de apoio", tarifas_bancarias "Tarifas bancárias"; chave desconhecida → a própria chave com `_` trocado por espaço.

- [ ] **Step 1: Testes que falham:**
  - seletor "Competência / Pelo banco" no Balancete, padrão Competência (o conteúdo atual não muda);
  - "Pelo banco": seções "Entradas" e "Saídas", uma linha por `linha_dre` com rótulo, 12 meses + total, totais por seção; mês com `mes_completo = false` com "(parcial)" no cabeçalho;
  - ano sem linhas → "Sem extrato bancário neste ano.";
  - falha → Alert "Não foi possível carregar o balancete pelo banco. Tente de novo em instantes.".
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar reusando a tabela do `AbaBalancete` (mesmas classes `CELULA`, `COLUNAS`) e o `SeletorDeAno`; busca `fetchRealizado(ano)` só quando "Pelo banco" está ativo e de novo ao trocar o ano.
- [ ] **Step 4:** verificações como na Task 2.
- [ ] **Step 5: Commit** `feat(financeiro): balancete pelo banco`.

### Task 5: "Ver no extrato" nos alertas

**Files:**
- Modify: `frontend/src/pages/financeiro/AbaBancos.tsx`, `frontend/src/pages/GerenciamentoFinanceiro.tsx`, `frontend/src/pages/financeiro/AbaCaixa.tsx`, `frontend/src/pages/financeiro/AlertasDeSaida.tsx`, testes de `AbaBancos`, `AbaCaixa`, `GerenciamentoFinanceiro`

**Interfaces:**
- Produces: `AbaBancos({ filtroInicial }: { filtroInicial?: { de?: string; ate?: string; busca?: string; banco?: string } })` — usado só como estado inicial (montagem); `AlertasDeSaida({ alertas, onVerNoExtrato })` com `onVerNoExtrato(alerta: AlertaDeSaida)`; `AbaCaixa({ onVerNoExtrato })`.

- [ ] **Step 1: Testes que falham:**
  - `AbaBancos` com `filtroInicial={{ de: "2026-11-30", ate: "2026-11-30", busca: "Fornecedora" }}` → primeira chamada do extrato com esses filtros e campos preenchidos;
  - `AlertasDeSaida`: botão "Ver no extrato" por linha chama `onVerNoExtrato` com o alerta;
  - `GerenciamentoFinanceiro`: clicar "Ver no extrato" num alerta troca para a aba Bancos com `de = ate = data` do alerta, `busca = contraparte_nome` e `banco = banco` do alerta; contraparte nula → sem busca.
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar (estado `filtroDoExtrato` no `GerenciamentoFinanceiro`; `key` na `AbaBancos` que muda a cada clique para remontar com o filtro novo).
- [ ] **Step 4:** verificações como na Task 2.
- [ ] **Step 5: Commit** `feat(financeiro): alerta de saida abre o extrato`.

### Task 6: Entrega (controlador)

- [ ] Merge local, `scripts/varrer.sh`, push; deploy `datacore-api` (conferir antes que não há carga rodando) e `datacore-sistema`; rotas novas 401 sem login; "Semana pelo banco" no bundle; conferir as três rotas com dado real só leitura.
