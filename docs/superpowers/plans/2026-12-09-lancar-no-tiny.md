# Lançar no Tiny — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a conciliação passa a reconhecer imposto (P3) e lote de folha (P4) como lançados, e a página Contas a Pagar ganha o bloco "Lançar no Tiny" com as saídas do banco sem conta no Tiny.

**Architecture:** regra pura nova em `app/core/conciliacao.py` (dois passos entre P1R e P2); o job `conciliar_bancos` passa a marcar a natureza do movimento lendo o seed `silver.natureza_movimento` e a categoria do título. A lista é uma consulta da API sobre `gold.banco_sem_tiny` (sem modelo dbt novo — escolha do construtor deixada pela spec: filtrar na API). A tela é um bloco no topo da Contas a Pagar, por um encaixe opcional na `TelaDeContas` compartilhada.

**Tech Stack:** Python 3.14 / FastAPI / SQLAlchemy `text()` / pytest (Postgres de `docker-compose.test.yml`); React + TypeScript / vitest.

**Spec:** `docs/superpowers/specs/2026-12-09-lancar-no-tiny-design.md`

## Global Constraints

- Código, comentários, interface e commits em português do Brasil.
- Repo público: `scripts/varrer.sh` antes do push; `git add` por caminho, nunca `-A`; nada de nome de fornecedor/pessoa, CNPJ real, IP ou senha em código, teste ou doc (dados de teste fictícios).
- Bancos pelo cadastro central (`bancos.conectar("datacore")`); nunca ler `.env`.
- Conciliação: **na dúvida, não casa**. Tolerância de valor: 1 centavo (`TOLERANCIA_CENTAVOS`).
- Ordem dos passos do lado pagar: **P1 → P1R → P3 → P2 → P4** (P3 usa "único": um candidato de cada lado, sem desempate por distância).
- Título de imposto: categoria começando com `7.`, `8.`, `1.6` ou `6.7`. Título de folha: categoria começando com `1.3`.
- Movimento de imposto: natureza `imposto` do seed, **exceto** a regra `categoria Pluggy IOF`.
- Lista: `lado='pagar'`, natureza em (`fornecedor`,`imposto`,`folha`,`cartao`,`importacao`,`outros`), `natureza_regra <> 'categoria Pluggy IOF'`, `data >= 2026-10-01`, prioridade padrão alta+media.
- Rota: `GET /contas_pagar/lancar-no-tiny`, `PAPEIS_FINANCEIRO`, aberta ao token de agente.
- Banco parado: `atualizado_na_pluggy` há mais de 3 dias.
- Testes de backend rodam de `backend/` com `.venv/bin/pytest`; de frontend, de `frontend/` com `npx vitest run`.

## Review Focus

1. **Título de imposto com valor repetido no mês** (dois DAS iguais, ICMS parcelado): P3 não pode escolher um; nenhum casa. → teste `test_p3_nao_casa_dois_titulos_iguais_na_mesma_distancia` (Task 1).
2. **Nome de órgão com acento** ("Ministério da Fazenda", "SECRETARIA DA FAZENDA" com NBSP): o job precisa achar a natureza como o dbt acha. → teste `test_job_marca_imposto_com_acento_no_nome` (Task 2).
3. **Seed ausente ou sem permissão** no banco do job: a rodada não pode cair nem gravar tudo como "sem natureza" em silêncio. → teste `test_job_falha_sem_seed_de_natureza` (Task 2): sem a tabela, o job levanta erro (rodada não é regravada).
4. **Banco parado** (Santander sem dados desde 07/12): a tela avisa em vez de mostrar uma lista "limpa". → teste API `test_lista_avisa_banco_parado` (Task 4) e tela `mostra aviso de banco parado` (Task 5).
5. **Lista vazia** (tudo lançado): o bloco mostra "Nada para lançar" e não some sem explicação. → teste de tela `mostra nada para lançar` (Task 5).

---

### Task 1: Regras P3 (imposto) e P4 (lote de folha) na regra pura

