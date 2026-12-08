# Cobrança afinada pela conciliação — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** título a receber com casamento `forte` na conciliação conta como quitado em toda a Inadimplência, e aparece num card "Pago no banco, falta baixar no Tiny".

**Architecture:** a regra entra num lugar só — o CTE `titulos` do `SQL_BASE` em `app/core/inadimplencia.py` ganha um LEFT JOIN com os casamentos da rodada fresca. `quitada` e `liquidacao` passam a considerá-lo, e resumo, lista, safra, indicadores e `sincronizar` herdam sem mudar. Rota nova `GET /inadimplencia/pagos-no-banco` alimenta o card, cortando campos por papel na API.

**Tech Stack:** FastAPI + SQLAlchemy `text()` + Postgres (testes em banco real, `tests/conftest.py`), React + TypeScript + Vitest.

**Spec:** `docs/superpowers/specs/2026-12-08-cobranca-pela-conciliacao-design.md`

## Global Constraints

- Código, comentários, interface e commit em português do Brasil.
- Repo público: dados de teste fictícios; `git add` por caminho, nunca `-A`; rodar `scripts/varrer.sh` antes do push.
- Só casamento `forte` quita. `provavel` só gera aviso.
- Rodada vale se `conciliacao_rodadas.iniciada_em >= now() - interval '3 days'` (constante `FRESCOR_DA_CONCILIACAO_DIAS = 3`).
- "O Tiny ainda não marcou como pago" = situação fora de `QUITADAS_A_RECEBER`.
- Financeiro (não diretoria) NÃO recebe da API: critério, força, descrição/contraparte do extrato, valor do movimento, data da rodada. Diretoria = `usuario.id in DIRETORIA_IDS` (`app/core/security.py`).
- Textos fixos: card "Pago no banco, falta baixar no Tiny"; anotação do ciclo "Pago no banco (falta baixa no Tiny)."; quebra "Promessa para DD/MM/AAAA venceu sem pagamento no Tiny nem no banco."; aviso provável "possível pagamento em DD/MM"; aviso desatualizado para financeiro "Dados do banco desatualizados", para diretoria "Conciliação desatualizada desde DD/MM".
- Sem migration: as tabelas `operacao.conciliacao_*` e `operacao.pluggy_*` já existem (018/019).

## Review Focus

1. Rodada com mais de 3 dias → nenhum título quitado pelo banco; a empresa volta à cobrança e um ciclo novo abre. (Task 1, `test_rodada_velha_nao_quita`)
2. Título `parcial` no Tiny com casamento forte → quitado inteiro (saldo sai do vencido), não só a diferença. (Task 1, `test_parcial_com_casamento_forte_quita`)
3. Casamento cuja transação sumiu de `pluggy_transacoes` → não quita (precisa da data do movimento). (Task 1, `test_casamento_sem_movimento_nao_quita`)
4. Título já `pago` no Tiny e com casamento → não aparece no card (já foi baixado). (Task 3, `test_card_ignora_quem_ja_foi_baixado`)
5. Empresa com um título pago no banco e outro vencido de verdade → continua devedora só pelo segundo; no modal, os dois aparecem, o primeiro marcado. (Task 2, `test_empresa_mista`)

---

### Task 1: Regra "pago no banco" no `SQL_BASE`

**Files:**
- Modify: `backend/app/core/inadimplencia.py` (`params_base`, `SQL_BASE` CTE `titulos` e `t`)
- Create: `backend/tests/semente_conciliacao.py` (helper de teste)
- Test: `backend/tests/test_inadimplencia_pago_no_banco.py`

**Interfaces:**
- Produces: em `t` (e portanto em todo SQL que usa `SQL_BASE`) as colunas `pago_banco_em date` (data do movimento do casamento forte fresco, só se o Tiny não quitou), `possivel_pagamento_em date` (idem para `provavel`), `pago_no_banco boolean` (`pago_banco_em IS NOT NULL`), `transacao_id text`. `quitada` = quitada pelo Tiny OR `pago_no_banco`. `liquidacao` = `COALESCE(liquidacao, pago_banco_em)`.
- Produces: constante `FRESCOR_DA_CONCILIACAO_DIAS = 3` e param `:frescor` em `params_base`.
- Produces (teste): `pagar_no_banco(engine, titulo_id: int, data: date, *, forca="forte", criterio="R1", rodada_ha_dias=0, com_movimento=True, banco="Santander") -> str` (devolve `transacao_id`) e `limpar_conciliacao(engine)`. Insere item/conta/transação Pluggy mínimos, uma rodada (reaproveita a mesma rodada se já houver uma com a mesma idade) e o casamento `lado='receber'`.

