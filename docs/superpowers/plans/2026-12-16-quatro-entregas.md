# Quatro entregas (aviso, Balancete do gold, recebido sem conta, Resultado) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aviso das empresas com possível pagamento no fim da Cobrança; Balancete do Gerenciamento lido do gold (um papel só com o DRE); lista "Recebido sem conta no Tiny" na Contas a Receber; aba "Resultado" com o DRE e a margem por linha.

**Architecture:** Três rotas novas no FastAPI (`/financeiro/balancete` e `/financeiro/resultado` num router novo `financeiro_resultado.py` com a regra em `app/core/resultado.py`; `/contas_receber/recebido-sem-conta` com a regra em `app/core/recebido_sem_conta.py`) e um campo novo em `/inadimplencia/empresas`, todas lendo o gold do dbt ou a CTE da Cobrança. No React, o Balancete passa a buscar o próprio dado e o `montarBalancete` sai. Entram uma aba nova e um bloco novo na Contas a Receber. O dbt muda só nos comentários.

**Tech Stack:** FastAPI + SQLAlchemy `text()`, pytest contra o Postgres de teste (porta 55432, `docker compose -f docker-compose.test.yml up -d --wait` em `backend/`), React + TS + Vitest + Testing Library, Recharts.

**Spec:** `docs/superpowers/specs/2026-12-16-quatro-entregas-design.md`

## Global Constraints

- Código, comentários, interface e commit em português do Brasil. Backend: commit no imperativo, descrevendo o efeito. Frontend: conventional commit **sem acento** (`feat(financeiro): balancete le do gold`).
- Repo público: nada de nome real de cliente ou fornecedor, CNPJ real, senha ou IP em código, teste, script ou doc. Testes usam dados fictícios, e o script de medição imprime só agregados.
- `git add` por caminho, nunca `-A`. Não fazer push.
- Backend: comandos de dentro de `backend/` (`.venv/bin/pytest`). Frontend: de dentro de `frontend/` (`npx vitest run <arquivo>`, `npx tsc -b` com 3 erros pré-existentes, que não podem virar 4, e `npx eslint <arquivos>`, sem erro novo).
- Pré-existente: o teste FE "mudar qualquer filtro volta para a página 1" falha por data. Ignore-o.
- Gold: tabela ausente → resposta 200 vazia/zerada com `dbt_em` (`app.core.gold.existe`, `app.core.gold.dbt_em`).
- `/financeiro/balancete` e `/financeiro/resultado`: dependência `acesso.DIRETORIA` e entrada `DIRETORIA_IDS` em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`. `/contas_receber/recebido-sem-conta`: `acesso.FINANCEIRO` e `PAPEIS_FINANCEIRO` na tabela.
- Parâmetro `ano` das duas rotas da diretoria: `Optional[int] = Query(None, ge=2015, le=2100)`; ausente = ano corrente em `America/Sao_Paulo`. Ele não pode ser obrigatório, porque `test_agente_capacidades` chama a rota sem parâmetro.
- Lista do receber: `lado = 'receber'`, `natureza = 'cliente'`, `data >= INICIO_DA_LISTA` (2026-10-01, de `app/core/lancar_no_tiny.py`).
- Router novo entra com `dependencies=PROTEGIDO` no `main.py` e é reexportado em `api/endpoints/__init__.py`.
- Nenhuma migration. Nenhuma mudança de SQL no dbt (só comentário, Task 5).
- O Balancete só troca de fonte depois de a Task 4 terminar com "sem explicação: 0". Se sobrar diferença, **pare e reporte** ao Erick.

## Review Focus

1. **Paginação do aviso:** com `limite` menor que a lista, `possivel_no_fim` conta as empresas de todas as páginas, e a busca reduz a contagem. Teste na Task 1.
2. **Ano sem nada no gold** (2022, ou o gold vazio no banco de teste): Balancete e Resultado devolvem 12 meses zerados, sem 500 e sem linha de grupo vazia. Teste nas Tasks 3 e 8.
3. **Conta sem categoria (`grupo_dre = 'sem'`) e grupo `10`:** a ordem das linhas é numérica (2 antes de 10), e "SEM CATEGORIA" vem por último. Testes nas Tasks 3 e 5.
4. **Mês futuro e mês em curso no Resultado:** o futuro não entra no total do ano nem ganha margem, e o em curso ganha selo. Teste nas Tasks 8 e 9.
5. **O texto do aviso colide com `/possível pagamento/`**, que o teste da cor já usa. O teste novo busca a frase inteira, e o antigo continua passando. Teste na Task 2.

---

### Task 1: Backend — `possivel_no_fim` na lista da Cobrança

**Files:**
- Modify: `backend/app/core/inadimplencia.py` (`PaginaDeEmpresas`, `pagina_de_empresas`)
- Test: `backend/tests/test_inadimplencia_pago_no_banco.py` (seção "possível pagamento em cor própria")

**Interfaces:**
- Produces: `PaginaDeEmpresas.possivel_no_fim: int = 0`, a quantidade de empresas da lista filtrada (todas as páginas) com `valor_possivel >= valor_vencido`. A rota `/inadimplencia/empresas` o devolve sem mudança no endpoint.

- [ ] **Step 1: Testes que falham.** Com os helpers do arquivo (`contas`, `pagar_no_banco`, `HOJE`):

```python
def test_possivel_no_fim_conta_todas_as_paginas(db, contas, engine):
    # 3 empresas; 2 com o vencido todo coberto por provável; limite=1
    ...
    p = pagina_de_empresas(db, HOJE, busca=None, status=None, faixa=None, incluir_atraso=False,
                           ordenar_por="valor", direcao="desc", limite=1, offset=0)
    assert (p.total, p.possivel_no_fim, len(p.itens)) == (3, 2, 1)