**Files:**
- Modify: `backend/app/core/conciliacao.py`
- Test: `backend/tests/test_conciliacao_regra.py`

**Interfaces:**
- Produces:
  - `Movimento` ganha `natureza: str | None = None` (último campo, com padrão — testes atuais seguem valendo).
  - `Titulo` ganha `categoria: str | None = None` (idem).
  - Novos critérios em `Casamento.criterio`: `"P3"` (forte) e `"P4"` (forte, com `grupo`).
  - Constantes: `PREFIXOS_IMPOSTO = ("7.", "8.", "1.6", "6.7")`, `PREFIXO_FOLHA = "1.3"`, `JANELA_FOLHA = (-2, 1)` (dias da referência do título em relação ao débito), `NATUREZA_IMPOSTO = "imposto"`, `NATUREZA_FOLHA = "folha"`.

- [ ] **Step 1: Escrever os testes que falham** (versão final no arquivo de testes: os testes de P4 usam dois títulos somando o débito, para o P2 não tomar o par; P4 só vale para débito sem documento; categoria casa pelo código) (dados fictícios, helpers `mov`/`pago`/`aberto` do arquivo, estendidos com `natureza=` e `categoria=`; lado `"pagar"`):

```python
def test_p3_casa_imposto_sem_documento_no_titulo():
    m = mov("m1", dia(0), 150000, documento=OUTRO, lado="pagar", natureza="imposto")
    t = pago(1, dia(1), 150000, documento=None, lado="pagar", categoria="7.4 - ICMS")
    assert pares(conciliar([m], [t])) == [("m1", 1, "P3", "forte")]

def test_p3_nao_casa_dois_titulos_iguais_na_mesma_distancia():
    m = mov("m1", dia(0), 150000, documento=None, lado="pagar", natureza="imposto")
    a = pago(1, dia(1), 150000, documento=None, lado="pagar", categoria="8.1 - IRPJ")
    b = pago(2, dia(-1), 150000, documento=None, lado="pagar", categoria="8.3 - CSLL")
    assert conciliar([m], [a, b]) == []  # P2 também exige candidato único

def test_p3_nao_casa_movimento_de_fornecedor_com_titulo_de_imposto():
    m = mov("m1", dia(0), 150000, documento=OUTRO, lado="pagar", natureza="fornecedor")
    t = pago(1, dia(0), 150000, documento=None, lado="pagar", categoria="7.1 - COFINS")
    assert [c.criterio for c in conciliar([m], [t])] == ["P2"]  # segue provável, não P3

def test_p3_nao_casa_titulo_que_nao_e_imposto():
    m = mov("m1", dia(0), 150000, documento=None, lado="pagar", natureza="imposto")
    t = pago(1, dia(0), 150000, documento=None, lado="pagar", categoria="3.7 - Prestador PJ")
    assert [c.criterio for c in conciliar([m], [t])] == ["P2"]

def test_p3_aceita_titulo_aberto_pela_janela_do_p1():
    m = mov("m1", dia(0), 150000, documento=None, lado="pagar", natureza="imposto")
    t = aberto(1, dia(3), 150000, documento=None, lado="pagar", categoria="1.6 - FGTS")
    assert pares(conciliar([m], [t])) == [("m1", 1, "P3", "forte")]

def test_p4_casa_lote_exato_de_salarios():
    m = mov("m1", dia(0), 300000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(i, dia(0), v, documento=f"0000000000{i}", lado="pagar", categoria="1.3 - Salário")
          for i, v in ((1, 100000), (2, 120000), (3, 80000))]
    r = conciliar([m], ts)
    assert [(c.titulo_id, c.criterio, c.forca) for c in r] == [(1, "P4", "forte"), (2, "P4", "forte"), (3, "P4", "forte")]
    assert len({c.grupo for c in r}) == 1 and r[0].grupo is not None

def test_p4_nao_casa_lote_com_diferenca():
    m = mov("m1", dia(0), 300000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 100000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(0), 190000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert [c for c in conciliar([m], ts) if c.criterio == "P4"] == []

def test_p4_nao_pega_salario_ja_casado_por_cpf():
    cpf = "12345678901"
    pix = mov("pix", dia(0), 50000, documento=cpf, lado="pagar", natureza="folha")
    lote = mov("lote", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 50000, documento=cpf, lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(0), 100000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert pares(conciliar([pix, lote], ts)) == [("pix", 1, "P1", "forte"), ("lote", 2, "P4", "forte")]

def test_p4_usa_vencimento_do_titulo_aberto():
    m = mov("m1", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    t = aberto(1, dia(1), 100000, documento=None, lado="pagar", categoria="1.3 - Salário")
    assert pares(conciliar([m], [t])) == [("m1", 1, "P4", "forte")]

def test_p4_ignora_salario_fora_da_janela():
    m = mov("m1", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    t = pago(1, dia(2), 100000, documento=None, lado="pagar", categoria="1.3 - Salário")  # +2 > +1
    assert [c for c in conciliar([m], [t]) if c.criterio == "P4"] == []

def test_p4_nao_casa_dois_debitos_de_folha_proximos():
    a = mov("a", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    b = mov("b", dia(3), 50000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 100000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(3), 50000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert [c for c in conciliar([a, b], ts) if c.criterio == "P4"] == []
```

