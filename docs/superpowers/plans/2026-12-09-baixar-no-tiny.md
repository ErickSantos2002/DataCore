# Baixar no Tiny — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A lista "Pago no banco, falta baixar no Tiny" vira fila de trabalho na aba Cobrança, com um botão que puxa do Tiny só as baixas de contas a receber, em fila própria.

**Architecture:** A fila `operacao.pedidos_atualizacao` ganha `tipo` (migration 022). Um timer novo na VPS atende só `baixas_receber` rodando `extrair_contas --tipo receber --so-reconferir`. A API ganha `POST/GET /inadimplencia/puxar-baixas` e `tiny_lido_em`/`bancos_parados` no `GET /inadimplencia/pagos-no-banco`. A tela troca o card por uma lista fixa com semana, bloco de antigos e o botão. `SQL_BASE` não muda.

**Tech Stack:** Python 3 / FastAPI / SQLAlchemy / pytest (Postgres de teste do `conftest`), bash + systemd, React + TypeScript + Vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-09-baixar-no-tiny-design.md`

## Global Constraints

- Código, comentários, interface e commits em português do Brasil.
- Repo público: sem senha, string de conexão, IP de VPS ou dado de pessoa — nem em teste (CNPJ/CPF fictícios).
- `git add` por caminho, nunca `-A`.
- `SQL_BASE` (`backend/app/core/inadimplencia.py`) **não muda**: ele decide o que é quitado em toda a Inadimplência.
- Tipos de pedido exatamente `'completa'` e `'baixas_receber'`; default `'completa'`.
- A rota `/operacao/atualizacao-manual` continua só com `completa` (a tela Meta não pode ver pedido de baixas).
- Abandono de pedido: 1 hora, igual para os dois tipos.
- Rotas de puxar baixas: `PAPEIS_FINANCEIRO`; **não** entram no mapa do agente (POST é escrita; o GET também fica fora por simplicidade).
- Antigos = `pago_em` há **mais de 90 dias** (hoje na empresa); a contagem do cabeçalho é só da lista principal.
- Semana = segunda a domingo, pela data `pago_em`.
- Acompanhamento do pedido na tela: a cada **5 s**.
- Bancos parados: item escolhido com `atualizado_na_pluggy` nulo ou de mais de **3 dias** (mesma regra/consulta do Lançar no Tiny).
- `frontend/src/services/` é a única porta de rede do frontend.

## Review Focus

1. Pedido de baixas feito enquanto um `completa` está aberto → os dois coexistem; nenhum 409 cruzado. (Task 1, teste `test_um_aberto_por_tipo`.)
2. Pesquisa do Tiny falha no meio → pedido fecha `falha`; só `obter` com erro → pedido fecha `sucesso` com detalhe de títulos não lidos. (Task 2 código de saída 3 × 1; Task 3 mapeamento.)
3. `extrair_contas` diário (sem `--so-reconferir`) continua idêntico: janela + reconferência, mesmo código de saída. (Task 2, `test_carga_diaria_inalterada`.)
4. Usuário fecha e reabre a aba durante o pedido → a tela retoma o acompanhamento pelo GET, sem novo pedido. (Task 5, teste do hook.)
5. Lista vazia na semana escolhida, ou todos os títulos antigos → mensagem de vazio na principal, bloco de antigos ainda acessível. (Task 5.)

---

### Task 1: Fila com tipo de pedido

**Files:**
- Create: `backend/migrations/022_pedidos_por_tipo.sql`
- Modify: `backend/app/services/pedidos_atualizacao.py`, `backend/app/jobs/pedido_atualizacao.py`, `backend/app/api/endpoints/operacao.py` (só para fixar `tipo="completa"` se a assinatura exigir)
- Test: `backend/tests/test_atualizacao_manual.py` (aplicar a 022 depois da 012 na fixture `schema_operacao`)

**Interfaces:**
- Produces: `TIPOS = ("completa", "baixas_receber")`; `pedir(db, usuario: str, tipo: str = "completa") -> dict`; `ultimo(db, tipo: str = "completa") -> Optional[dict]`; `pegar(db, tipo: str = "completa") -> Optional[int]`; `concluir(...)` sem mudança. Dicts ganham a chave `tipo`. CLI: `python -m app.jobs.pedido_atualizacao pegar [--tipo completa|baixas_receber]` (default `completa`). `PedidoEmAndamento` igual.

- [ ] **Step 1: Testes que falham** em `test_atualizacao_manual.py`:
  - `test_um_aberto_por_tipo`: `pedir(db,"a","completa")` e `pedir(db,"b","baixas_receber")` ambos sucedem; segundo `pedir(db,"c","baixas_receber")` levanta `PedidoEmAndamento` com `pedido["tipo"] == "baixas_receber"`.
  - `test_pegar_so_do_tipo`: com um `baixas_receber` pendente, `pegar(db)` → `None`; `pegar(db, "baixas_receber")` → id dele.
  - `test_ultimo_por_tipo`: `ultimo(db)` ignora pedido `baixas_receber`.
  - `test_cli_pegar_tipo`: `_fila("pegar", "--tipo", "baixas_receber")` imprime o id.
  - `test_rota_existente_so_completa`: `GET /operacao/atualizacao-manual` com só um `baixas_receber` na fila → `null`.
  - `test_tipo_invalido`: `pedir(db,"a","outro")` → `ValueError`.
- [ ] **Step 2:** `cd backend && .venv/bin/pytest tests/test_atualizacao_manual.py -q` → falham.
- [ ] **Step 3: Migration 022** (mesmo cabeçalho/estilo da 012, com `BEGIN/COMMIT` e bloco de rollback comentado): `ALTER TABLE ... ADD COLUMN IF NOT EXISTS tipo TEXT NOT NULL DEFAULT 'completa' CHECK (tipo IN ('completa','baixas_receber'))`; `DROP INDEX IF EXISTS operacao.pedidos_atualizacao_um_aberto`; `CREATE UNIQUE INDEX ... pedidos_atualizacao_um_aberto_por_tipo ON operacao.pedidos_atualizacao (tipo) WHERE concluido_em IS NULL`; `COMMENT ON COLUMN ... tipo`.
- [ ] **Step 4:** Implementar o tipo no serviço e na CLI (validar `tipo in TIPOS`; `_COLUNAS` inclui `tipo`; `_abandonar_velhos` continua sem filtro de tipo).
- [ ] **Step 5:** `.venv/bin/pytest tests/test_atualizacao_manual.py -q` → passa; `.venv/bin/pytest -q` inteiro sem regressão.
- [ ] **Step 6: Commit** `feat(operacao): fila de pedidos por tipo (022)`.

### Task 2: `extrair_contas --so-reconferir`

**Files:**
- Modify: `backend/app/jobs/extrair_contas.py`
- Test: `backend/tests/test_extrair_contas_reconferir.py` (novo; API falsa com `pesquisar_contas`, `pesquisar_contas_em_aberto`, `obter_conta`; tabelas pelo padrão dos testes existentes de `tiny.contas_receber`)

**Interfaces:**
- Produces: opção `--so-reconferir` (mutuamente exclusiva com `--sem-reconferir`); códigos de saída: `0` ok, `1` só `obter` com erro, `3` alguma pesquisa falhou. Contagem `"receber: reconferida": 1` em `registro.contagens` quando a reconferência de receber terminou a pesquisa (a Task 4 lê isso).

- [ ] **Step 1: Testes que falham:**
  - `test_so_reconferir_nao_pesquisa_janela`: com `--so-reconferir`, `pesquisar_contas` nunca é chamado; `pesquisar_contas_em_aberto` é.
  - `test_so_reconferir_obtem_so_quem_saiu`: banco tem ids 1, 2, 3 abertos; Tiny em aberto devolve 1 e 2 iguais ao banco → `obter_conta` chamado só para `"3"`.
  - `test_pesquisa_falha_sai_3`: `pesquisar_contas_em_aberto` levanta `TinyAPIError` → `main([...])` retorna 3; contagens sem `"receber: reconferida"`.
  - `test_obter_falha_sai_1_e_marca_reconferida`: `obter_conta` levanta `TinyAPIError` para um id → retorna 1; contagens têm `"receber: reconferida": 1`.
  - `test_carga_diaria_inalterada`: sem a opção, `pesquisar_contas` e `pesquisar_contas_em_aberto` são chamados (comportamento de hoje).
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar: `processar` devolve `(contagem, erros, pesquisa_ok: bool)`; com `so_reconferir` o gerador da janela é `iter(())`; `_carregar` retorna `3` se alguma `pesquisa_ok` for falsa, senão `1 if erros else 0`, e grava `tudo[f"{tipo}: reconferida"] = 1` quando a reconferência daquele tipo pesquisou com sucesso e não foi `--sem-reconferir`. Atualizar a docstring do módulo com o uso do botão.
- [ ] **Step 4:** testes passam; suíte inteira sem regressão.
- [ ] **Step 5: Commit** `feat(extrair_contas): --so-reconferir para o botão de baixas`.

### Task 3: Fila de baixas na VPS

**Files:**
- Create: `deploy/atender-baixas.sh`, `deploy/systemd/datacore-baixas-receber.service`, `deploy/systemd/datacore-baixas-receber.timer`
- Modify: `deploy/atender-pedidos.sh` (`fila pegar --tipo completa`), `backend/README.md` (tabela de timers e passo de instalação)

**Interfaces:**
- Consumes: CLI da Task 1 (`pegar --tipo baixas_receber`, `concluir`); códigos da Task 2.

- [ ] **Step 1:** `atender-baixas.sh`, no molde do `atender-pedidos.sh`: `pegar --tipo baixas_receber`; sem pedido sai calado; `esperar_unidade "tiny-extrator@extrair_contas.service"` e `"tiny-extrator-contas-varredura.service"`; roda `ORIGEM_FORCADA=manual "$DIR/rodar-job.sh" extrair_contas --tipo receber --so-reconferir`; mapeia código: `0` → `concluir ID sucesso`; `1` → `concluir ID sucesso "alguns títulos não foram lidos do Tiny — veja Importações"`; outro → `concluir ID falha "extrair_contas saiu com N"`.
- [ ] **Step 2:** unidade `oneshot` e timer `minutely`/`AccuracySec=5s`, comentário de instalação como o de `datacore-atualizacao-manual.*`.
- [ ] **Step 3:** `atender-pedidos.sh` passa `--tipo completa` ao `pegar`.
- [ ] **Step 4:** `bash -n deploy/atender-baixas.sh deploy/atender-pedidos.sh` sem saída; `shellcheck` nos dois se instalado (sem avisos novos).
- [ ] **Step 5:** `backend/README.md`: linha do timer novo e o bloco `cp`/`systemctl enable --now datacore-baixas-receber.timer`.
- [ ] **Step 6: Commit** `feat(deploy): fila de baixas de contas a receber`.

### Task 4: API — puxar baixas, Tiny lido em, bancos parados

**Files:**
- Modify: `backend/app/api/endpoints/inadimplencia.py`, `backend/app/core/inadimplencia.py`, `backend/app/core/security.py`, `backend/app/core/lancar_no_tiny.py` (só para expor a consulta de bancos parados para reuso)
- Create: `docs/para-o-hsos/2026-12-09-baixar-no-tiny.md`
- Test: `backend/tests/test_inadimplencia_api.py`, `backend/tests/test_inadimplencia_pago_no_banco.py`

**Interfaces:**
- Consumes: `pedidos_atualizacao.pedir/ultimo(..., tipo="baixas_receber")` (Task 1); contagem `"receber: reconferida"` (Task 2).
- Produces: `POST /inadimplencia/puxar-baixas` → 202 `PedidoDeAtualizacao` (reusar o modelo de `operacao.py`, com `tipo`), 409 `{"mensagem", "pedido"}` igual ao da rota de operação; `GET /inadimplencia/puxar-baixas` → pedido ou `null`. `PagosNoBanco.tiny_lido_em: Optional[datetime]` = `max(fim)` de `operacao.execucoes_job` com `job = 'extrair_contas'` e `contagens ? 'receber: reconferida'`. `EstadoDaConciliacao.bancos_parados: List[BancoParado]` (modelo de `lancar_no_tiny`), mesma consulta `SQL_BANCOS_PARADOS` com `DIAS_BANCO_PARADO`.

- [ ] **Step 1: Testes que falham:**
  - `test_puxar_baixas_cria_pedido`: POST como financeiro → 202, `tipo == "baixas_receber"`; segundo POST → 409 com o mesmo `id` no `pedido`.
  - `test_puxar_baixas_nao_trava_completa`: com pedido `baixas_receber` aberto, `POST /operacao/atualizacao-manual` como admin → 202.
  - `test_puxar_baixas_papel`: usuário sem papel financeiro → 403; token de agente → 403 (fora do mapa).
  - `test_tiny_lido_em`: duas execuções `extrair_contas`, só a mais antiga com `receber: reconferida` → `tiny_lido_em` é o `fim` dela; nenhuma → `null`.
  - `test_bancos_parados_no_estado`: item escolhido com `atualizado_na_pluggy` de 5 dias → aparece em `conciliacao.bancos_parados`; de 1 dia → não.
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** Implementar; `security.py` ganha `"/inadimplencia/puxar-baixas": PAPEIS_FINANCEIRO`.
- [ ] **Step 4:** Recado HS.OS (mesmo formato de `docs/para-o-hsos/2026-12-09-lancar-no-tiny.md`): campos novos de `pagos-no-banco` e a diferença lista (títulos, valor do título) × `gold.semana_pelo_banco.recebido_ainda_sem_baixa` (movimentos, valor do movimento, só muda no dbt).
- [ ] **Step 5:** testes passam; suíte inteira sem regressão.
- [ ] **Step 6: Commit** `feat(inadimplencia): puxar baixas do Tiny e frescor da lista`.

### Task 5: Tela — lista fixa, semana, antigos e botão

**Files:**
- Modify: `frontend/src/services/inadimplencia.ts`, `frontend/src/pages/inadimplencia/PagosNoBanco.tsx`, `frontend/src/pages/inadimplencia/AbaCobranca.tsx`, `frontend/src/pages/inadimplencia/useInadimplencia.ts`, `frontend/src/pages/inadimplencia/servidorFalso.ts`
- Create: `frontend/src/pages/inadimplencia/pagosNoBanco.ts` (helpers puros), `frontend/src/pages/inadimplencia/usePuxarBaixas.ts`, `frontend/src/pages/inadimplencia/PagosNoBanco.test.tsx`

**Interfaces:**
- Consumes: Task 4 (rotas e campos).
- Produces (services): `pedirPuxarBaixas(): Promise<PedidoDeAtualizacao>` (409 com pedido → devolve o pedido, como `pedirAtualizacaoManual`); `fetchUltimoPuxarBaixas(): Promise<PedidoDeAtualizacao | null>`; `PagosNoBanco` com `tiny_lido_em: string | null` e `conciliacao.bancos_parados: { banco: string; atualizado_em: string | null }[]`.
- Helpers (`pagosNoBanco.ts`): `segundaDaSemana(data: string): string` ("AAAA-MM-DD" da segunda); `separarAntigos(titulos, hoje: Date): { principais; antigos }` (antigo = `pago_em` mais de 90 dias antes de `hoje`); `semanasDosTitulos(titulos): { value; label: "Semana de DD/MM" }[]` (distintas, mais recente primeiro); `textoTinyLido(iso: string | null, agora: Date): string` → `"Tiny lido hoje às HH:MM"`, `"Tiny lido em DD/MM às HH:MM"`, ou `"Tiny ainda não lido"` (horário de Brasília, reusar `diaEHora` de `pages/contas/lancarNoTiny.ts`).
- Hook `usePuxarBaixas(aoConcluir: () => void)`: `{ pedido, aberto, enviando, pedir }`; retoma acompanhamento se o GET inicial vier aberto; consulta a cada 5 s enquanto aberto; ao fechar com `sucesso` chama `aoConcluir` e mostra toast (com o `detalhe` como aviso se houver); `falha`/`abandonado` → toast de erro com detalhe.

- [ ] **Step 1: Testes que falham** (`PagosNoBanco.test.tsx` + testes dos helpers):
  - helpers: `segundaDaSemana("2026-12-13") === "2026-12-07"`; `separarAntigos` com `pago_em` a 90 e 91 dias → 90 fica na principal, 91 vai para antigos; `textoTinyLido` hoje/outro dia/nulo.
  - lista sempre visível (sem clicar em card), cabeçalho com contagem e valor só da principal.
  - escolher semana filtra a principal; semana sem itens → "Nenhum título pago no banco esperando baixa nesta semana."
  - bloco "Antigos — mais de 90 dias, conferir (N · R$ X)" recolhido; clicar abre.
  - botão "Puxar baixas do Tiny": clique → POST; enquanto aberto mostra "Puxando do Tiny…" e fica desabilitado; com `iniciado_em` nulo há mais de 1 min continua "Puxando do Tiny…" (sem estado extra); ao `sucesso` chama recarregar.
  - pedido já aberto no GET inicial → mostra "Puxando do Tiny…" sem POST.
  - `bancos_parados` não vazio → aviso "Banco X sem leitura desde DD/MM" (ou "sem leitura" se nulo).
- [ ] **Step 2:** `cd frontend && npx vitest run src/pages/inadimplencia` → falham.
- [ ] **Step 3:** Implementar. Em `AbaCobranca`: remover `CardPagosNoBanco` e o estado `verPagos`; a grade de KPIs fica com 5 cards (ajustar as classes de coluna para não sobrar um sozinho); `ListaPagosNoBanco` logo abaixo, recolhível pelo cabeçalho (aberta por padrão). `aoConcluir` recarrega pagos, resumo, empresas e fila (`recarregar` de cada `useBusca`). `usePagosNoBanco` recarrega também em `window` `focus` e `visibilitychange` para visível.
- [ ] **Step 4:** `npx vitest run` inteiro, `npx tsc --noEmit`, `npm run lint` — sem falhas novas (o teste "mudar qualquer filtro volta para a página 1" e os 3 erros de tsc/1 de lint em `OpenFinance.tsx` já falham na main).
- [ ] **Step 5: Commit** `feat(inadimplencia): lista de baixas fixa com botão de puxar do Tiny`.

### Task 6: Ajustes herdados da entrega 3

**Files:**
- Modify: `backend/app/services/cobranca.py` e o que os passos abaixo apontarem
- Test: `backend/tests/test_inadimplencia_pago_no_banco.py`

- [ ] **Step 1: Anotação do ciclo.** Teste `test_ciclo_fechado_pelo_tiny_nao_diz_banco`: empresa com dois vencidos; um baixado no Tiny, outro pago no banco **não vencido** (ou de outra empresa) → ao fechar o ciclo, a anotação não é "Pago no banco (falta baixa no Tiny).". Rodar; se já passa, registrar no relatório que o caso não se reproduz e seguir. Se falha: `pelo_banco` passa a exigir que **todo** título vencido que ainda pesava no ciclo esteja `pago_no_banco` (nenhum quitado só pelo Tiny entre eles).
- [ ] **Step 2: Aviso do provável sem "(banco)".** `grep -rn "provável" frontend/src/pages/inadimplencia backend/app/core/inadimplencia.py`; se o texto do aviso do casamento provável não diz que veio do banco, acrescentar " (banco)" ao rótulo e ajustar o teste que o fixa. Se não existir aviso de provável nessas telas, registrar no relatório e seguir.
- [ ] **Step 3: Tempo do resumo.** Medir `GET /inadimplencia/resumo` sem filtros no Postgres de teste com os dados das fixtures e, se houver acesso, `EXPLAIN ANALYZE` do `SQL_BASE` em produção pelo cadastro (`bancos.conectar("datacore")`, só leitura). Mexer só se passar de 1 s; senão anotar o número no relatório.
- [ ] **Step 4:** suíte inteira passa.
- [ ] **Step 5: Commit** `fix(inadimplencia): ajustes herdados da cobrança pela conciliação`.

### Task 7: Entrega (controlador)

- [ ] **Step 1:** Migration 022 em produção **antes** do deploy da API: `bash scripts/migrar_tiny.sh 022_pedidos_por_tipo.sql` — pedir permissão ao Erick (usa admin); conferir depois que só existe o índice `pedidos_atualizacao_um_aberto_por_tipo`.
- [ ] **Step 2:** Merge local na main, varredura (`scripts/varrer.sh`), push; deploy `datacore-api` e `datacore-sistema` pelo EasyPanel (conferir rota no openapi e o bundle).
- [ ] **Step 3:** VPS (pedir autorização para o `ssh vps62`): copiar `deploy/atender-baixas.sh`, `deploy/atender-pedidos.sh` para `/opt/datacore-jobs/`, as duas unidades novas para `/etc/systemd/system/`, `systemctl daemon-reload && systemctl enable --now datacore-baixas-receber.timer`.
- [ ] **Step 4:** Ponta a ponta: um pedido pelo POST (ou pela tela), acompanhar até fechar; anotar tempo, resultado, `tiny_lido_em` novo e a execução em Importações com origem manual.