def test_possivel_no_fim_ignora_cobertura_parcial(db, contas, engine):
    # empresa com 2 títulos vencidos e provável em 1 → possivel_no_fim == 0
    ...

def test_possivel_no_fim_segue_a_busca(db, contas, engine):
    # mesmas 2 cobertas; busca pelo nome de uma → possivel_no_fim == 1
    ...
```
E em `test_inadimplencia_api.py::test_lista_filtra_e_ordena`, acrescente `assert "possivel_no_fim" in r.json()`.

- [ ] **Step 2:** `.venv/bin/pytest tests/test_inadimplencia_pago_no_banco.py tests/test_inadimplencia_api.py -q`. Esperado: os novos FAIL.
- [ ] **Step 3: Implementar.** Troque o `SELECT count(*) FROM lista` por `SELECT count(*) AS total, count(*) FILTER (WHERE valor_possivel >= valor_vencido) AS possivel_no_fim FROM lista`. Para a condição não ficar escrita duas vezes, extraia uma constante `COBERTA = "valor_possivel >= valor_vencido"` e monte `COBERTA_NO_FIM` com ela. O comentário cita a spec de 16/12.
- [ ] **Step 4:** mesmos testes, PASS. Rode também `.venv/bin/pytest tests/ -q -k inadimplencia`.
- [ ] **Step 5: Commit** — `git add backend/app/core/inadimplencia.py backend/tests/test_inadimplencia_pago_no_banco.py backend/tests/test_inadimplencia_api.py` · "Conta na lista da Cobrança as empresas com possível pagamento no fim".

### Task 2: Frontend — aviso no topo da lista

**Files:**
- Modify: `frontend/src/services/inadimplencia.ts` (`PaginaDeEmpresas`), `frontend/src/pages/inadimplencia/TabelaDeEmpresas.tsx`, `frontend/src/pages/inadimplencia/AbaCobranca.tsx`, `frontend/src/pages/inadimplencia/servidorFalso.ts` (devolve `possivel_no_fim` calculado como a API)
- Test: `frontend/src/pages/inadimplencia/TabelaDeEmpresas.test.tsx`

**Interfaces:**
- Consumes: `possivel_no_fim` (Task 1).
- Produces: `PaginaDeEmpresas.possivel_no_fim?: number`. Prop nova `possivelNoFim?: number` (padrão 0) em `TabelaDeEmpresasProps`. `AbaCobranca` passa `lista.dado?.possivel_no_fim ?? 0`.

- [ ] **Step 1: Testes que falham** (novo `describe("TabelaDeEmpresas — aviso do possível pagamento")`):
  - `possivelNoFim={5}` → `screen.getByText("5 empresas com possível pagamento no banco, no fim da lista.")`.
  - `possivelNoFim={1}` → `"1 empresa com possível pagamento no banco, no fim da lista."`.
  - sem a prop, e com `0` → `queryByText(/no fim da lista/)` é `null`.
  - o aviso tem a classe `bg-tint-success` (`COR_DO_POSSIVEL_PAGAMENTO`).
  - o teste antigo "empresa toda coberta… ganha cor" continua passando sem edição.
- [ ] **Step 2:** `npx vitest run src/pages/inadimplencia/TabelaDeEmpresas.test.tsx`. Esperado: os novos FAIL.
- [ ] **Step 3: Implementar.** A frase fica entre o cabeçalho do card e a tabela, num `<p role="status">` com `COR_DO_POSSIVEL_PAGAMENTO`, padding e `text-sm`. Sem hex e sem paleta crua (os guardas cobram).
- [ ] **Step 4:** `npx vitest run src/pages/inadimplencia/` (PASS, menos o pré-existente), `npx tsc -b` e `npx eslint src/pages/inadimplencia src/services/inadimplencia.ts`.
- [ ] **Step 5: Commit** — `feat(inadimplencia): aviso das empresas com possivel pagamento no fim da lista`.

### Task 3: Backend — `GET /financeiro/balancete`

**Files:**
- Create: `backend/app/core/resultado.py`, `backend/app/api/endpoints/financeiro_resultado.py`, `backend/tests/test_financeiro_resultado.py`
- Modify: `backend/app/api/endpoints/__init__.py`, `backend/app/main.py`, `backend/app/core/security.py` (`QUEM_PASSA_NAS_ROTAS_DO_AGENTE`: `"/financeiro/balancete": DIRETORIA_IDS`)

**Interfaces:**
- Produces (em `app/core/resultado.py`):
  - `ano_corrente_sp() -> int`; `hoje_sp() -> date` (fuso `America/Sao_Paulo`).
  - `class GrupoDoBalancete(BaseModel): grupo: str; valores: List[float]  # 12`
  - `class AjusteDoBalancete(BaseModel): tipo: Literal["desconsiderada", "outro_grupo", "mes_da_apuracao"]; contas: int; valor: float`
  - `class Balancete(BaseModel): ano: int; vendas: List[float]; servicos: List[float]; saidas: List[GrupoDoBalancete]; parcelado_para_depois: float; ajustes: List[AjusteDoBalancete]; dbt_em: Optional[datetime]`
  - `balancete(db: Session, ano: int) -> Balancete`