"Próximos" = dois débitos de folha **ainda sem par** a ≤ 3 dias um do outro (as janelas −2/+1 se cruzam); débito já casado por P1/P1R (PIX individual por CPF) não conta.

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd backend && .venv/bin/pytest tests/test_conciliacao_regra.py -q`
Expected: FAIL (`unexpected keyword argument 'natureza'` / `'categoria'`).

- [ ] **Step 3: Implementar em `app/core/conciliacao.py`**

- Campos novos nos dataclasses (com padrão `None`, no fim).
- `_eh_imposto(m, t)`: `m.natureza == NATUREZA_IMPOSTO and (t.categoria or "").startswith(PREFIXOS_IMPOSTO)`; P3 = modo `"unico"` (um candidato de cada lado, força forte da tupla), documento `lambda m, t: _eh_imposto(m, t) and _doc_nao_conflita(m, t)`, janela `_janela_p1`.
- P4 = modo novo `"lote"`, com `_lote_de_folha(movs, tits) -> list[tuple[str, list[int]]]`:
  - movimentos com `natureza == NATUREZA_FOLHA`, em ordem `(data, id)`;
  - descarta todo débito que tem outro débito de folha **entre os recebidos pelo passo** (já sem os casados antes) a ≤ 3 dias — os dois ficam sem P4;
  - candidatos = títulos livres com `categoria` começando por `PREFIXO_FOLHA` e referência (liquidação se pago, vencimento se aberto) com `JANELA_FOLHA[0] <= (ref - m.data).days <= JANELA_FOLHA[1]`;
  - casa se há ≥ 1 candidato e `_valor_igual(soma, m.centavos)`; todos os candidatos entram, num grupo.
- Atualizar a docstring do módulo (lista de passos) e o comentário de `Casamento.criterio`.
- Inserir em `_PASSOS` a ordem P1, P1R, `("P3", "pagar", "forte", "unico", ...)`, P2, `("P4", "pagar", "forte", "lote", None, None)` (P4 depois do P2, que tira os salários pagos por PIX); em `conciliar`, ramo `modo == "lote"` gerando grupo como o ramo `"soma"`.

- [ ] **Step 4: Rodar e ver passar (e a suíte antiga intacta)**

Run: `cd backend && .venv/bin/pytest tests/test_conciliacao_regra.py -q`
Expected: todos PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/conciliacao.py backend/tests/test_conciliacao_regra.py
git commit -m "feat(conciliacao): P3 imposto e P4 lote de folha"
```

---

### Task 2: Job marca natureza do movimento e categoria do título

**Files:**
- Modify: `backend/app/core/conciliacao_sql.py` (SQL da natureza), `backend/app/jobs/conciliar_bancos.py` (`_MOVIMENTOS`, `_TITULOS`, `_movimentos`, `_titulos`)
- Test: `backend/tests/test_conciliar_bancos.py`

