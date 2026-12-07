# Conciliação extrato × Tiny — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** um job diário casa os movimentos dos bancos com os títulos do Tiny e uma aba
"Conciliação" mostra as pendências (baixar no Tiny, faturado e não recebido, nota sem
título, movimento sem título, retiradas do sócio).

**Architecture:** regra pura de casamento em `app/core/conciliacao.py` (sem banco), job
`conciliar_bancos` que lê as tabelas, chama a regra e regrava o resultado em
`operacao.conciliacao_*` (migration 019), router `financeiro_conciliacao` que monta as
pendências por SQL, aba React que só lê a API.

**Tech Stack:** FastAPI + SQLAlchemy `text()`, Postgres, pytest (PG de teste em
`localhost:55432`), React + TypeScript + Vitest, Tremor/Tailwind como na aba Bancos.

**Spec:** `docs/superpowers/specs/2026-12-07-conciliacao-design.md`

## Global Constraints

- Código, comentários, interface e commit em português do Brasil.
- Repo público: nenhum CNPJ, CPF, nome de pessoa ou empresa real em código, teste ou
  `.md`. Testes usam dados fictícios. Documento do sócio e nome da empresa vêm de
  configuração (`SOCIOS_DOCUMENTOS`, `EMPRESA_NOMES_EXTRATO`), vazias por padrão.
- Só movimentos de classe `externo`, de contas `BANK`, do item escolhido por banco
  (`_ITENS_ESCOLHIDOS` de `app/api/endpoints/financeiro_bancos.py`) entram no casamento.
- Na dúvida, não casa. Casamento um para um, exceto R2/R2R (soma exata de 2 a 6 títulos
  do mesmo documento).
- Valores comparados em centavos inteiros; "valor igual" = diferença ≤ R$ 0,01.
- Rotas novas com guarda `DIRETORIA` e em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` com
  `DIRETORIA_IDS`.
- Testes do backend rodam de `backend/` com `.venv/bin/pytest`; front de `frontend/`
  com `npx vitest run`, `npx tsc --noEmit` e `npx prettier --check`.
- `git add` por caminho, nunca `-A`. Commits terminam com
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Duas entradas iguais (mesmo valor, mesmo CNPJ, mesma semana) para dois títulos
   iguais**: cada título casa com um movimento, nunca os dois com o mesmo. Teste na
   Task 2 (`test_dois_pagamentos_iguais_casam_um_com_cada`).
2. **Título de sócio no Tiny e movimento `socio`** não aparecem em nenhuma pendência.
   Teste na Task 4 (`test_socio_fora_das_pendencias`).
3. **Banco reconectado (dois itens do mesmo banco)**: o movimento do item antigo não
   entra no casamento nem em "entrada sem título". Teste na Task 3
   (`test_job_ignora_item_nao_escolhido`).
4. **Job rodado duas vezes seguidas** dá o mesmo resultado e não duplica casamento.
   Teste na Task 3 (`test_job_e_idempotente`).
5. **Nenhuma rodada ainda** (migration aplicada, job nunca rodou): a aba e a API
   respondem com "ainda não conciliado", sem erro 500. Testes nas Tasks 4 e 5.

---

### Task 1: Classes `socio` e `interno` pelo nome

**Files:**
- Modify: `backend/app/core/config.py` (duas variáveis novas)
- Modify: `backend/app/core/bancos.py` (`classe_do_movimento`)
- Modify: `backend/app/services/pluggy_sincronizacao.py:170` (passar as listas)
- Modify: `frontend/src/services/bancos.ts` (tipo `Classe`), `frontend/src/pages/financeiro/bancos.ts` (rótulo)
- Test: `backend/tests/test_regras_bancos.py`, `backend/tests/test_pluggy_sincronizacao.py`

**Interfaces:**
- Produces: `settings.SOCIOS_DOCUMENTOS: str = ""` e `settings.EMPRESA_NOMES_EXTRATO: str = ""`
  (listas separadas por vírgula, lidas por `lista_da_config(valor: str) -> list[str]`
  em `app/core/bancos.py`, que tira espaços e itens vazios).
- Produces: `classe_do_movimento(transacao: dict, documento_contraparte: str | None,
  cnpj_empresa: str, nomes_empresa: list[str] = (), documentos_socios: list[str] = ()) -> str`
  devolvendo `fatura_cartao | aplicacao | interno | socio | externo`, nessa ordem de teste.

- [ ] **Step 1: testes que falham** em `test_regras_bancos.py`:

```python
def test_sem_documento_e_com_nome_da_empresa_na_descricao_e_interno():
    t = {"description": "TED 033.4021.EMPRESA TESTE S", "type": "CREDIT"}
    assert classe_do_movimento(t, None, CNPJ_EMPRESA, ["EMPRESA TESTE"]) == "interno"