- [ ] **Step 1: Garantir fixtures** — o módulo de teste usa `contas` (de `tests/semente_contas.py`) e as fixtures `migration_019` (de `tests/semente_titulos.py`). Se `contas(...)` não devolver o id inserido, fazer o `_inserir` devolver (`RETURNING id`). Se `semente_titulos` e `semente_contas` criarem `tiny.contas_receber` com colunas diferentes, o teste novo usa só `semente_contas`.

- [ ] **Step 2: Escrever os testes que falham**

```python
def test_forte_fresco_quita(db, contas, engine):
    tid = contas(nome="Beta", doc="22.222.222/0001-22", venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    assert _pagina(db).total == 0
    r = resumo(db, HOJE)
    assert r.inadimplente == 0 and r.total_a_receber == 0

def test_provavel_nao_quita(...):        # forca="provavel", criterio="R3" -> empresa segue na lista, inadimplente == 500
def test_rodada_velha_nao_quita(...):    # rodada_ha_dias=4 -> segue inadimplente; rodada_ha_dias=3 -> quita
def test_parcial_com_casamento_forte_quita(...):  # situacao="parcial", saldo=200 -> total_vencido == 0
def test_casamento_sem_movimento_nao_quita(...):  # com_movimento=False -> segue inadimplente
def test_tiny_pago_ignora_banco(...):    # pago_dias_depois=5 e casamento -> pago_banco_em nulo (consultar t direto)
def test_safra_usa_data_do_banco(...):   # venceu_ha=200, pago no banco 10 dias depois do vencimento -> não conta como safra inadimplente (SQL_SAFRA.safra_inadimplente == 0); pago 40 dias depois -> conta
```

- [ ] **Step 3: Rodar e ver falhar** — `cd backend && pytest tests/test_inadimplencia_pago_no_banco.py -v` → FAIL (empresa ainda listada).

- [ ] **Step 4: Implementar** — no CTE `titulos`, LEFT JOIN de uma subconsulta `banco` (um registro por `titulo_id`, `lado='receber'`):

```sql
SELECT cas.titulo_id, cas.forca, cas.transacao_id, mov.data
  FROM operacao.conciliacao_casamentos cas
  JOIN operacao.conciliacao_rodadas r ON r.id = cas.rodada_id
       AND r.iniciada_em >= now() - make_interval(days => CAST(:frescor AS int))
  JOIN operacao.pluggy_transacoes mov ON mov.transacao_id = cas.transacao_id
 WHERE cas.lado = 'receber'
```

`pago_banco_em` = `data` quando `forca='forte'` e não quitada pelo Tiny; `possivel_pagamento_em` idem para `provavel`. `quitada` e `liquidacao` como em Interfaces. Os SQL que hoje leem `liquidacao`/`quitada` (`SQL_SAFRA`, `SQL_MADUROS`) não mudam.

- [ ] **Step 5: Rodar os testes novos e a suíte da inadimplência** — `pytest tests/test_inadimplencia_pago_no_banco.py tests/test_inadimplencia_consultas.py tests/test_inadimplencia_api.py tests/test_cobranca_sincronizar.py -v` → PASS. Se a suíte antiga quebrar por falta das tabelas `operacao.*`, as fixtures de módulo dela passam a depender de `migration_019`.

- [ ] **Step 6: Commit** — `feat(inadimplencia): titulo pago no banco conta como quitado`

---

### Task 2: Ciclo de cobrança e modal da empresa

**Files:**
- Modify: `backend/app/services/cobranca.py` (`sincronizar`)
- Modify: `backend/app/core/inadimplencia.py` (`titulos_da_empresa`, novo modelo `TituloDaCobranca`)
- Modify: `backend/app/api/endpoints/inadimplencia.py` (`response_model` de `/empresas/{empresa}/titulos`)
- Modify: `backend/app/jobs/conciliar_bancos.py` (`main`)
- Test: `backend/tests/test_cobranca_sincronizar.py`, `backend/tests/test_inadimplencia_pago_no_banco.py`, `backend/tests/test_conciliar_bancos.py`

**Interfaces:**
- Consumes: colunas `pago_no_banco`, `pago_banco_em`, `possivel_pagamento_em` de `t` (Task 1); `pagar_no_banco` (Task 1).
- Produces: `class TituloDaCobranca(ContaDaTela)` com `pago_no_banco_em: Optional[date] = None` e `possivel_pagamento_em: Optional[date] = None`; `titulos_da_empresa(db, hoje, empresa) -> List[TituloDaCobranca]` passa a trazer `em_aberto OR pago_no_banco`.

- [ ] **Step 1: Testes que falham**