**Interfaces:**
- Consumes: `Movimento.natureza`, `Titulo.categoria` (Task 1).
- Produces: `conciliacao_sql.NATUREZA_DO_MOVIMENTO` — trecho `LEFT JOIN LATERAL (...) nat ON true` que devolve `nat.natureza` para o movimento `t`, lendo `silver.natureza_movimento` com a mesma regra do `stg_movimentos_banco` (primeiro padrão por `ordem`; `campo` ∈ categoria/descricao/contraparte; `ILIKE`); contraparte normalizada como a macro `normalizar_texto` (invisíveis, espaços especiais, `lower`, `translate` de acentos, espaço colapsado, `btrim`) — comentário apontando para `analytics/macros/normalizar_texto.sql` como origem. A regra `categoria Pluggy IOF` vira natureza `iof` aqui (constante `REGRA_IOF = "categoria Pluggy IOF"`), para não entrar no P3.
- O lado do movimento no join: `CASE WHEN t.valor_caixa < 0 THEN 'pagar' ELSE 'receber' END`.

- [ ] **Step 1: Testes que falham** — fixture `seed_natureza(engine)` que cria `silver.natureza_movimento (ordem int, lado text, campo text, padrao text, natureza text, regra text)` e carrega `analytics/seeds/natureza_movimento.csv` (caminho relativo ao repo: `Path(__file__).parents[2] / "analytics/seeds/natureza_movimento.csv"`), para o teste usar a regra real. O `extrato.lanc` ganha `descricao=None, categoria=None, contraparte_nome=None`. O `titulos` ganha `categoria` (ver `tests/semente_titulos.py`).

```python
def test_job_casa_imposto_por_p3(engine, extrato, titulos, seed_natureza): ...
    # saída de -1500,00 com contraparte_nome "Receita Federal", doc de órgão fictício;
    # conta a pagar paga no mesmo dia, sem documento, categoria "8.1 - IRPJ" → criterio P3, forte

def test_job_marca_imposto_com_acento_no_nome(engine, extrato, titulos, seed_natureza): ...
    # contraparte_nome "Ministério da Fazenda" (acento + NBSP) → P3

def test_job_nao_casa_iof_por_p3(engine, extrato, titulos, seed_natureza): ...
    # categoria "Tax on financial operations", conta 7.x de mesmo valor → não é P3 (P2 ou nada)

def test_job_casa_lote_de_folha(engine, extrato, titulos, seed_natureza): ...
    # descricao "DEBITO PAGAMENTO DE SALARIO PAGSAL" de -3000,00; três contas 1.3 pagas no dia somando 3000,00 → 3 linhas P4 com o mesmo grupo

def test_job_falha_sem_seed_de_natureza(engine, extrato, titulos):
    # sem a tabela: conciliar_agora levanta (ProgrammingError) e os casamentos anteriores ficam
```

Ajustar os testes antigos do arquivo para usarem `seed_natureza` (o job agora precisa da tabela).

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd backend && docker compose -f docker-compose.test.yml up -d --wait && .venv/bin/pytest tests/test_conciliar_bancos.py -q`
Expected: FAIL nos testes novos.

- [ ] **Step 3: Implementar** `NATUREZA_DO_MOVIMENTO` e o uso em `_MOVIMENTOS` (seleciona `t.descricao`, `t.categoria`, `t.contraparte_nome` para o lateral e devolve `natureza`); `_TITULOS` seleciona `categoria`; `_movimentos`/`_titulos` preenchem os campos novos.

- [ ] **Step 4: Rodar a suíte do backend**

Run: `cd backend && .venv/bin/pytest -q`
Expected: tudo PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/conciliacao_sql.py backend/app/jobs/conciliar_bancos.py backend/tests/test_conciliar_bancos.py backend/tests/semente_titulos.py
git commit -m "feat(conciliacao): job le a natureza do seed e a categoria do titulo"
```

---

### Task 3: Ensaio em produção (só leitura) e conferência

**Files:**
- Create: `backend/scripts/ensaio_conciliacao.py`