- Produces (rota): `router = APIRouter(prefix="/financeiro", tags=["Financeiro — Resultado"], dependencies=[Depends(acesso.DIRETORIA)])`; `GET /balancete` → `Balancete`.

Regras (spec 2.2):
- `vendas`/`servicos`: `receita_vendas`/`receita_servicos` de `gold.dre_mensal` com `ano = :ano`, por `mes_numero`. Mês sem linha = 0.
- `saidas`: `gold.fato_contas_pagar` com `NOT cancelada AND natureza <> 'desconsiderada' AND extract(year FROM mes_dre) = :ano`, `sum(valor)` por `grupo_dre` × mês de `mes_dre`. Ordem: numérica pelo grupo, com `sem` por último. Grupo sem valor no ano não aparece.
- `parcelado_para_depois`: `sum(valor)` com `parcela_de_parcelamento AND NOT cancelada AND extract(year FROM data_emissao) = :ano AND extract(year FROM mes_dre) > :ano`.
- `ajustes` (contas com `mes_dre` no ano, não canceladas), sempre os três tipos e na ordem abaixo, com zero quando não há: `desconsiderada` (`natureza = 'desconsiderada'`); `outro_grupo` (`grupo_dre <> grupo_balancete`); `mes_da_apuracao` (`NOT parcela_de_parcelamento AND mes_dre <> date_trunc('month', data_emissao)`).
- Sem `gold.fato_contas_pagar` ou sem `gold.dre_mensal`: as listas de 12 zeros, `saidas=[]`, ajustes zerados e `dbt_em`.

- [ ] **Step 1: Testes que falham** em `test_financeiro_resultado.py`. Copie o desenho de `test_financeiro_custos.py`: fixture `gold` que cria `gold.fato_contas_pagar (data_emissao date, mes_dre date, grupo_dre text, grupo_balancete text, natureza text, cancelada boolean, parcela_de_parcelamento boolean, valor numeric)` e `gold.dre_mensal` com as colunas que as Tasks 3 e 8 leem. Use os helpers `diretoria`, `_dbt`, `pessoas` e `token`. Testes:
  - `test_balancete_entradas_vem_do_dre`: `vendas[2] == 1000` e `servicos[2] == 300` para uma linha de março.
  - `test_saidas_por_grupo_dre_e_mes_dre`: uma conta emitida em jan com `mes_dre` em mar e `grupo_dre='1'`/`grupo_balancete='8'` cai em `grupo '1'`, índice 2.
  - `test_cancelada_e_desconsiderada_ficam_fora`: nenhuma das duas soma em `saidas`, e o ajuste `desconsiderada` tem `contas == 1`.
  - `test_ordem_numerica_e_sem_por_ultimo`: grupos `'10'`, `'2'` e `'sem'` → `["2", "10", "sem"]`.
  - `test_parcelado_para_depois`: parcela emitida no ano com `mes_dre` no ano seguinte soma, e não entra em `saidas` do ano.
  - `test_ajustes_outro_grupo_e_mes_da_apuracao`: valores e contas de cada tipo.
  - `test_sem_gold_devolve_zerado_com_dbt_em`.
  - `test_ano_padrao_e_o_corrente` (monkeypatch em `resultado.hoje_sp`) e `test_ano_invalido_422` (`ano=1999`).
  - `test_financeiro_leva_403`.
  - `test_agente_capacidades.py` não muda: ele percorre a tabela e passa a cobrir a rota.
- [ ] **Step 2:** `.venv/bin/pytest tests/test_financeiro_resultado.py tests/test_agente_capacidades.py tests/test_protecao.py -q`. Esperado: os novos FAIL.
- [ ] **Step 3: Implementar** `balancete()` (consultas com `text()`, bind `:ano`), o router e o registro em `__init__`/`main` (`include_router(endpoints.financeiro_resultado, dependencies=PROTEGIDO)`). O docstring do módulo diz "um papel só: `fato_contas_pagar` por `mes_dre`/`grupo_dre`, o mesmo do `dre_mensal`" e cita a spec.
- [ ] **Step 4:** mesmos testes e `.venv/bin/pytest -q`, PASS.
- [ ] **Step 5: Commit** — "Expõe o Balancete do gold em /financeiro/balancete".

### Task 4: Medição — tela atual × rota nova (portão da troca)

**Files:**
- Create: `backend/scripts/comparar_balancete.py` (sem dado real, só regra; imprime agregados)
- Modify: `docs/superpowers/specs/2026-12-16-quatro-entregas-design.md` (seção nova "Medição de <data>")

**Interfaces:**
- Consumes: `app.core.resultado.balancete(db, ano)` (Task 3), por uma `Session` sobre `create_engine("postgresql+psycopg://", creator=lambda: bancos.conectar("datacore"))`.
- Produces: saída de texto com quatro blocos e o código de saída 0 se "sem explicação = 0" e as três conferências fecham; 1 se não.

