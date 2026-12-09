# Aba Caixa (Parte 1) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aba "Caixa" no Gerenciamento Financeiro (só diretoria) com o caixa projetado no topo e os alertas de saída, lendo o gold por duas rotas novas que o Midas também lê.

**Architecture:** `app/core/caixa.py` monta as respostas a partir de `gold.caixa_saldo_inicial`, `gold.caixa_semanal`, `gold.saidas_fora_do_padrao`, `operacao.pluggy_itens` e `operacao.execucoes_job`; `app/api/endpoints/financeiro_caixa.py` expõe `GET /financeiro/caixa/projecao` e `/alertas` com `DIRETORIA`, liberadas ao agente. No front, `services/caixa.ts` + `pages/financeiro/AbaCaixa.tsx` (casca) com `BlocoDoCaixa.tsx`, `AlertasDeSaida.tsx` e a conta pura em `caixa.ts`.

**Tech Stack:** FastAPI, SQLAlchemy `text()`, Pydantic, pytest (Postgres de teste); React + TypeScript, recharts, Vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-09-aba-caixa-parte-1-design.md`

## Global Constraints

- Código, comentários, interface e commits em português do Brasil; commits do frontend sem acento (`frontend/CLAUDE.md`).
- Repo público: sem senha, string de conexão, IP de VPS ou dado de pessoa — nem em teste (nomes/CPF fictícios).
- `git add` por caminho, nunca `-A`.
- Acesso: rotas e aba só `DIRETORIA_IDS` (1, 3, 4); rotas entram em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` com `DIRETORIA_IDS`.
- Nenhuma conta de negócio nova: o caixa e os alertas vêm prontos do gold; a API só lê e formata.
- Pessimista = `saldo_projetado_conservador`; provável = `saldo_projetado`.
- `dbt_em` = fim da última execução com `resultado = 'sucesso'` de `job = 'dbt_build'` em `operacao.execucoes_job`.
- Sem gold (tabela ausente ou vazia) → resposta vazia coerente, nunca 500.
- Banco "não lido hoje" = `atualizado_na_pluggy` nulo ou com data (horário de Brasília) anterior a hoje.
- Falha de rede é `Alert variant="danger"` no fluxo da aba, não toast.
- Gráficos com recharts no padrão de `GraficosDaVisaoGeral.tsx`; ler a skill `dataviz` antes de escrever o gráfico.

## Review Focus

1. Saldo nulo (banco parado > 3 dias) → motivo no lugar do número, sem aviso de mínimo, gráfico de fluxo acumulado sem linha do mínimo. (Task 2, teste `saldo nulo`.)
2. `semana_abaixo_do_piso = 0` → "Esta semana…"; `= 3` → "Semana de DD/MM…"; nulo → nenhum aviso (0 não é falso). (Task 2, helper `textoDoMinimo`.)
3. Gold ausente (dbt nunca rodou no ambiente) → 200 com listas vazias e campos nulos. (Task 1, `test_sem_gold`.)
4. Banco lido ontem às 23h (Brasília) visto hoje à 01h → destacado como não lido hoje, mesmo com menos de 24 h. (Task 2, `naoLidoHoje`.)
5. Nenhum alerta → "Nenhuma saída fora do padrão."; filtro "só altas" sem altas → mesma mensagem. (Task 3.)

---

### Task 1: API do caixa

**Files:**
- Create: `backend/app/core/caixa.py`, `backend/app/api/endpoints/financeiro_caixa.py`, `backend/tests/test_financeiro_caixa.py`, `docs/para-o-hsos/2026-12-09-aba-caixa.md`
- Modify: `backend/app/api/endpoints/__init__.py`, `backend/app/main.py` (`include_router(..., dependencies=PROTEGIDO)`), `backend/app/core/security.py` (duas entradas com `DIRETORIA_IDS`)

**Interfaces:**
- Produces (JSON):
  - `GET /financeiro/caixa/projecao` → `{ saldo: { saldo_inicial: number|null, saldo_lido_em: datetime|null, saldo_motivo: str|null, bancos_somados: str|null, piso_sugerido: number|null, semanas_de_extrato: int|null } | null, semanas: [{ semana: int, inicio_semana: date, fim_semana: date, entrada_total: number, saida_total: number, fluxo_acumulado: number, fluxo_acumulado_conservador: number, saldo_projetado: number|null, saldo_projetado_conservador: number|null, confianca: str|null }], semana_abaixo_do_piso: int|null, bancos: [{ banco: str, atualizado_em: datetime|null }], dbt_em: datetime|null }`
  - `GET /financeiro/caixa/alertas` → `{ alertas: [{ alerta_id: str, tipo: str, gravidade: "alta"|"media"|str, data: date, valor: number, contraparte_nome: str|null, banco: str|null, natureza: str|null, explicacao: str, tem_conta_no_tiny: bool|null }], dbt_em: datetime|null }` — ordem: `gravidade = 'alta'` primeiro, depois `data` desc.
  - `bancos`: itens escolhidos de `operacao.pluggy_itens` não removidos (mesmo filtro de "escolhidos" que `SQL_BANCOS_PARADOS` em `app/core/lancar_no_tiny.py` usa), ordenados por banco.