**Interfaces:**
- Consumes: `conciliar_bancos._movimentos`, `_titulos`, `conciliar` (Tasks 1–2).

- [ ] **Step 1: Escrever o script** — monta uma `Session` sobre `create_engine("postgresql+psycopg://", creator=lambda: bancos.conectar("datacore"))` (usuário de leitura, nada é gravado), carrega movimentos e títulos como o job, roda `conciliar` e compara com `operacao.conciliacao_casamentos`:
  - contagem e valor por critério, antes × depois;
  - fortes que existiam e mudaram (título ou critério) — **deve ser zero**;
  - 15 P3 sorteados: data, valor, contraparte do banco × `cliente_nome`/categoria do título;
  - todos os P4: débito × quantidade de contas e soma;
  - quantos movimentos de imposto (sem IOF) e de folha seguem sem forte, por mês desde jun/2026.
  Sem nomes de pessoa na saída (folha: só quantidade e soma).

- [ ] **Step 2: Rodar**

Run: `cd backend && .venv/bin/python scripts/ensaio_conciliacao.py`
Expected: "fortes alterados: 0"; P3 > 100 desde jun/2026 (havia 124 P2 de imposto); ao menos o lote de 30/09 em P4.

- [ ] **Step 3: Conferir a amostra** no banco (valor, data, órgão × contato). Se houver casamento errado ou buraco do seed (ex.: FGTS à Caixa como `fornecedor`), ajustar a regra ou o seed `analytics/seeds/natureza_movimento.csv`, voltar à Task 1/2 com teste do caso, e rodar `dbt build` completo em dev para ver o efeito no gold (`banco_sem_tiny`, `caixa_mensal_realizado`, `saidas_fora_do_padrao`).

- [ ] **Step 4: Conferir a permissão** do usuário da API em `silver.natureza_movimento`: `SELECT relacl FROM pg_class WHERE oid = 'silver.natureza_movimento'::regclass` e comparar com o de `silver.stg_movimentos_banco` (que a API já lê no dbt? se não, com `gold.banco_sem_tiny`). Se faltar, montar `GRANT` num script para o Erick rodar no Konsole (admin.toml), igual ao combinado.

- [ ] **Step 5: Commit**

```bash
git add backend/scripts/ensaio_conciliacao.py
git commit -m "chore(conciliacao): ensaio somente leitura das regras novas"
```

---

### Task 4: Rota `GET /contas_pagar/lancar-no-tiny`

**Files:**
- Create: `backend/app/core/lancar_no_tiny.py`
- Modify: `backend/app/api/endpoints/contas_pagar.py`, `backend/app/core/security.py` (`QUEM_PASSA_NAS_ROTAS_DO_AGENTE`)
- Create: `docs/para-o-hsos/2026-12-09-lancar-no-tiny.md` (rota nova para o espelho `app/datacore_consultas.py` do HS.OS)
- Test: `backend/tests/test_lancar_no_tiny.py`

**Interfaces:**
- Produces (Pydantic, em `app/core/lancar_no_tiny.py`):