- [ ] **Step 1: Escrever o script.** `python scripts/comparar_balancete.py [ano=2026]`, a partir de `backend/`. Se importar `app.core.resultado` puxar o `app.core.config`, exporte `DATABASE_URL` e `SECRET_KEY` fictícios **no comando** (nunca leia o `.env`). O script tem quatro partes:
  1. **Porte fiel do `montarBalancete`** (copie as regras do TS de hoje, com o comentário "porte da versão de efb9b33"): contas de `tiny.contas_pagar` com `excluida_na_origem_em IS NULL` (`id`, `data_emissao`, `vencimento`, `cliente_nome`, `categoria`, `valor`); lote = (nome cru ou `''`, categoria crua ou `''`, emissão), com ≥ 2 contas e alguma vencendo > 60 dias depois; a parcela vai para o vencimento; o grupo é `^(\d+)` da categoria, senão `outros`; o "vencer depois" segue a regra do TS.
  2. **Por conta**: o lugar da tela (grupo, ano, mês) contra o do gold (`fato_contas_pagar.sk_conta = id`: `grupo_dre` com `sem`→`outros`, `mes_dre`, entra se `NOT cancelada AND natureza <> 'desconsiderada'`). Cada conta que muda de lugar e toca o ano ganha uma causa: `excecao: desconsiderada` · `cancelada` · `excecao: grupo/mes do seed` (`reclassificada` ou `grupo_dre <> grupo_balancete` ou mês da apuração) · `regra: lote fora de divida/imposto` (parcela na tela e não no gold) · `regra: chave do lote normalizada` (parcela no gold e não na tela) · `SEM EXPLICACAO`. Imprime contas e R$ por causa.
  3. **Mês × grupo**: a tabela tela × rota × diferença, e a soma das diferenças por causa, mês a mês. A soma das causas tem de reproduzir a diferença agregada (centavos de tolerância).
  4. **Conferências**: rota × `dre_mensal` (saídas do mês = `impostos_sobre_venda + despesa_operacional + despesa_financeira + amortizacao_de_divida + impostos_sobre_lucro + importacao + dividendos + investimento`, diferença < R$ 0,01 em cada mês); entradas × SQL do `/faturamento/mensal` (igual); "vencer depois" tela × rota (imprime os dois).
- [ ] **Step 2: Rodar** `cd backend && DATABASE_URL=postgresql+psycopg://x@localhost/x SECRET_KEY=<40 caracteres fictícios> .venv/bin/python scripts/comparar_balancete.py 2026`. Esperado (medido em 16/12): saídas da tela ≈ R$ 8,23 mi e da rota ≈ R$ 8,14 mi; causas: seed 10 contas, desconsiderada 1, lote operacional 4; **SEM EXPLICACAO: 0**; rota × DRE = 0; saída 0. Rode também 2025 e 2024, só como informação.
- [ ] **Step 3: Portão.** Se `SEM EXPLICACAO > 0`, ou alguma conferência falhar, **pare aqui** e reporte a tabela ao Erick. Não siga para a Task 5. A causa `regra: lote fora de divida/imposto` conta como explicada (spec 2.4), mas o relato final diz o valor dela.
- [ ] **Step 4: Registrar** na spec, seção "Medição de <data>": a tabela mês × (tela, rota, diferença), as causas com contas e R$, e o resultado das três conferências. Só agregados.
- [ ] **Step 5: Commit** — `git add backend/scripts/comparar_balancete.py docs/superpowers/specs/2026-12-16-quatro-entregas-design.md` · "Mede o Balancete da tela contra o do gold antes da troca".

### Task 5: Frontend — Balancete lê `/financeiro/balancete`

**Files:**
- Create: `frontend/src/services/resultado.ts`, `frontend/src/pages/financeiro/useBalancete.ts`
- Modify: `frontend/src/pages/financeiro/financeiro.ts` (sai `montarBalancete` e os helpers do lote; entra `balanceteDaApi`), `frontend/src/pages/financeiro/AbaBalancete.tsx`, `frontend/src/pages/GerenciamentoFinanceiro.tsx`, `frontend/src/router.tsx` (sai o `ContasPagarProvider` de `/financeiro`, e o comentário do ramo é atualizado)
- Modify (tests): `frontend/src/pages/financeiro/financeiro.balancete.test.ts` (reescrito para `balanceteDaApi`), `frontend/src/pages/GerenciamentoFinanceiro.test.tsx` (bloco "Financeiro — balancete" e os parametrizados de carregamento), `frontend/src/pages/financeiro/BalancetePeloBanco.test.tsx`
- Modify (dbt, só comentário): `analytics/models/gold/fato_contas_pagar.sql`, `analytics/models/gold/dre_mensal.sql`, `analytics/tests/dre_mensal_reconcilia_com_o_balancete.sql`
- Delete: `backend/scripts/comparar_balancete.py`

**Interfaces:**
- Consumes: `Balancete` da Task 3.
- Produces:
  - `services/resultado.ts`: `interface RespostaDoBalancete { ano: number; vendas: number[]; servicos: number[]; saidas: { grupo: string; valores: number[] }[]; parcelado_para_depois: number; ajustes: { tipo: "desconsiderada" | "outro_grupo" | "mes_da_apuracao"; contas: number; valor: number }[]; dbt_em: string | null }` e `fetchBalancete(ano: number): Promise<RespostaDoBalancete>` (`GET /financeiro/balancete`, mesmo `criarHttp` de `services/custos.ts`).
  - `financeiro.ts`: `balanceteDaApi(r: RespostaDoBalancete): Balancete`. O grupo `sem` vira `GRUPO_SEM_CATEGORIA` (`"outros"`). `linhasDeSaida` segue a ordem da API. O resto (`totalEntradasMes`, `saldoMes`, `pontosDoGrafico`, totais) é calculado como hoje. `Balancete` ganha `ajustes` e `dbtEm: string | null`.
  - `useBalancete(ano: number): { dado: Balancete | null; carregando: boolean; erro: string | null }`, com erro "Não foi possível carregar o balancete." e descarte de resposta velha ao trocar de ano (padrão de `useLancarNoTiny`).
  - `AbaBalancete({ ano, onAno })`: o componente busca o próprio dado. A prop `balancete` sai.