def test_nome_da_empresa_nao_vale_quando_ha_documento_de_terceiro():
    t = {"description": "PIX EMPRESA TESTE CLIENTE", "type": "CREDIT"}
    assert classe_do_movimento(t, "99888777000166", CNPJ_EMPRESA, ["EMPRESA TESTE"]) == "externo"

def test_documento_de_socio_e_socio():
    t = {"description": "SISPAG FORNECEDORES", "type": "DEBIT"}
    assert classe_do_movimento(t, "12345678909", CNPJ_EMPRESA, [], ["123.456.789-09"]) == "socio"

def test_fatura_continua_antes_de_socio():
    t = {"operationType": "PAGAMENTO_FATURA"}
    assert classe_do_movimento(t, "12345678909", CNPJ_EMPRESA, [], ["12345678909"]) == "fatura_cartao"

def test_lista_da_config():
    assert lista_da_config(" A, ,B ") == ["A", "B"]
    assert lista_da_config("") == []
```

A comparação de nome é sem diferença de maiúsculas, procurando o nome dentro de
`description` ou `paymentData.payer/receiver.name`. Documento do sócio comparado por
`so_digitos`.

- [ ] **Step 2:** `cd backend && .venv/bin/pytest -q tests/test_regras_bancos.py` → FAIL (import/assinatura).
- [ ] **Step 3:** implementar; em `pluggy_sincronizacao.py` passar
  `lista_da_config(settings.EMPRESA_NOMES_EXTRATO)` e `lista_da_config(settings.SOCIOS_DOCUMENTOS)`.
  Acrescentar em `test_pluggy_sincronizacao.py` um teste que, com `settings.SOCIOS_DOCUMENTOS`
  trocado por `monkeypatch`, grava a transação de sócio com `classe='socio'`.
- [ ] **Step 4:** no front, `Classe` ganha `"socio"` e o mapa de rótulos de `bancos.ts`
  ganha `socio: "Sócio"`; ajustar o teste de rótulos se existir.
- [ ] **Step 5:** `.venv/bin/pytest -q tests/test_regras_bancos.py tests/test_pluggy_sincronizacao.py tests/test_financeiro_bancos.py`
  e `npx vitest run src/pages/financeiro/ && npx tsc --noEmit` → PASS.
- [ ] **Step 6:** commit `feat(bancos): classes socio e interno pelo nome da empresa`.

### Task 2: Regra pura de casamento

**Files:**
- Create: `backend/app/core/conciliacao.py`
- Test: `backend/tests/test_conciliacao_regra.py`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class Movimento:
    id: str; data: date; centavos: int        # sempre positivo
    documento: str | None                     # só dígitos
    lado: str                                 # "receber" (entrada) | "pagar" (saída)

@dataclass(frozen=True)
class Titulo:
    id: int; lado: str; documento: str | None; centavos: int
    situacao: str                             # "pago" ou outro (= aberto)
    emissao: date | None; vencimento: date; liquidacao: date | None

@dataclass(frozen=True)
class Casamento:
    transacao_id: str; lado: str; titulo_id: int
    forca: str                                # "forte" | "provavel"
    criterio: str                             # R1 R1R R2 R2R R3 P1 P1R P2
    grupo: int | None                         # mesmo número para os títulos de um R2/R2R

def conciliar(movimentos: list[Movimento], titulos: list[Titulo]) -> list[Casamento]
def centavos(valor) -> int                   # Decimal/float -> int, arredonda meio para cima
```

Ordem dos passos: R1, R1R, R2, R2R, R3 (só entradas e títulos `receber`); P1, P1R, P2
(só saídas e títulos `pagar`). Cada passo vê só o que ficou sem par.

Janelas (`d` = data do movimento; título "pago" usa `liquidacao`, os outros "aberto"):