```python
class TituloProvavel(BaseModel):
    id: int; valor: float; vencimento: date; fornecedor: Optional[str]

class SaidaSemConta(BaseModel):
    transacao_id: str; data: date; dias_parado: int; valor: float; banco: Optional[str]
    contraparte: Optional[str]; documento: Optional[str]; descricao: Optional[str]
    natureza: str; categoria_sugerida: Optional[str]; categoria_sugerida_peso: Optional[float]
    prioridade: str; titulo_provavel: Optional[TituloProvavel] = None

class TotalDaPrioridade(BaseModel):
    prioridade: str; quantidade: int; valor: float

class BancoParado(BaseModel):
    banco: str; atualizado_em: Optional[datetime]

class LancarNoTiny(BaseModel):
    lancar: List[SaidaSemConta]            # sem título provável
    talvez_lancadas: List[SaidaSemConta]   # com título provável
    totais: List[TotalDaPrioridade]        # só de `lancar`, ordem alta, media, baixa
    conciliacao_rodada_em: Optional[datetime]
    bancos_parados: List[BancoParado]

INICIO_DA_LISTA = date(2026, 10, 1)
NATUREZAS_DA_LISTA = ("fornecedor", "imposto", "folha", "cartao", "importacao", "outros")
DIAS_BANCO_PARADO = 3

def lancar_no_tiny(db: Session, *, prioridades: list[str], semana: Optional[date]) -> LancarNoTiny
```

  - Fonte: `gold.banco_sem_tiny` com os filtros das Global Constraints; `semana` filtra `date_trunc('week', data) = date_trunc('week', :semana)`; título provável por `LEFT JOIN tiny.contas_pagar` em `casamento_provavel_titulo_id`.
  - Ordem: prioridade (alta, media, baixa), `dias_desde` desc, `transacao_id`.
  - `bancos_parados`: de `operacao.itens_escolhidos`, `atualizado_na_pluggy` nulo ou `< now() - 3 dias`.
  - Rota: `prioridade: List[str] = Query(["alta","media"])` (422 se valor fora de alta/media/baixa), `semana: Optional[date]`; `Depends(acesso.FINANCEIRO)`; entrada `"/contas_pagar/lancar-no-tiny": PAPEIS_FINANCEIRO` no mapa do agente.

- [ ] **Step 1: Testes que falham** — fixture cria `gold.banco_sem_tiny` com as colunas usadas (tipos do modelo dbt) e reaproveita as fixtures de itens/contas (`tests/test_conciliar_bancos.py`, `tests/semente_titulos.py`). Casos:
  - `test_lista_filtra_lado_natureza_iof_e_data` — receber, `divida`, `tarifa`, IOF e movimento de 30/09/2026 ficam fora; `importacao` entra;
  - `test_lista_padrao_e_alta_e_media` e `test_lista_inclui_baixa_quando_pedido`;
  - `test_lista_separa_talvez_lancadas` — com `casamento_provavel_titulo_id` vai para `talvez_lancadas` com fornecedor, valor e vencimento do título;
  - `test_lista_ordena_por_prioridade_e_dias`;
  - `test_lista_filtra_semana` — `semana=2026-11-26` (quinta) devolve a semana de 23/11;
  - `test_lista_avisa_banco_parado` — item com `atualizado_na_pluggy` de 5 dias atrás aparece em `bancos_parados`;
  - `test_totais_contam_so_lancar`;
  - `test_rota_financeiro_passa_vendas_leva_403` e `test_rota_prioridade_invalida_422`;
  - o `test_agente_capacidades.py` existente passa a cobrir a rota pelo mapa (rodar).

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd backend && .venv/bin/pytest tests/test_lancar_no_tiny.py -q`
Expected: FAIL (módulo inexistente).

- [ ] **Step 3: Implementar** módulo, rota e entrada no mapa; escrever o recado do HS.OS (rota, parâmetros, campos, "a lista esvazia sozinha quando a conta entra no Tiny e a conciliação roda").

- [ ] **Step 4: Rodar a suíte do backend**

Run: `cd backend && .venv/bin/pytest -q`
Expected: tudo PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/lancar_no_tiny.py backend/app/api/endpoints/contas_pagar.py backend/app/core/security.py backend/tests/test_lancar_no_tiny.py docs/para-o-hsos/2026-12-09-lancar-no-tiny.md
git commit -m "feat(contas-pagar): rota lancar-no-tiny sobre o banco sem Tiny"
```

---

### Task 5: Bloco "Lançar no Tiny" na Contas a Pagar

**Files:**
- Create: `frontend/src/pages/contas/lancarNoTiny.ts` (tipos espelhando a Task 4 + `fetchLancarNoTiny(params)` no padrão de `services/inadimplencia.ts`), `frontend/src/pages/contas/LancarNoTiny.tsx`, `frontend/src/pages/contas/LancarNoTiny.test.tsx`
- Modify: `frontend/src/pages/contas/TelaDeContas.tsx` (campo opcional `topo?: React.ReactNode` em `ConfiguracaoDeContas`, renderizado logo abaixo de `CabecalhoContas`), `frontend/src/pages/ContasPagar.tsx` (`topo: <LancarNoTiny />`)