```python
def test_ciclo_fecha_com_anotacao_do_banco(...):
    # empresa com ciclo aberto (sincronizar), único título pago no banco -> sincronizar de novo:
    # ciclo status 'pago', último evento anotacao == "Pago no banco (falta baixa no Tiny)."
def test_ciclo_fecha_pelo_tiny_mantem_anotacao_antiga(...):  # "Sem títulos vencidos no Tiny."
def test_quebra_diz_tiny_nem_banco(...):  # promessa vencida sem pagamento: anotacao termina com "venceu sem pagamento no Tiny nem no banco."
def test_titulo_perde_casamento_reabre(...):  # quita pelo banco, fecha; limpar_conciliacao; sincronizar -> ciclo novo aberto
def test_empresa_mista(...):
    # título A pago no banco, título B vencido 40 dias sem casamento:
    # valores_da_empresa -> valor_inadimplente == valor de B
    # titulos_da_empresa -> [A com pago_no_banco_em preenchido, B com None]
def test_titulo_provavel_vem_com_aviso(...):  # possivel_pagamento_em == data do movimento
def test_conciliar_bancos_sincroniza_cobranca(monkeypatch):
    # main() chama app.services.cobranca.sincronizar depois de conciliar_agora; se sincronizar
    # levanta, main devolve 0 e registro.contagens tem "cobrança: falhou" == 1
```

- [ ] **Step 2: Rodar e ver falhar.**

- [ ] **Step 3: Implementar**
  - `sincronizar`: no laço de `quitados`, a anotação é "Pago no banco (falta baixa no Tiny)." se existir em `t` título da empresa com `pago_no_banco AND vencimento < :hoje`; senão a atual. Texto da quebra conforme Global Constraints.
  - `titulos_da_empresa`: filtro `em_aberto OR pago_no_banco`, juntando `pago_banco_em`/`possivel_pagamento_em` de `t` às colunas da tela.
  - `conciliar_bancos.main`: depois de `conciliar_agora`, em nova sessão, chamar `sincronizar(db, hoje_na_empresa())` + commit dentro de `try/except` igual ao de `extrair_contas.py:207-225` (falha loga, `registro.detalhe`, contagem `"cobrança: falhou": 1`, job segue com 0). Contagens de sucesso entram como `"cobrança: <ação>"`.

- [ ] **Step 4: Rodar** — `pytest tests/test_cobranca_sincronizar.py tests/test_inadimplencia_pago_no_banco.py tests/test_conciliar_bancos.py -v` → PASS.

- [ ] **Step 5: Commit** — `feat(cobranca): ciclo fecha por pagamento no banco e modal marca o titulo`

---

### Task 3: Rota `GET /inadimplencia/pagos-no-banco`

**Files:**
- Modify: `backend/app/core/inadimplencia.py` (consulta e modelos)
- Modify: `backend/app/api/endpoints/inadimplencia.py`
- Modify: `backend/app/core/security.py` (`QUEM_PASSA_NAS_ROTAS_DO_AGENTE`: `"/inadimplencia/pagos-no-banco": PAPEIS_FINANCEIRO`)
- Test: `backend/tests/test_inadimplencia_api.py`

**Interfaces:**
- Consumes: `pagar_no_banco` e colunas de `t` (Task 1).
- Produces (JSON, consumido pela Task 4):

```python
class TituloPagoNoBanco(BaseModel):
    id: int; cliente: str; numero: Optional[str]; vencimento: date; valor: float
    pago_em: date; banco: Optional[str]
    # só diretoria; None para o financeiro
    criterio: Optional[str] = None; contraparte: Optional[str] = None
    descricao: Optional[str] = None; valor_movimento: Optional[float] = None

class EstadoDaConciliacao(BaseModel):
    atualizada: bool
    rodada_em: Optional[datetime] = None   # só diretoria

class PagosNoBanco(BaseModel):
    titulos: List[TituloPagoNoBanco]; quantidade: int; valor: float
    conciliacao: EstadoDaConciliacao

def pagos_no_banco(db: Session, hoje: date, *, diretoria: bool) -> PagosNoBanco
```

Todos os títulos com `pago_no_banco` (vencidos ou não), sem filtros da aba, ordem `pago_em DESC, id`. `banco` vem de `operacao.pluggy_itens.banco` pelo `item_id` da transação. `atualizada` = existe rodada com até 3 dias.

- [ ] **Step 1: Testes que falham**

