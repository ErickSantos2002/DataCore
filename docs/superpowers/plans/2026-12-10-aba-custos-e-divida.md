# Aba "Custos e dívida" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quatro rotas de leitura sobre o gold da entrega 5 e uma aba nova no Gerenciamento Financeiro que as mostra.

**Architecture:** `app/core/custos.py` (pydantic + SQL sobre o gold, padrão de `app/core/caixa.py`) e `app/api/endpoints/financeiro_custos.py`; no front, `services`/`pages/financeiro/custos.ts` + `AbaCustos.tsx` com um componente por bloco, padrão da aba Caixa.

**Tech Stack:** FastAPI/SQLAlchemy/pytest; React + TypeScript/vitest.

**Spec:** `docs/superpowers/specs/2026-12-10-aba-custos-e-divida-design.md`

## Global Constraints

- Português do Brasil em código, interface e commit. Repo público: dados de teste fictícios (nome de banco como "Itaú"/"Santander" pode; sem CNPJ, sem nome de fornecedor ou pessoa).
- Rotas: prefixo `/financeiro/custos`, `Depends(acesso.DIRETORIA)`, as quatro em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` (`backend/app/core/security.py`) com `DIRETORIA_IDS`.
- Tabela do gold ausente → 200 com lista vazia; toda resposta tem `dbt_em`.
- Aba visível só onde as demais abas de gestão já são (a página é só diretoria); valor `custos`, rótulo `Custos e dívida`, depois de `caixa`.
- Backend: `cd backend && docker compose -f docker-compose.test.yml up -d --wait && .venv/bin/pytest -q -p no:cacheprovider`. Frontend: `cd frontend && npx vitest run` (1 falha pré-existente "mudar qualquer filtro volta para a página 1") e `npx tsc -b --noEmit` (3 erros pré-existentes); apagar `frontend/tsconfig.tsbuildinfo` se aparecer.

## Review Focus

- Gold ainda não criado em prod (dbt não publicado): as quatro rotas respondem vazio e a aba mostra "ainda sem dados do dbt" em cada bloco, sem quebrar.
- Usuário fora da diretoria e token de agente de quem não é diretoria → 403 nas quatro rotas.
- Linha do Tiny com `proximo_vencimento` no passado não aparece como atraso.
- Valores nulos (taxa, vencimento, limite do cartão, pct_usado) mostram "—", não "NaN"/"R$ 0,00".
- Uma rota falhando não derruba os outros blocos.

---

### Task 1: Backend — `app/core/custos.py` e as quatro rotas

**Files:** Create `backend/app/core/custos.py`, `backend/app/api/endpoints/financeiro_custos.py`, `backend/tests/test_financeiro_custos.py`; Modify `backend/app/core/security.py` (lista do agente), o registro de routers (onde `financeiro_caixa` é incluído), e mover/compartilhar `_existe`/`_dbt_em` sem duplicar.

**Interfaces (Produces — o front usa estes nomes):**
- `GET /financeiro/custos/bancario` → `{linhas: [{mes: date, banco: str, tipo_custo: str, movimentos: int, valor: float}], dbt_em}`
- `GET /financeiro/custos/cartoes` → `{cartoes: [{conta_id, banco, nome, limite, disponivel, usado, pct_usado, vencimento_fatura, lido_em}], gastos: [{mes, conta_id, banco, categoria_pluggy, compras, valor, maior_estabelecimento}], dbt_em}`
- `GET /financeiro/custos/divida` → `{dividas: [{divida_id, origem, credor, descricao, saldo, parcela_valor, parcelas_restantes, proximo_vencimento, ultimo_vencimento, estimado, sobrepoe_tiny, lido_em, referencia}], dbt_em}`
- `GET /financeiro/custos/investimentos` → `{posicoes: [{investimento_id, banco, tipo, subtipo, nome, emissor, saldo, taxa, tipo_taxa, vencimento, data_posicao}], diario: [{investimento_id, data_posicao, saldo}], dbt_em}`
- Colunas: conferir os nomes reais em `analytics/models/gold/*.sql` (as listas acima vêm do spec da entrega 5); campo opcional quando a coluna pode ser nula.

- [ ] Testes (padrão de `backend/tests/test_financeiro_caixa.py`): para cada rota — sem a tabela do gold → 200 vazio com `dbt_em`; com tabela criada no teste e linhas fictícias → campos e ordem (bancario e gastos por mês desc; dívida por origem e saldo desc; investimentos por saldo desc; diário por data asc); não diretoria → 403; token de agente de diretoria passa; rotas listadas em `/agente/capacidades`.
- [ ] Implementar; suíte backend completa verde.
- [ ] Commit `feat(financeiro): rotas de custos, cartoes, divida e investimentos`.

### Task 2: Frontend — serviço, aba e blocos Dívida e Cartões

**Files:** Create `frontend/src/pages/financeiro/custos.ts` (tipos + chamadas + formatadores puros + testes `custos.test.ts`), `AbaCustos.tsx`, `DividaDaEmpresa.tsx`, `CartoesDaEmpresa.tsx`, `AbaCustos.test.tsx`; Modify `frontend/src/pages/GerenciamentoFinanceiro.tsx` (ABAS + render).

- [ ] Testes puros em `custos.test.ts`: `rotuloDaOrigem` (`pluggy`→"Banco (Pluggy)", `tiny_parcelamento`→"Parcelamento no Tiny", `extrato_giro`→"Giro pelo extrato"), `rotuloDoTipoDeCusto` (`tarifa_conta`→"Tarifa da conta", `tarifa_cartao`→"Tarifa do cartão", `juros`→"Juros", `iof`→"IOF", `iof_cartao`→"IOF do cartão"), `taxaLegivel(103,'CDI')`→"103% CDI" e nulos → "—", `faixaDeNumeros(...)` (soma investimentos, soma giro pelo extrato, usado/limite dos cartões, custo dos 12 meses mais recentes).
- [ ] Testes de componente (`AbaCustos.test.tsx`, mock das quatro chamadas): faixa de números; tabela da dívida com selos "estimado"/"também no Tiny" e o aviso de não somar; vencimento passado de linha do Tiny com a dica, sem estilo de atraso; cartões com barra de %; bloco vazio mostra "ainda sem dados do dbt"; rota de cartões rejeitada não derruba a dívida.
- [ ] Implementar (estilo e formatação da aba Caixa: ler `AbaCaixa.tsx` e `caixa.ts`); aba "Custos e dívida" depois de "Caixa".
- [ ] vitest + tsc sem falha nova; commit `feat(financeiro): aba custos e divida com divida e cartoes`.

### Task 3: Frontend — blocos Custo bancário e Investimentos

**Files:** Create `CustoBancario.tsx`, `InvestimentosDaEmpresa.tsx`; Modify `AbaCustos.tsx`, `AbaCustos.test.tsx`, `custos.ts`/`custos.test.ts` se precisar.

**Interfaces (Consumes):** `custos.ts` da Task 2 (tipos, chamadas, rótulos).

- [ ] Testes: tabela mês × tipo dos 12 meses mais recentes com total por linha e por coluna, e total por banco; nota "pagamento de fatura não é custo"; investimentos com taxa legível, "—" em nulos, posição DD/MM; com < 7 datas no diário mostra "histórico começa em 10/12/2026" e nenhum gráfico; com ≥ 7 datas, o gráfico aparece (teste pelo papel/rótulo acessível, como os gráficos existentes).
- [ ] Implementar (gráfico no padrão de `GraficosDaVisaoGeral.tsx`/`MesPeloBanco.tsx`).
- [ ] vitest + tsc sem falha nova; commit `feat(financeiro): custo bancario e investimentos na aba custos`.