**Interfaces:**
- Consumes: `GET /contas_pagar/lancar-no-tiny?prioridade=alta&prioridade=media[&prioridade=baixa][&semana=AAAA-MM-DD]` → `LancarNoTiny` (Task 4).
- Produces: `export function LancarNoTiny(): JSX.Element`.

Comportamento (sketch da spec, Parte 3): cabeçalho "Lançar no Tiny" com contagem e valor de `lancar` ("38 saídas · R$ 412 mil sem conta no Tiny") e "atualizado na conciliação de DD/MM HH:MM"; recolhível (começa aberto); chips de prioridade com total, caixa "incluir baixa", seletor de semana; tabela data · dias · valor · contraparte · descrição · natureza/sugestão ("Sugestão: 3.7 Prestador PJ (80%)"); seção "Talvez já lançado — confira antes de lançar (N)" com "→ conta {id} de R$ X, venc. DD/MM"; `Alert` warning por banco parado ("Santander sem dados desde 07/12 — saídas dele podem estar faltando"). Componentes do `design-system/ui` (`Card`, `Table`, `Badge`, `Alert`), `formatarMoeda` de `contas.ts`, `dataDeCalendario`/`diaEMes` como no `PagosNoBanco.tsx`.

- [ ] **Step 1: Testes que falham** (`LancarNoTiny.test.tsx`, mock de `fetchLancarNoTiny`):
  - `mostra contagem, total e linhas de lançar`;
  - `mostra sugestão de categoria com peso`;
  - `separa talvez já lançado com a conta provável`;
  - `incluir baixa busca de novo com prioridade baixa`;
  - `mostra aviso de banco parado`;
  - `mostra nada para lançar` (listas vazias → texto "Nada para lançar");
  - `ContasPagar.test.tsx`: a página renderiza o bloco; `ContasReceber` não.

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd frontend && npx vitest run src/pages/contas/LancarNoTiny.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implementar** serviço, componente e encaixe.

- [ ] **Step 4: Rodar suíte, tipos e lint**

Run: `cd frontend && npx vitest run && npx tsc --noEmit && npm run lint`
Expected: PASS, exceto os pré-existentes conhecidos (teste "mudar qualquer filtro volta para a página 1"; 3 erros de tsc; 1 de lint em `OpenFinance.tsx`) — nenhum novo.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/contas/lancarNoTiny.ts frontend/src/pages/contas/LancarNoTiny.tsx frontend/src/pages/contas/LancarNoTiny.test.tsx frontend/src/pages/contas/TelaDeContas.tsx frontend/src/pages/ContasPagar.tsx frontend/src/pages/ContasPagar.test.tsx
git commit -m "feat(contas-pagar): bloco Lancar no Tiny"
```

---

### Task 6: Entrega

- [ ] **Step 1:** `bash scripts/varrer.sh` — nada novo nos arquivos desta série.
- [ ] **Step 2:** merge na `main`, `git push`.
- [ ] **Step 3:** deploy `datacore-api` (o job `conciliar_bancos` roda dentro dele — `deploy/rodar-job.sh`) e `datacore-sistema` pelo EasyPanel. Se o seed mudou, deploy `datacore-dbt`.
- [ ] **Step 4:** rodar a conciliação e o `dbt build` completo na VPS (bloqueado no modo automático: pedir ao Erick ou `/permissions`), ou esperar os timers (conciliação 16:15 UTC).
- [ ] **Step 5:** conferir em produção: `operacao.conciliacao_rodadas.qualidade` com P3/P4; `GET /contas_pagar/lancar-no-tiny` com login financeiro; bloco na tela (bundle novo); `banco_sem_tiny_mensal` com imposto jun–set lançado.
- [ ] **Step 6:** atualizar a memória `project-open-finance` e a nota do vault (`_inbox/`), avisar o Erick do recado `docs/para-o-hsos/2026-12-09-lancar-no-tiny.md`.