| Critério | pago | aberto | distância para desempate |
|---|---|---|---|
| R1, R1R, R2, R2R | \|d − liquidacao\| ≤ 5 | emissao ≤ d ≤ vencimento + 60 (sem emissao: só o limite superior) | pago: \|d−liq\|; aberto: \|d−venc\| |
| R3 | \|d − liquidacao\| ≤ 5 | \|d − vencimento\| ≤ 5 | idem |
| P1, P1R | \|d − liquidacao\| ≤ 5 | vencimento − 5 ≤ d ≤ vencimento + 30 | idem |
| P2 | \|d − liquidacao\| ≤ 3 | \|d − vencimento\| ≤ 3 | idem |

Documento: R1/R2/P1 exigem documento igual; R1R/R2R/P1R exigem os dois com 14 dígitos e
os 8 primeiros iguais (e documentos diferentes); R3 só movimento sem documento; P2
ignora documento. Valor: igual em centavos (|a−b| ≤ 1).

Atribuição:
- **Fortes um para um (R1, R1R, P1, P1R):** repetir até não mudar: um par casa quando o
  título é o único candidato de menor distância do movimento **e** o movimento é o único
  candidato de menor distância do título.
- **Prováveis (R3, P2):** casa só se o movimento tem exatamente um título candidato e esse
  título tem exatamente um movimento candidato.
- **Soma (R2, R2R):** movimentos em ordem `(data, id)`; candidatos = títulos sem par do
  mesmo documento (ou raiz) na janela, com valor menor que o do movimento, limitados aos
  20 de menor distância; procurar combinações de 2 a 6 com soma igual. Uma combinação →
  casa (todos com o mesmo `grupo`, numerado a partir de 1 na rodada). Mais de uma → a de
  menor soma de distâncias; empate → não casa.

- [ ] **Step 1: testes que falham** (dados fictícios, `D = date(2026, 6, 10)`):

```python
def test_r1_casa_mesmo_documento_valor_e_data():         # pago, liquidação D, mov D+2 -> R1 forte
def test_r1_fora_da_janela_nao_casa():                    # pago, mov D+6 -> nada
def test_r1r_casa_filial_pela_raiz():                     # tit "11222333000270", mov "11222333000189" -> R1R forte
def test_r1_vem_antes_do_r1r():                           # dois títulos, um exato e um raiz -> casa o exato por R1
def test_r2_soma_de_tres_titulos():                       # 100+200+300 = mov 600 -> 3 casamentos R2 mesmo grupo
def test_r2_duas_combinacoes_empatadas_nao_casa():        # títulos 100,100,200 e mov 200 com distâncias iguais -> nada
def test_r3_sem_documento_e_unico_casa_provavel():        # mov sem doc, um título aberto venc D, mov D+1 -> R3 provavel
def test_r3_dois_titulos_candidatos_nao_casa():           # dois títulos de mesmo valor -> nada
def test_r3_dois_movimentos_para_um_titulo_nao_casa():
def test_dois_pagamentos_iguais_casam_um_com_cada():      # 2 mov e 2 títulos iguais, datas D e D+7 -> pares por proximidade, sem repetir
def test_empate_de_distancia_nao_casa():                  # 1 mov, 2 títulos a 2 dias cada -> nada
def test_p1_casa_saida_com_titulo_a_pagar():
def test_p2_ignora_documento_e_exige_unico():
def test_entrada_nunca_casa_com_titulo_a_pagar():
def test_aberto_receber_aceita_ate_60_dias_depois_do_vencimento():
def test_centavos_arredonda():                            # centavos(Decimal("10.005")) == 1001
```

Cada teste monta `Movimento`/`Titulo` e afirma a lista exata de
`(transacao_id, titulo_id, criterio, forca)` devolvida.

- [ ] **Step 2:** `.venv/bin/pytest -q tests/test_conciliacao_regra.py` → FAIL (módulo não existe).
- [ ] **Step 3:** implementar `app/core/conciliacao.py` (sem I/O).
- [ ] **Step 4:** mesmo comando → PASS.
- [ ] **Step 5:** commit `feat(conciliacao): regra de casamento extrato x titulos`.

### Task 3: Migration 019 e job `conciliar_bancos`