- [ ] **Step 1: Testes que falham** em `test_financeiro_caixa.py` (fixture cria `gold.caixa_saldo_inicial`, `gold.caixa_semanal`, `gold.saidas_fora_do_padrao` só com as colunas usadas, no molde de `gold_banco_sem_tiny` em `tests/test_lancar_no_tiny.py`):
  - `test_projecao_devolve_saldo_semanas_e_minimo`: 1 linha de saldo (287000, piso 593000) e 3 semanas com `semana_abaixo_do_piso = 0` → `semana_abaixo_do_piso == 0`, 3 semanas ordenadas por `semana`, `saldo["piso_sugerido"] == 593000`.
  - `test_projecao_saldo_nulo`: `saldo_inicial` nulo e `saldo_motivo = "Santander sem leitura há mais de 3 dias"` → `saldo_projetado` nulo nas semanas, `fluxo_acumulado` preenchido, motivo devolvido.
  - `test_bancos_com_leitura`: dois itens escolhidos (um removido fica fora) → `bancos` com nome e `atualizado_em`.
  - `test_dbt_em`: duas execuções `dbt_build` (a mais nova `falha`) → `dbt_em` é o `fim` da de sucesso.
  - `test_alertas_ordem`: média de 30/11, alta de 07/11, alta de 30/11 → ordem alta 30/11, alta 07/11, média 30/11.
  - `test_sem_gold`: tabelas gold ausentes → 200 nas duas rotas, `saldo is None`, `semanas == []`, `alertas == []`.
  - `test_acesso`: usuário fora de `DIRETORIA_IDS` → 403; token de agente de pessoa da diretoria → 200 (seguir o padrão de `tests/test_agente_capacidades.py`; se esse teste percorre a tabela de rotas, garantir que as duas rotas novas passam nele).
- [ ] **Step 2:** `cd backend && .venv/bin/pytest tests/test_financeiro_caixa.py -q` → falham.
- [ ] **Step 3:** Implementar `projecao(db) -> ProjecaoDoCaixa` e `alertas(db) -> AlertasDeSaida` em `app/core/caixa.py` (modelos Pydantic com os campos acima; ausência de tabela detectada por `to_regclass('gold.x') IS NULL`, não por exceção). Router `prefix="/financeiro/caixa"`, `dependencies=[Depends(acesso.DIRETORIA)]`, no molde de `financeiro_conciliacao.py`.
- [ ] **Step 4:** Recado HS.OS no formato de `docs/para-o-hsos/2026-12-09-lancar-no-tiny.md`: as duas rotas, campos, quem acessa, e que pessimista = `saldo_projetado_conservador`.
- [ ] **Step 5:** testes passam; suíte inteira sem regressão.
- [ ] **Step 6: Commit** `feat(financeiro): rotas do caixa projetado e alertas de saida`.

### Task 2: Aba Caixa — bloco do caixa projetado

**Files:**
- Create: `frontend/src/services/caixa.ts`, `frontend/src/pages/financeiro/caixa.ts`, `frontend/src/pages/financeiro/caixa.test.ts`, `frontend/src/pages/financeiro/AbaCaixa.tsx`, `frontend/src/pages/financeiro/BlocoDoCaixa.tsx`, `frontend/src/pages/financeiro/AbaCaixa.test.tsx`
- Modify: `frontend/src/pages/GerenciamentoFinanceiro.tsx` (entrada `{ valor: "caixa", rotulo: "Caixa" }` em `ABAS`, **depois** de "Conciliação", e o render da aba)

**Interfaces:**
- Consumes: Task 1 (JSON acima).
- Produces: `fetchProjecaoDoCaixa(): Promise<ProjecaoDoCaixa>`, `fetchAlertasDeSaida(): Promise<AlertasDeSaida>` em `services/caixa.ts` (tipos espelhando o JSON). Helpers puros em `pages/financeiro/caixa.ts`:
  - `textoDoMinimo(semana: number | null, semanas: SemanaDoCaixa[]): string | null` → `0` → `"Esta semana já fica abaixo do mínimo no cenário pessimista"`; `n > 0` → `"A semana de DD/MM fica abaixo do mínimo no cenário pessimista"` (DD/MM de `inicio_semana` dessa semana); `null` → `null`.
  - `naoLidoHoje(atualizadoEm: string | null, agora: Date): boolean` — compara a **data em Brasília** (`America/Sao_Paulo`).
  - `pontosDoGrafico(semanas, comSaldo: boolean)` → com saldo: `{ rotulo: "DD/MM", provavel: saldo_projetado, pessimista: saldo_projetado_conservador }`; sem saldo: mesmas chaves com `fluxo_acumulado` / `fluxo_acumulado_conservador`.
  - `AbaCaixa` busca as duas rotas uma vez ao montar; `AlertasDeSaida` (Task 3) recebe os alertas por prop — nesta task, deixar o lugar com um comentário e renderizar nada.