- [ ] **Step 1: Caracterização primeiro.** No `GerenciamentoFinanceiro.test.tsx`, troque o fixture do bloco "Financeiro — balancete" (hoje `contasDoBalancete()` pelo contexto) por um `vi.mock("../services/resultado")` cuja resposta produz **as mesmas linhas e os mesmos números**. Os 10 `it` do bloco passam **sem editar nenhuma asserção**. O teste "conta de outro ano ou sem data de emissão não entra" vira "a tela mostra só o ano que a API devolveu", e essa é a única troca de asserção permitida, porque a regra mudou de lugar. Rode e veja falhar (a tela ainda lê o contexto).
- [ ] **Step 2: Testes novos.** `financeiro.balancete.test.ts` reescrito: `balanceteDaApi` mapeia `sem`→`outros` e o mantém por último; o saldo é entradas − saídas por mês; `parceladoParaDepois` vem da API. No `GerenciamentoFinanceiro.test.tsx`: a frase de cada ajuste com valor > 0 (`"R$ 60.000,00 desconsiderados por decisão do Financeiro."`, `"R$ X de contas reclassificadas para outro grupo pelo Financeiro."`, `"R$ X de guias contadas no mês da apuração."`); ajuste zerado não aparece; o rodapé do dbt aparece; a falha da rota mostra `Alert` danger com a frase de erro; a aba Balancete **não** espera mais as contas a pagar (tire o caso `["Balancete", "balancete", () => (estadoPagar.carregando = true)]` do parametrizado e acrescente um que prove que o Balancete abre com `estadoPagar.carregando = true`).
- [ ] **Step 3:** `npx vitest run src/pages/GerenciamentoFinanceiro.test.tsx src/pages/financeiro/`. Esperado: FAIL.
- [ ] **Step 4: Implementar.** `ABAS` do balancete com `usa: []`; `useContasPagar` e `erroDePagar` saem do Gerenciamento; o `ContasPagarProvider` sai do ramo `/financeiro`; `carregando.contasPagar` e o tipo `"contasPagar"` saem. `BalancetePeloBanco.test.tsx` troca `montarBalancete({}, {}, [], 2026)` por `balanceteDaApi` de uma resposta zerada. A frase do parcelamento ("Parcelamentos entram no mês de cada vencimento…") continua.
- [ ] **Step 5: Comentários do dbt.** Nos três arquivos de `analytics/`, troque "o Balancete da tela é por emissão" e "reproduzem a tela" por: "desde 16/12/2026 a tela lê `/financeiro/balancete` (`mes_dre`/`grupo_dre`); as colunas `balancete_*` e este teste são a régua por emissão do Tiny, âncora do fato". Não mexa em SQL. Rode `git diff --stat analytics/` e confira que só mudaram comentários.
- [ ] **Step 6:** apague `backend/scripts/comparar_balancete.py`. A regra velha saiu do front, e o porte dela não fica.
- [ ] **Step 7:** `npx vitest run` (suíte inteira; só o pré-existente falha), `TZ=America/Sao_Paulo npx vitest run src/pages/financeiro src/pages/GerenciamentoFinanceiro.test.tsx`, `npx tsc -b` (3 erros) e `npx eslint src/pages/financeiro src/pages/GerenciamentoFinanceiro.tsx src/router.tsx src/services/resultado.ts`.
- [ ] **Step 8: Commit** — `git add` dos arquivos listados e `git rm backend/scripts/comparar_balancete.py` · `feat(financeiro): balancete le do gold, um papel so com o DRE`.

### Task 6: Backend — `GET /contas_receber/recebido-sem-conta`

**Files:**
- Create: `backend/app/core/recebido_sem_conta.py`, `backend/tests/test_recebido_sem_conta.py`
- Modify: `backend/app/core/lancar_no_tiny.py` (extrai `rodada_do_gold`), `backend/app/api/endpoints/contas_receber.py`, `backend/app/core/security.py` (`"/contas_receber/recebido-sem-conta": PAPEIS_FINANCEIRO`)

**Interfaces:**
- Produces em `lancar_no_tiny.py`: `rodada_do_gold(db: Session) -> Optional[datetime]` (o `coalesce` de hoje), que `lancar_no_tiny()` passa a usar.
- Produces em `recebido_sem_conta.py`:
  - `class TituloProvavelReceber(BaseModel): id: int; valor: float; vencimento: date; cliente: Optional[str]`
  - `class EntradaSemConta(BaseModel)`: os mesmos campos de `SaidaSemConta`, com `titulo_provavel: Optional[TituloProvavelReceber]`.
  - `class RecebidoSemConta(BaseModel): receber: List[EntradaSemConta]; talvez_lancadas: List[EntradaSemConta]; totais: List[TotalDaPrioridade]; conciliacao_rodada_em: Optional[datetime]; bancos_parados: List[BancoParado]`
  - `recebido_sem_conta(db: Session, *, prioridades: list[str]) -> RecebidoSemConta`