**Files:**
- Create: `backend/migrations/019_conciliacao.sql`
- Create: `backend/app/jobs/conciliar_bancos.py`
- Create: `deploy/systemd/tiny-extrator-conciliacao.timer`
- Modify: `deploy/rodar-job.sh` (mensagem de uso), `backend/README.md` (tabela de jobs/timers)
- Test: `backend/tests/test_conciliar_bancos.py`, `backend/tests/semente_titulos.py` (novo)

**Interfaces:**
- Consumes: `conciliar`, `Movimento`, `Titulo`, `centavos` (Task 2); `lista_da_config`
  (Task 1); `_ITENS_ESCOLHIDOS`.
- Produces (tabelas):

```sql
CREATE TABLE operacao.conciliacao_rodadas (
  id bigserial PRIMARY KEY,
  iniciada_em timestamptz NOT NULL DEFAULT now(),
  janela_inicio date,                    -- primeiro lançamento do extrato
  qualidade jsonb NOT NULL               -- ver abaixo
);
CREATE TABLE operacao.conciliacao_casamentos (
  id bigserial PRIMARY KEY,
  rodada_id bigint NOT NULL REFERENCES operacao.conciliacao_rodadas(id) ON DELETE CASCADE,
  transacao_id text NOT NULL,
  lado text NOT NULL CHECK (lado IN ('receber','pagar')),
  titulo_id bigint NOT NULL,
  forca text NOT NULL CHECK (forca IN ('forte','provavel')),
  criterio text NOT NULL CHECK (criterio IN ('R1','R1R','R2','R2R','R3','P1','P1R','P2')),
  grupo int,
  valor_movimento numeric(15,2) NOT NULL,
  valor_titulo numeric(15,2) NOT NULL,
  UNIQUE (lado, titulo_id)
);
CREATE INDEX ON operacao.conciliacao_casamentos (transacao_id);
```

  `qualidade` = `{"receber": {"movimentos": n, "valor": x, "casados": n, "valor_casado": x,
  "por_criterio": {"R1": {"qtd": n, "valor": x}, ...}}, "pagar": {...}}` (valores em reais,
  número). A migration termina com os `GRANT SELECT` ao usuário de leitura no mesmo
  padrão da 018.
- Produces: `python -m app.jobs.conciliar_bancos` (código 0 ok, 1 falha), registrado em
  `registrar_execucao("conciliar_bancos", ...)`. Função testável
  `conciliar_agora(db) -> int` (devolve o id da rodada).

Carga: movimentos = `pluggy_transacoes` `classe='externo'`, conta `tipo='BANK'`, item em
`_ITENS_ESCOLHIDOS`; títulos = `tiny.contas_receber` e `tiny.contas_pagar` com
`excluida_na_origem_em IS NULL`, `situacao <> 'cancelada'`, documento fora de
`SOCIOS_DOCUMENTOS`, e `COALESCE(liquidacao, vencimento) >= janela_inicio - 60 dias`.
Gravação: numa transação só, `DELETE FROM conciliacao_casamentos`, insere a rodada e os
casamentos. Rodadas antigas ficam (histórico da qualidade).

- [ ] **Step 1:** `semente_titulos.py` com DDL mínima de `tiny.contas_pagar` (mesmo
  formato de `semente_contas.py`, que já cria `tiny.contas_receber`) e fixture
  `titulos` com fábricas `receber(...)`/`pagar(...)`; fixture `migration_019` que aplica
  017, 018 e 019 com o `_aplicar` de `test_pluggy_sincronizacao.py`.
- [ ] **Step 2: testes que falham:**

```python
def test_019_cria_tabelas(engine, migration_019)
def test_job_casa_e_grava_rodada(...)              # 1 entrada + 1 título aberto -> 1 casamento R1, qualidade receber casados=1
def test_job_e_idempotente(...)                    # roda 2x -> 1 casamento, 2 rodadas
def test_job_ignora_item_nao_escolhido(...)        # banco com item removido: movimento dele não casa nem conta na qualidade
def test_job_ignora_interno_e_socio(...)           # classe interno/socio fora; título de sócio (monkeypatch SOCIOS_DOCUMENTOS) fora
def test_job_sem_movimentos_grava_rodada_vazia(...)
```