- [ ] **Step 1: Testes que falham:**
  - helpers: `textoDoMinimo(0, …)`, `textoDoMinimo(3, …)` com `inicio_semana "2026-12-28"` → "A semana de 28/12 …", `textoDoMinimo(null, …) === null`; `naoLidoHoje("2026-12-09T02:30:00Z", new Date("2026-12-09T04:00:00Z")) === true` (23h30 de 08/12 em Brasília); `naoLidoHoje(null, …) === true`; mesmo dia → `false`.
  - `AbaCaixa.test.tsx` (mock de `services/caixa`):
    - com saldo: mostra "R$ 287 mil"-equivalente formatado por `formatarMoeda`, o mínimo, o aviso "Esta semana já fica abaixo do mínimo no cenário pessimista", e "Santander lido em 07/12" destacado quando o Santander não foi lido hoje; bancos lidos hoje sem destaque.
    - saldo nulo: mostra o `saldo_motivo` no lugar do saldo, a frase "Sem o saldo de hoje não dá para dizer se o caixa fura o mínimo; o gráfico mostra quanto entra e sai somado nas próximas semanas.", nenhum aviso de mínimo.
    - erro de rede → `Alert` "Não foi possível carregar o caixa. Tente de novo em instantes."
    - cabeçalho "Dados montados às HH:MM de DD/MM" a partir de `dbt_em` (Brasília); `dbt_em` nulo → sem cabeçalho.
    - tabela das semanas recolhida por padrão; abrir mostra uma linha por semana.
- [ ] **Step 2:** `cd frontend && npx vitest run src/pages/financeiro/caixa src/pages/financeiro/AbaCaixa` → falham.
- [ ] **Step 3:** Implementar. Gráfico: `LineChart` recharts com as duas linhas e, com saldo, `ReferenceLine` horizontal no `piso_sugerido` rotulada "Mínimo"; sem saldo, sem `ReferenceLine`. Valores no eixo em mil (reusar o formatador da Visão Geral se houver).
- [ ] **Step 4:** `npx vitest run` inteiro, `npx tsc --noEmit`, `npm run lint` — sem falha nova (pré-existentes: teste "mudar qualquer filtro volta para a página 1"; 3 erros de tsc em `Radio.test.tsx` e `Inadimplencia.test.tsx`; 1 erro de lint em `OpenFinance.tsx`). Rodar também com `TZ=UTC` e `TZ=America/Sao_Paulo` os arquivos novos.
- [ ] **Step 5: Commit** `feat(financeiro): aba caixa com o caixa projetado`.

### Task 3: Alertas de saída na aba

**Files:**
- Create: `frontend/src/pages/financeiro/AlertasDeSaida.tsx`
- Modify: `frontend/src/pages/financeiro/AbaCaixa.tsx`, `frontend/src/pages/financeiro/AbaCaixa.test.tsx`

**Interfaces:**
- Consumes: `AlertasDeSaida` (tipo) de `services/caixa.ts` (Task 2).
- Produces: `AlertasDeSaida({ alertas }: { alertas: AlertaDeSaida[] })`.

- [ ] **Step 1: Testes que falham** em `AbaCaixa.test.tsx`:
  - cabeçalho "Alertas de saída" com "2 altos · 1 médio" (singular/plural certos);
  - cada linha mostra gravidade (badge "Alta"/"Média"), data DD/MM, valor, banco e a `explicacao` inteira;
  - filtro "Só altas" esconde as médias; voltar a "Todas" mostra de novo;
  - lista vazia → "Nenhuma saída fora do padrão."; "Só altas" sem altas → mesma mensagem.
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar com os primitivos do design system (`Card`, `Table`, `Badge`, filtro com o componente de segmentado/radio já usado nas abas). Se `AbaBancos` já aceitar uma busca inicial por prop sem refatoração, cada linha ganha o link "ver no extrato" que abre a aba Bancos com a contraparte buscada; se não aceitar, **não** fazer o link e registrar no relatório.
- [ ] **Step 4:** suíte, tsc e lint como na Task 2.
- [ ] **Step 5: Commit** `feat(financeiro): alertas de saida na aba caixa`.

### Task 4: Entrega (controlador)

- [ ] **Step 1:** Merge local na main, `scripts/varrer.sh`, push.
- [ ] **Step 2:** Deploy `datacore-api` e `datacore-sistema` pelo EasyPanel; conferir as rotas no openapi (401 sem login) e a string "Dados montados" no bundle.
- [ ] **Step 3:** Conferir com dado real, só leitura: rodar as consultas SQL de `app/core/caixa.py` contra o `datacore` pelo cadastro (`bancos.conectar`, transação READ ONLY) e comparar com o gold (saldo, 13 semanas, número de alertas); pedir ao Erick para abrir a aba.