- Rota: `GET /contas_receber/recebido-sem-conta?prioridade=` (repetível; padrão `["alta","media"]`; inválida → 422 com a mesma frase do pagar), `dependencies=[Depends(acesso.FINANCEIRO)]`.

- [ ] **Step 1: Testes que falham.** Importe `gold_banco_sem_tiny`, `mov` e `db` de `tests/test_lancar_no_tiny.py`, e use o fixture `titulos` (`tests/semente_titulos.py`, `titulos.receber(valor, vencimento, ...)`) para o título provável em `tiny.contas_receber`. Testes:
  - `test_so_receber_cliente_desde_outubro`: `mov(lado="receber", natureza="cliente")` entra. Ficam fora `natureza="cobranca_boleto"`, `lado="pagar"` e a data `2026-09-30`.
  - `test_padrao_alta_e_media` e `test_inclui_baixa_quando_pedido`.
  - `test_provavel_vai_para_talvez_lancadas_com_cliente`: `titulo_provavel.cliente == "CLIENTE FICTICIO"`.
  - `test_totais_so_de_receber_uma_linha_por_prioridade_pedida`.
  - `test_rodada_e_a_do_gold` (reusa o caso do pagar).
  - `test_rota_financeiro_passa_vendas_leva_403` e `test_rota_prioridade_invalida_422`.
  - `test_lancar_no_tiny.py` inteiro continua verde (é o teste do refactor de `rodada_do_gold`).
- [ ] **Step 2:** `.venv/bin/pytest tests/test_recebido_sem_conta.py tests/test_lancar_no_tiny.py tests/test_agente_capacidades.py -q`. Esperado: os novos FAIL.
- [ ] **Step 3: Implementar.** SQL no molde de `SQL_LISTA` do pagar: `lado = 'receber' AND natureza = 'cliente' AND data >= :inicio_lista AND prioridade IN :prioridades`, `LEFT JOIN tiny.contas_receber r ON r.id = b.casamento_provavel_titulo_id` (`r.cliente_nome AS titulo_cliente`), com a mesma ordenação. O docstring diz que o corte por natureza é a regra de acesso e cita a spec.
- [ ] **Step 4:** mesmos testes e `.venv/bin/pytest -q`, PASS.
- [ ] **Step 5: Commit** — "Lista as entradas de cliente sem conta a receber no Tiny".

### Task 7: Frontend — bloco "Recebido sem conta no Tiny"

**Files:**
- Create: `frontend/src/services/recebidoSemConta.ts`, `frontend/src/pages/contas/RecebidoSemConta.tsx`, `frontend/src/pages/contas/RecebidoSemConta.test.tsx`
- Modify: `frontend/src/pages/contas/lancarNoTiny.ts` (`NATUREZAS` ganha `cliente: "Cliente"`), `frontend/src/pages/ContasReceber.tsx` (`topo: <RecebidoSemConta />`)

**Interfaces:**
- Consumes: a rota da Task 6.
- Produces: `fetchRecebidoSemConta(f: { prioridade: Prioridade[] }): Promise<RecebidoSemConta>`; tipos `ItemRecebido` (como `ItemParaLancar`, com `titulo_provavel?: { id: number; valor: number; vencimento: string; cliente: string | null } | null`) e `RecebidoSemConta`. `sugestaoOuNatureza` passa a aceitar `ItemParaLancar | ItemRecebido` (os campos que lê são os mesmos).

- [ ] **Step 1: Testes que falham** (mock do service, no molde de `LancarNoTiny.test.tsx`):
  - título "Recebido sem conta no Tiny" com "N entradas · R$ X" somando `totais`;
  - linha com data, valor, banco, cliente e documento, e o palpite `"Sugestão: 12.1 Calibração (80%)"`; sem sugestão → `"Cliente"`;
  - "Incluir baixa" refaz a busca com `["alta","media","baixa"]`;
  - "Talvez já lançadas" aparece só com item e mostra o título provável (cliente, valor, vencimento);
  - vazio → "Nenhuma entrada de cliente sem conta no Tiny."; erro → `Alert` danger "Não foi possível carregar as entradas sem conta no Tiny."; banco parado → `Alert` warning;
  - `ContasReceber` renderiza o bloco (em `ContasReceber.test.tsx`, com o service mockado), e `ContasPagar` não.
- [ ] **Step 2:** `npx vitest run src/pages/contas/RecebidoSemConta.test.tsx src/pages/ContasReceber.test.tsx`. Esperado: FAIL.
- [ ] **Step 3: Implementar** com os primitivos e as funções puras de `contas/lancarNoTiny.ts`. Sem filtro de semana (spec 3). O comentário do componente diz por que ele não é o `LancarNoTiny` parametrizado.
- [ ] **Step 4:** os mesmos, `npx vitest run src/pages/contas src/pages/ContasPagar.test.tsx`, `npx tsc -b` e `npx eslint src/pages/contas src/services/recebidoSemConta.ts src/pages/ContasReceber.tsx`.
- [ ] **Step 5: Commit** — `feat(contas): lista recebido sem conta no tiny na contas a receber`.

### Task 8: Backend — `GET /financeiro/resultado`

**Files:**
- Modify: `backend/app/core/resultado.py`, `backend/app/api/endpoints/financeiro_resultado.py`, `backend/app/core/security.py` (`"/financeiro/resultado": DIRETORIA_IDS`)
- Test: `backend/tests/test_financeiro_resultado.py`