- [ ] **Step 3:** `.venv/bin/pytest -q tests/test_conciliar_bancos.py` → FAIL.
- [ ] **Step 4:** implementar migration e job; timer `OnCalendar=*-*-* 16:15:00 UTC`,
  `Persistent=true`, `Unit=tiny-extrator@conciliar_bancos.service`, comentário com o
  horário de Brasília; `rodar-job.sh` passa a citar `conciliar_bancos` no uso; linha do
  job e do timer no `backend/README.md`.
- [ ] **Step 5:** mesmo comando → PASS.
- [ ] **Step 6:** commit `feat(conciliacao): migration 019 e job diario`.

### Task 4: API da conciliação

**Files:**
- Create: `backend/app/api/endpoints/financeiro_conciliacao.py`
- Modify: `backend/app/api/endpoints/__init__.py`, `backend/app/main.py` (router com `PROTEGIDO`), `backend/app/core/security.py` (3 rotas em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`)
- Test: `backend/tests/test_financeiro_conciliacao.py`

**Interfaces:**
- Consumes: tabelas da Task 3, `tiny.*`, `silver.vendas` (`numero_nota`, `data_emissao`,
  `valor_nota_cheio`, `id_cliente`), `tiny.servicos` (`"número_do_rps"`,
  `"razão_social_do_tomador"`, `"valor_dos_serviços"`, `"data_da_emissão_nfs_e_dsr_e"`, `cancelada`).
- Produces (contrato que a Task 5 usa):
  - `GET /financeiro/conciliacao/resumo` →
    `{"rodada": null | {"iniciada_em", "janela_inicio", "qualidade"}, "pendencias": {TIPO: {"quantidade": int, "valor": float}}}`
  - `GET /financeiro/conciliacao/pendencias?tipo=TIPO&banco=&de=&ate=&busca=&pagina=1` →
    `{"itens": [...], "total": int, "pagina": int, "tamanho": 50}`; item =
    `{"titulo": null | {"id","lado","nome","documento","numero","vencimento","valor","situacao"},
      "movimento": null | {"transacao_id","data","banco","descricao","contraparte","valor"},
      "forca": null | str, "criterio": null | str, "vencido": bool | null}`.
    Para `nota_sem_titulo`, `titulo` traz `{"lado": "nfe" | "nfse", "numero", "nome", "vencimento": data de emissão, "valor"}`.
  - `GET /financeiro/conciliacao/socio?de=&ate=` → `{"total": float, "itens": [movimento...]}`
  - `TIPO` ∈ `recebido_aberto, pago_aberto, faturado_nao_recebido, nota_sem_titulo,
    entrada_sem_titulo, saida_sem_titulo, baixado_sem_movimento` (422 para outro).

Regras de cada tipo: as da tabela "As pendências que a tela mostra" do spec. Títulos e
movimentos de sócio sempre fora. "Nota sem título": NF-e de `silver.vendas` (uma linha
por `numero_nota`) cujo número não aparece em `historico ~ 'NF nº 0*N\D'`, e NFS-e de
`tiny.servicos` não cancelada cujo RPS não aparece em `historico ~ 'RPS nº 0*N\D'` (fim de
texto conta como fim), ambas com emissão ≥ `janela_inicio`. `de`/`ate` filtram pela data
do movimento quando há movimento, senão pelo vencimento. `busca` = ILIKE em nome,
descrição e contraparte. `banco` só filtra itens com movimento. Ordenação: maior valor
primeiro. Sem rodada: `resumo` devolve `rodada: null` e zeros; `pendencias` devolve lista
vazia.

- [ ] **Step 1: testes que falham** (reusar fixtures das Tasks 1–3 e `diretoria`):

```python
def test_resumo_sem_rodada(client, diretoria, migration_019)        # 200, rodada None
def test_recebido_aberto_lista_titulo_casado(...)
def test_faturado_nao_recebido_separa_vencido(...)
def test_entrada_e_saida_sem_titulo(...)
def test_baixado_sem_movimento(...)
def test_nota_sem_titulo_nfe_e_nfse(...)   # cria silver.vendas e tiny.servicos mínimos; RPS 4023 citado -> fora; 4024 -> dentro
def test_socio_fora_das_pendencias(...)
def test_rota_socio_soma_retiradas(...)
def test_tipo_invalido_422(...)
def test_so_diretoria(client, comum)       # 403
def test_rotas_no_agente()                 # as 3 rotas em QUEM_PASSA_NAS_ROTAS_DO_AGENTE com DIRETORIA_IDS
```

- [ ] **Step 2:** `.venv/bin/pytest -q tests/test_financeiro_conciliacao.py` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** mesmo comando, mais `tests/test_agente_capacidades.py tests/test_token_agente.py` → PASS.
- [ ] **Step 5:** commit `feat(conciliacao): API de resumo, pendencias e socio`.

### Task 5: Aba Conciliação

**Files:**
- Create: `frontend/src/services/conciliacao.ts`, `frontend/src/pages/financeiro/AbaConciliacao.tsx`
- Test: `frontend/src/pages/financeiro/AbaConciliacao.test.tsx`
- Modify: `frontend/src/pages/GerenciamentoFinanceiro.tsx` (aba `{ valor: "conciliacao", rotulo: "Conciliação" }` depois de Bancos)

**Interfaces:**
- Consumes: contrato da Task 4.
- Produces: `fetchResumoConciliacao()`, `fetchPendencias(params)`, `fetchSocio(params)`
  no mesmo padrão de `services/bancos.ts` (`criarHttp`, `VITE_NOTAS_URL`).

Tela (seguir o visual da aba Bancos):
- linha de topo: "Conciliado em {data}" e "{x}% do dinheiro que entrou e {y}% do que saiu
  casados" (de `qualidade`); sem rodada: "Ainda não conciliado.";
- 4 cards: Baixar no Tiny (recebido_aberto + pago_aberto), Faturado e não recebido,
  Nota sem título, Movimento sem título (entrada + saída);
- seletor dos 7 tipos + filtros banco, período e busca; tabela paginada (título, movimento,
  força); linha "provável" com selo de destaque "conferir";
- bloco "Retiradas do sócio" com total e lista;
- tabela de qualidade por critério (R1 R1R R2 R2R R3 P1 P1R P2: quantidade e valor).

- [ ] **Step 1: testes que falham** (mock dos três fetch, como `AbaBancos.test.tsx`):

```tsx
it("mostra a data da rodada, os percentuais e os 4 cards")
it("sem rodada mostra 'Ainda não conciliado.'")
it("troca de tipo chama fetchPendencias com o tipo")
it("destaca o casamento provável")
it("mostra o total das retiradas do sócio")
it("mostra Alert quando a API falha")
```

- [ ] **Step 2:** `npx vitest run src/pages/financeiro/AbaConciliacao.test.tsx` → FAIL.
- [ ] **Step 3:** implementar e registrar a aba.
- [ ] **Step 4:** `npx vitest run src/pages/ && npx tsc --noEmit && npx prettier --check src/` → PASS.
- [ ] **Step 5:** commit `feat(conciliacao): aba Conciliacao no Gerenciamento Financeiro`.

### Task 6: Documentação

**Files:**
- Modify: `docs/open-finance.md` (seção "O que o DataCore guarda hoje": classes `socio` e
  `interno` pelo nome, tabelas `conciliacao_*`, timer 16:15 UTC, variáveis
  `SOCIOS_DOCUMENTOS` e `EMPRESA_NOMES_EXTRATO` sem valores)
- Modify: `backend/.env.example` (as duas variáveis, vazias)

- [ ] **Step 1:** escrever; `bash scripts/varrer.sh` sem achados nos arquivos tocados.
- [ ] **Step 2:** commit `docs(conciliacao): o que a conciliacao guarda e como configurar`.

## Deploy (depois do merge, pelo controlador)

1. Aplicar `019_conciliacao.sql` em produção (script que o Erick roda, lendo o admin).
2. Preencher `SOCIOS_DOCUMENTOS` e `EMPRESA_NOMES_EXTRATO` no serviço `datacore-api` do EasyPanel.
3. Implantar `datacore-api` (sem job rodando) e `datacore-sistema`.
4. Rodar `sincronizar_pluggy` (reclassifica interno/sócio) e `conciliar_bancos`.
5. Copiar `rodar-job.sh` e o timer para a VPS, `systemctl daemon-reload && enable --now`.
6. Conferir a qualidade da primeira rodada contra o medido no spec (~48–65% das entradas).