```python
def test_pagos_no_banco_financeiro_nao_recebe_campos_da_gestao(client, financeiro, contas, engine):
    # um título pago no banco -> 200, quantidade 1, titulos[0].banco == "Santander",
    # titulos[0].pago_em preenchido, criterio/contraparte/descricao/valor_movimento is None,
    # conciliacao.rodada_em is None
def test_pagos_no_banco_diretoria_recebe_tudo(client, diretoria, ...):  # criterio == "R1", rodada_em preenchido
def test_card_ignora_quem_ja_foi_baixado(...):  # título pago no Tiny com casamento -> quantidade 0
def test_card_inclui_a_vencer(...):  # venceu_ha=-10 com casamento forte -> aparece
def test_rodada_velha_marca_desatualizada(...):  # rodada_ha_dias=4 -> atualizada False, quantidade 0
def test_pagos_no_banco_comum_403(client, comum): ...
```
(Usar a fixture `diretoria` de `tests/test_financeiro_bancos.py`. Os testes parametrizados de papel/401 do arquivo devem incluir a rota nova.)

- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar** a consulta, os modelos e a rota (`Depends(FINANCEIRO)`; `diretoria = usuario.id in DIRETORIA_IDS`). O corte de campos é feito em `pagos_no_banco`, não na rota.
- [ ] **Step 4: Rodar** — `pytest tests/test_inadimplencia_api.py tests/test_agente_capacidades.py -v` → PASS.
- [ ] **Step 5: Commit** — `feat(inadimplencia): rota de titulos pagos no banco, campos de gestao so para a diretoria`

---

### Task 4: Tela — card, lista de baixas, aviso e modal

**Files:**
- Modify: `frontend/src/services/inadimplencia.ts` (tipos + `fetchPagosNoBanco`, `TituloDaCobranca` no `fetchTitulos`)
- Modify: `frontend/src/pages/inadimplencia/useInadimplencia.ts` (hook `usePagosNoBanco`)
- Modify: `frontend/src/pages/inadimplencia/AbaCobranca.tsx` (card + aviso de desatualizada)
- Create: `frontend/src/pages/inadimplencia/PagosNoBanco.tsx` (lista de baixas)
- Modify: `frontend/src/pages/inadimplencia/TitulosDaEmpresa.tsx` (riscado + aviso provável)
- Modify: `frontend/src/pages/inadimplencia/servidorFalso.ts` (rota nova no servidor falso)
- Test: `frontend/src/pages/inadimplencia/inadimplencia.test.ts` e/ou `frontend/src/pages/Inadimplencia.test.tsx`

**Interfaces:**
- Consumes: `PagosNoBanco` (Task 3) e `TituloDaCobranca` (Task 2) — espelhar os tipos em TS com os mesmos nomes de campo.

- [ ] **Step 1: Testes que falham**
  - card "Pago no banco, falta baixar no Tiny" mostra quantidade e valor vindos da rota; clicar abre a lista com cliente, número, vencimento, valor, pago em, banco;
  - colunas Critério/Contraparte só aparecem quando os campos vêm preenchidos (diretoria);
  - `conciliacao.atualizada=false` mostra "Dados do banco desatualizados" (sem `rodada_em`) ou "Conciliação desatualizada desde DD/MM" (com `rodada_em`);
  - em `TitulosDaEmpresa`, título com `pago_no_banco_em` aparece com classe de riscado e texto "pago no banco em DD/MM"; com `possivel_pagamento_em`, "possível pagamento em DD/MM".
- [ ] **Step 2: Rodar e ver falhar** — `cd frontend && npx vitest run src/pages/inadimplencia src/pages/Inadimplencia.test.tsx`.
- [ ] **Step 3: Implementar.** O card fica numa linha própria acima da grade de cards de cobrança (não é filtro da lista de empresas; abre a lista de baixas). Formato da lista (painel/expansão) e visual do riscado seguem os componentes já usados na página (`KpiCard`, tabela de `TitulosDaEmpresa`).
- [ ] **Step 4: Rodar** — vitest acima + `npm run build` + `npm run lint` → sem erro.
- [ ] **Step 5: Commit** — `feat(inadimplencia): card de pagos no banco e titulo marcado no modal`

---

### Task 5: Fechamento

- [ ] Suíte inteira: `cd backend && pytest -q` e `cd frontend && npx vitest run` → tudo verde.
- [ ] Commitar spec e plano: `git add docs/superpowers/specs/2026-12-08-cobranca-pela-conciliacao-design.md docs/superpowers/plans/2026-12-08-cobranca-pela-conciliacao.md` — `docs(cobranca): spec e plano da entrega 3`.
- [ ] `scripts/varrer.sh` limpo antes do push.
- [ ] Deploy (Erick ou pelo MCP, ver memória `reference-deploy-vps-easypanel`): `datacore-api` e `datacore-sistema`; o timer do `conciliar_bancos` não muda (código vem pela imagem da API — conferir se o job roda pelo container ou por `/opt/datacore-jobs/`; se for o segundo, copiar).
- [ ] Conferência em produção: card mostra ~127 títulos / ~R$ 342 mil (os de 08/12, menos os baixados depois); inadimplente cai em ~R$ 150 mil.