**Interfaces:**
- Consumes: `hoje_sp()`, o fixture `gold` (Task 3), que ganha `gold.margem_por_linha_mensal (mes date, tipo text, linha text, receita numeric, cmv numeric, receita_com_custo numeric, quantidade numeric, notas bigint)` e `gold.dim_tempo (data date, dia_util boolean)`.
- Produces:
  - `class MesDoResultado(BaseModel)`: `mes: date`, `mes_numero: int`, as colunas do `dre_mensal` listadas na spec 4 (todas `float`), `estado: Literal["futuro","em_curso","provisorio","fechado","medido"]`, `margem_bruta_pct: Optional[float]`, `margem_pct: Optional[float]`, `ressalvas: List[str]`.
  - `class AnoDoResultado(BaseModel)`: as mesmas somas (receita_bruta, impostos_sobre_venda, receita_liquida, cmv, lucro_bruto, despesa_operacional, resultado_operacional, despesa_financeira, impostos_sobre_lucro, resultado, amortizacao_de_divida, resultado_apos_divida, importacao, dividendos, investimento), `margem_bruta_pct`, `margem_pct`, `inclui_mes_em_curso: bool`, `inclui_provisorio: bool`.
  - `class LinhaDeMargem(BaseModel): tipo: str; linha: str; receita: float; participacao_pct: Optional[float]; cmv: Optional[float]; lucro_bruto_com_custo: Optional[float]; margem_bruta_pct: Optional[float]; cobertura_custo_pct: Optional[float]; quantidade: float; notas: int`
  - `class Resultado(BaseModel): ano: int; meses: List[MesDoResultado]; total_do_ano: AnoDoResultado; margem: List[LinhaDeMargem]; dbt_em: Optional[datetime]`
  - `estado_do_mes(mes: date, mes_lancado: bool, hoje: date, dia_fechamento: Optional[date], folha_anterior: bool) -> str` (pura).
  - `resultado(db: Session, ano: int, hoje: date) -> Resultado`.

Regras (spec 4, iguais às da skill `resultado-mensal`, consulta 1):
- `estado_do_mes`: `futuro` se `not mes_lancado or mes > m`; `em_curso` se `mes == m`; `provisorio` se `mes == m − 1 mês and (hoje < dia_fechamento or not folha_anterior)`; `fechado` se `mes == m − 1 mês`; senão `medido`. Aqui `m` é o 1º dia do mês de `hoje`. `dia_fechamento = min(data) FROM gold.dim_tempo WHERE dia_util AND data >= m + 24 dias`. `folha_anterior = EXISTS tiny.contas_pagar` sem `excluida_na_origem_em`, `categoria LIKE '1.3%'` e `data_emissao` no mês anterior.
- Margens: só quando o estado não é `futuro`; `round(100 * x / receita_liquida, 1)`, nula com receita líquida 0.
- `ressalvas`, nesta ordem e com o texto exato: `cobertura_cmv_pct < 95` → `f"só {round(cobertura)}% da receita de produto tem custo cadastrado: o resultado sai acima do real"`; `cmv_de_outro_ano <> 0` → `"custo da mercadoria de outro ano: lucro aproximado"`; `not tem_fatura_cartao` → `"sem fatura de cartão no Tiny: despesa subestimada"`; `despesa_sem_categoria <> 0` → `"há conta sem categoria no Tiny"`; `valor_reclassificado_nao_confirmado <> 0` → `"há reclassificação ainda não confirmada pelo Financeiro"`. Mês futuro não ganha ressalva.
- `total_do_ano`: soma dos meses não futuros, com as margens sobre as somas.
- `margem`: meses do ano com `mes <= m`, somados por (tipo, linha); `participacao_pct = round(100 * receita / Σreceita, 1)`; em produto, `lucro_bruto_com_custo = receita_com_custo − cmv`, `margem_bruta_pct = round(100 * lucro / receita_com_custo, 1)` e `cobertura_custo_pct = round(100 * receita_com_custo / receita, 1)`; em serviço, `cmv`, lucro, margem e cobertura são nulos. Ordem: receita decrescente.

- [ ] **Step 1: Testes que falham:**
  - `test_estado_do_mes` parametrizado: os cinco estados, incluindo `provisorio` por data (hoje antes do dia de fechamento) e por falta de folha, e `fechado`.
  - `test_resultado_margens_e_ressalvas`: um mês com `receita_liquida=1000`, `lucro_bruto=400` e `resultado=100` → `margem_bruta_pct == 40.0`, `margem_pct == 10.0`; `cobertura_cmv_pct=90` → a 1ª ressalva diz "só 90%"; `tem_fatura_cartao=False` → a ressalva do cartão.
  - `test_mes_futuro_fora_do_total_e_sem_margem`.
  - `test_total_do_ano_marca_mes_em_curso`.
  - `test_margem_por_linha_soma_o_ano_e_servico_sem_margem`: duas linhas de produto em dois meses e uma de serviço → somas, `participacao_pct` e `margem_bruta_pct` sobre `receita_com_custo`; serviço com `margem_bruta_pct is None`.
  - `test_resultado_sem_gold_vazio_com_dbt_em`, `test_resultado_financeiro_leva_403` e `test_resultado_ano_padrao`.
- [ ] **Step 2:** `.venv/bin/pytest tests/test_financeiro_resultado.py tests/test_agente_capacidades.py -q`. Esperado: os novos FAIL.
- [ ] **Step 3: Implementar.** Consulta única ao `dre_mensal` do ano. O estado e as ressalvas são calculados em Python. O comentário aponta para a skill do HS.OS e diz que as duas mudam juntas.
- [ ] **Step 4:** `.venv/bin/pytest -q`, PASS.
- [ ] **Step 5: Commit** — "Expõe o DRE e a margem por linha em /financeiro/resultado".

### Task 9: Frontend — aba "Resultado"

**Files:**
- Create: `frontend/src/pages/financeiro/AbaResultado.tsx`, `frontend/src/pages/financeiro/resultado.ts`, `frontend/src/pages/financeiro/resultado.test.ts`, `frontend/src/pages/financeiro/AbaResultado.test.tsx`
- Modify: `frontend/src/services/resultado.ts` (`fetchResultado`, tipos), `frontend/src/pages/GerenciamentoFinanceiro.tsx` (`ABAS` ganha `{ valor: "resultado", rotulo: "Resultado", usa: [] }` depois de `balancete`, e o `TabsContent`)

**Interfaces:**
- Consumes: `Resultado` (Task 8); `SeletorDeAno`, `RodapeDoDbt`, `GRUPOS_DE_CATEGORIA` e `formatarMoeda` de `financeiro.ts`.
- Produces: `fetchResultado(ano: number): Promise<RespostaDoResultado>` (tipos espelhando a Task 8). Em `resultado.ts`: `LINHAS_DO_DRE: { chave: keyof MesDoResultado; rotulo: string; tipo: "valor" | "subtotal" | "pct" }[]`, na ordem receita bruta, impostos sobre venda, receita líquida, CMV, lucro bruto, margem bruta, despesa operacional, resultado operacional, despesa financeira, impostos sobre lucro, resultado, margem, amortização de dívida, resultado após dívida, e depois o bloco "Abaixo da linha" com importação, dividendos e investimento; `GRUPOS_DA_DESPESA` (chave `despesa_grupo_*` → rótulo de `GRUPOS_DE_CATEGORIA`; `despesa_sem_categoria` → `ROTULO_SEM_CATEGORIA`); `rotuloDoEstado(estado): string | null` ("em curso", "provisório", nulo nos outros); `formatarPct(v: number | null): string` ("—" para nulo, uma casa e vírgula).

- [ ] **Step 1: Testes que falham.**
  - `resultado.test.ts`: ordem e rótulos de `LINHAS_DO_DRE`; `rotuloDoEstado`; `formatarPct(40) === "40,0%"` e `formatarPct(null) === "—"`.
  - `AbaResultado.test.tsx` (service mockado, recharts mockado como em `AbaCustos.test.tsx`): os quatro números do ano; selo "em curso" no cabeçalho do mês e "provisório" no anterior; mês futuro com travessão em todas as linhas; clicar em "Despesa operacional" abre os grupos com os rótulos do plano de contas; a lista de ressalvas mostra "Nov — sem fatura de cartão no Tiny: despesa subestimada"; margem por linha com serviço mostrando "sem custo direto rastreado", e a frase fixa da spec; o rodapé do dbt; a falha mostra `Alert` danger "Não foi possível carregar o resultado."; trocar o ano refaz a busca.
  - `GerenciamentoFinanceiro.test.tsx`: `?aba=resultado` abre a aba, a barra tem "Resultado" depois de "Balancete", e a aba não espera faturamento nem contas a pagar.
- [ ] **Step 2:** `npx vitest run src/pages/financeiro/resultado.test.ts src/pages/financeiro/AbaResultado.test.tsx src/pages/GerenciamentoFinanceiro.test.tsx`. Esperado: FAIL.
- [ ] **Step 3: Implementar.** A tabela segue o desenho compacto do Balancete (`CELULA`, 14 colunas). Os subtotais vão em negrito, e o resultado negativo usa `text-danger`. Só classes de token.
- [ ] **Step 4:** `npx vitest run` (suíte inteira), `TZ=UTC npx vitest run src/pages/financeiro`, `npx tsc -b` e `npx eslint src/pages/financeiro src/services/resultado.ts src/pages/GerenciamentoFinanceiro.tsx`.
- [ ] **Step 5: Commit** — `feat(financeiro): aba resultado com o dre e a margem por linha`.

### Task 10: Fechamento

- [ ] **Step 1:** `cd backend && .venv/bin/pytest -q` e `cd frontend && npx vitest run && npx tsc -b && npx eslint .`. Esperado: só o teste pré-existente falha, `tsc` com os mesmos 3 erros e nenhum erro de lint novo.
- [ ] **Step 2:** `bash scripts/varrer.sh` na raiz. Esperado: saída 0.
- [ ] **Step 3:** Acrescentar à spec a seção "Recado acumulado ao HS.OS": as três rotas novas no agente (`/financeiro/balancete`, `/financeiro/resultado` e `/contas_receber/recebido-sem-conta`) e a sugestão de o Midas ler o estado do mês pela `/financeiro/resultado`. Commit — "Registra o recado acumulado ao HS.OS das quatro entregas".
- [ ] **Step 4: Deploy** (quem integra): `datacore-api` primeiro, depois `datacore-sistema`. Nenhum build de `datacore-dbt` e nenhuma migration. Conferir no navegador, com a diretoria: a Cobrança com o aviso, o Balancete de 2026 (com saídas por volta de R$ 8,14 mi e a frase dos R$ 60 mil desconsiderados), o Resultado de 2026 e, com o financeiro, a Contas a Receber com o bloco novo e o `?aba=balancete` negado.
