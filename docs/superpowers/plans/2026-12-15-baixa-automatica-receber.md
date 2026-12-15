# Baixa automática no Tiny do a receber casado — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** botão na aba Conciliação que baixa no Tiny, por fila e job na VPS, os títulos a receber com casamento forte, registrando cada tentativa.

**Architecture:** a API calcula a prévia e grava um pedido (com os ids escolhidos) na fila `operacao.pedidos_atualizacao`, tipo `baixar_receber`. Um timer na VPS pega o pedido, roda `app.jobs.baixar_receber` dentro do container da API (revalida no Tiny, baixa um a um, grava em `operacao.baixas_tiny`) e depois a reconferência do 1.3. A tela acompanha pelo GET do pedido.

**Tech Stack:** FastAPI + SQLAlchemy `text()`, PostgreSQL (migration SQL manual), `requests` (TinyAPI v2), React + TypeScript + vitest, bash + systemd.

**Spec:** `docs/superpowers/specs/2026-12-15-baixa-automatica-receber-design.md` (ler antes de qualquer task).

## Global Constraints

- Código, comentários, interface em português do Brasil; commits conventional, **sem acento**, com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Repo público: nada de nome real de cliente, conta, token, IP. Dados de teste fictícios.
- `git add` por caminho, nunca `-A`. Testes do backend: `cd backend && .venv/bin/pytest -q <arquivo>` (Postgres de `docker-compose.test.yml` já sobe com `docker compose -f docker-compose.test.yml up -d --wait`).
- Testes do front: `cd frontend && npx vitest run <arquivo>`; a suíte inteira passa em `TZ=UTC` e `TZ=America/Sao_Paulo` (falha pré-existente aceita: "mudar qualquer filtro volta para a página 1" em `Inadimplencia.test.tsx`). Lint não sobe; prettier nos arquivos tocados.
- Só **a receber** e só `forca = 'forte'`; título `situacao = 'aberto'` (parcial fora).
- Rotas novas: dependência `acesso.DIRETORIA` (como o router de `financeiro_conciliacao.py`) e **fora** de `ROTAS_DO_AGENTE`.
- Variável de ambiente: `TINY_CONTA_DESTINO_POR_CONTA`, JSON `{"<chave de operacao.contas_bancarias>": "<nome da conta no Tiny>"}`.
- Sufixo do histórico: `" · baixado pelo DataCore (conciliação DD/MM/AAAA)"` (data do movimento), depois do histórico atual, total ≤ 300 caracteres cortando o histórico original.
- Resultados de uma tentativa: `baixado` | `ja_pago_no_tiny` | `divergente` | `erro`.

## Review Focus

1. Título pago no Tiny entre a prévia e o job → `ja_pago_no_tiny`, sem POST. (Task 4, `test_ja_pago_no_tiny_nao_baixa`)
2. Resposta do POST perdida (timeout) com a baixa feita no Tiny → relê e registra `baixado`, sem segundo POST. (Task 4, `test_timeout_com_baixa_feita_conta_como_baixado`)
3. Mesmo título pedido duas vezes / job rodado duas vezes → uma baixa só (índice único + filtro de elegibilidade). (Tasks 1 e 2)
4. Valor no Tiny diferente do DataCore (título editado) → `divergente`, sem POST. (Task 4)
5. Histórico original longo (perto de 300) → sufixo inteiro preservado, original cortado. (Task 3, `test_historico_corta_original_e_mantem_sufixo`)

---

### Task 1: Migration 024 e fila com parâmetros

**Files:**
- Create: `backend/migrations/024_baixas_tiny.sql`
- Modify: `backend/app/services/pedidos_atualizacao.py`, `backend/app/jobs/pedido_atualizacao.py`
- Test: `backend/tests/test_baixas_tiny_fila.py` (fixture aplica 012, 022, 024 como `test_atualizacao_manual.py:26`)

**Interfaces:**
- Produces:
  - tabela `operacao.baixas_tiny (id bigserial pk, pedido_id int null references operacao.pedidos_atualizacao, titulo_id bigint not null, id_tiny text not null, transacao_id text, criterio text, valor numeric not null, data_baixa date, conta_destino text, resultado text not null check in (baixado, ja_pago_no_tiny, divergente, erro), detalhe text, pedido_por text, criado_em timestamptz not null default now())`; índice único parcial `baixas_tiny_uma_baixa_por_titulo ON (titulo_id) WHERE resultado = 'baixado'`.
  - `pedidos_atualizacao.tipo` aceita `'baixar_receber'` (recriar o CHECK da 022); coluna nova `parametros jsonb` nula.
  - Migration com bloco REVERSÃO comentado e GRANT de leitura/escrita para o usuário da aplicação igual ao da 012/019 (copiar o padrão).
  - `pedidos_atualizacao.TIPOS = ("completa", "baixas_receber", "baixar_receber")`
  - `pedir(db, usuario, tipo="completa", parametros: Optional[dict] = None) -> dict` (grava `parametros`; `_COLUNAS` passa a incluir `parametros`)
  - `parametros(db, pedido_id: int) -> Optional[dict]`
  - CLI: `python -m app.jobs.pedido_atualizacao pegar --tipo baixar_receber` funciona.

- [ ] **Step 1:** testes `test_baixar_receber_e_tipo_valido` (pedir com tipo novo e `parametros={"titulos":[1,2]}` devolve o pedido com `parametros` igual), `test_parametros_le_do_pedido`, `test_um_aberto_por_tipo_vale_para_baixar_receber` (segundo `pedir` → `PedidoEmAndamento`), `test_indice_impede_duas_baixas_do_mesmo_titulo` (dois INSERT `resultado='baixado'` mesmo `titulo_id` → `IntegrityError`; um `baixado` + um `erro` passa).
- [ ] **Step 2:** rodar, ver falhar.
- [ ] **Step 3:** migration + serviço.
- [ ] **Step 4:** rodar o arquivo novo e `tests/test_atualizacao_manual.py` (não pode quebrar); passar.
- [ ] **Step 5:** commit `feat(conciliacao): fila e registro da baixa no tiny`.

### Task 2: Elegibilidade e prévia (`app/core/baixa_tiny.py`)

**Files:**
- Create: `backend/app/core/baixa_tiny.py`
- Modify: `backend/app/core/config.py` (campo `TINY_CONTA_DESTINO_POR_CONTA: Optional[str] = None`)
- Test: `backend/tests/test_baixa_tiny_elegiveis.py` (reusar fixtures de `test_financeiro_conciliacao.py`: `base`, `titulos`, `rodar`, `extrato`; aplicar a 024 e a 023)

**Interfaces:**
- Consumes: Task 1 (tabela `baixas_tiny`); `_BASE` e `_casado_aberto` não são importáveis de forma limpa — montar o SQL próprio com `DE_ONDE_MOVIMENTOS`, `MOVIMENTO_EXTERNO`, `FILTRO_TITULOS_BASE` de `app/core/conciliacao_sql.py`, juntando `operacao.contas_bancarias` por `conta_id` (de `operacao.pluggy_transacoes t`) para obter a `chave`.
- Produces:
  ```python
  @dataclass(frozen=True)
  class Elegivel:
      titulo_id: int; id_tiny: str; nome: str | None; documento: str | None
      numero: str | None; vencimento: date | None; valor: Decimal; historico: str | None
      transacao_id: str; data_movimento: date; banco: str; conta_chave: str
      criterio: str; conta_destino: str | None   # None = conta sem nome no mapa

  def mapa_de_contas() -> dict[str, str]          # lê settings; JSON inválido/vazio → {}
  def elegiveis(db: Session, ids: Optional[Sequence[int]] = None) -> list[Elegivel]
      # todos que cumprem a regra da spec (incluindo os sem conta_destino);
      # com ids, só esses. Ordem: valor desc, titulo_id.
  ```
  Regra: `lado='receber'`, `forca='forte'`, `lower(situacao)='aberto'`, não excluído/cancelado/sócio (`FILTRO_TITULOS_BASE`, param `socios` de `documentos_socios()`), movimento existe no universo atual, sem linha `resultado='baixado'` em `operacao.baixas_tiny`.

- [ ] **Step 1:** testes: `test_forte_aberto_entra_com_conta_destino` (mapa com a chave da conta Santander do fixture → `conta_destino` preenchido, `data_movimento` = data do lançamento); `test_provavel_fica_fora`; `test_parcial_fica_fora`; `test_pago_fica_fora`; `test_ja_baixado_fica_fora` (linha `baixado` em `baixas_tiny`); `test_conta_sem_mapa_vem_sem_destino`; `test_filtra_por_ids`; `test_mapa_invalido_vira_vazio`.
- [ ] **Step 2:** falhar. **Step 3:** implementar. **Step 4:** passar.
- [ ] **Step 5:** commit `feat(conciliacao): elegiveis para baixa no tiny`.

### Task 3: `TinyAPI.baixar_conta_receber`

**Files:**
- Modify: `backend/app/services/tiny_api.py`
- Test: `backend/tests/test_tiny_api_baixar.py` (sessão `requests` falsa, sem rede)

**Interfaces:**
- Produces:
  ```python
  class TinyConexaoPerdida(TinyAPIError): ...   # rede/timeout no POST: resultado desconhecido
  class TinyJaPago(TinyAPIError): ...           # "já foi paga" no texto do erro

  def historico_da_baixa(original: str | None, data_movimento: date) -> str   # função de módulo

  def baixar_conta_receber(self, id_tiny: str, data: date, valor: Decimal,
                           conta_destino: str, historico: str) -> None
  ```
  POST `conta.receber.baixar.php`, `data=` form com `token`, `formato=json`, `conta=json.dumps({"conta": {...}})` — confirmar com a doc (spec, seção "O que é mandado") se o JSON vai embrulhado em `{"conta": ...}`; campos `id`, `data` (`dd/mm/aaaa`), `valorPago` (número com ponto), `contaDestino`, `historico`. Usa `_aguardar`/`_ajustar_ritmo`; **sem** o retry do `_get`. Sucesso = `retorno.status == "OK"` e todo `registros[].registro.status == "OK"`. Erro com "já foi paga" (case-insensitive, em `retorno.erros` ou no registro) → `TinyJaPago`. Outro erro → `TinyAPIError`. `requests.RequestException`/JSON inválido → `TinyConexaoPerdida`. HTTP 429 → esperar `ESPERA_APOS_BLOQUEIO` e repetir (429 não fez a baixa).

- [ ] **Step 1:** testes: `test_baixar_manda_campos` (confere método POST, URL, `valorPago` 1500.0, data `01/12/2026`, contaDestino, historico); `test_baixar_ok_status_2_e_3` (as duas formas de sucesso da doc); `test_baixar_ja_paga_levanta_tinyjapago`; `test_baixar_erro_generico`; `test_baixar_timeout_levanta_conexao_perdida` (um POST só); `test_historico_sufixo` (`"Ref. a NF nº 123"` → `"Ref. a NF nº 123 · baixado pelo DataCore (conciliação 01/12/2026)"`; `None` → só o sufixo sem o separador inicial); `test_historico_corta_original_e_mantem_sufixo` (original de 299 chars → total 300, termina no sufixo).
- [ ] **Step 2–4:** falhar, implementar, passar (+ `tests/test_extrair_contas_reconferir.py` segue verde).
- [ ] **Step 5:** commit `feat(tiny): baixa de conta a receber`.

### Task 4: Job `app/jobs/baixar_receber.py`

**Files:**
- Create: `backend/app/jobs/baixar_receber.py`
- Test: `backend/tests/test_job_baixar_receber.py` (ApiFalsa no estilo de `test_extrair_contas_reconferir.py`, banco de teste real com as fixtures da Task 2)

**Interfaces:**
- Consumes: Task 1 (`parametros`, `concluir` não — quem fecha o pedido é o shell), Task 2 (`elegiveis`), Task 3 (`baixar_conta_receber`, `historico_da_baixa`, exceções), `app/services/execucao.py` (registro em `execucoes_job`, job `baixar_receber`, como os outros jobs).
- Produces:
  ```python
  def processar(db: Session, api, pedido_id: int, pedido_por: str | None) -> dict[str, int]
      # contagens {"baixado", "ja_pago_no_tiny", "divergente", "erro"}
  def main(argv=None) -> int   # `python -m app.jobs.baixar_receber --pedido 42`
      # 0 = só baixado/ja_pago; 4 = algum divergente/erro; 1 = exceção (sem token, pedido sem parametros)
  ```
  Por id pedido: não está em `elegiveis(db, ids)` → `divergente` "deixou de ser elegível desde a prévia"; sem `conta_destino` → `divergente` "conta sem nome do Tiny configurado". Senão `api.obter_conta("receber", id_tiny)`: situação paga → `ja_pago_no_tiny`; aberta com valor ≠ → `divergente` (detalhe com os dois valores); aberta com valor = → POST. `TinyJaPago` → `ja_pago_no_tiny`. `TinyConexaoPerdida` → `obter_conta` de novo: paga → `baixado` (detalhe "confirmado relendo"); aberta → um novo POST; falhou de novo → `erro`. `TinyAPIError` → `erro` com o texto. Cada tentativa = uma linha em `baixas_tiny`, commit por título. Erro num título não para os outros. Ler a situação/valor do `obter_conta` como o extrator lê (`situacao`, `valor` — conferir nomes em `extrair_contas.py`).

- [ ] **Step 1:** testes: `test_baixa_os_elegiveis_e_registra`; `test_ja_pago_no_tiny_nao_baixa` (zero POST); `test_valor_diferente_e_divergente` (zero POST); `test_timeout_com_baixa_feita_conta_como_baixado` (1 POST); `test_timeout_e_continua_aberto_tenta_mais_uma_vez`; `test_erro_num_nao_para_os_outros`; `test_id_que_saiu_da_elegibilidade_e_divergente`; `test_rodar_duas_vezes_nao_baixa_de_novo`; `test_main_codigos_de_saida` (0 e 4).
- [ ] **Step 2–4.**
- [ ] **Step 5:** commit `feat(conciliacao): job que baixa no tiny o a receber casado`.

### Task 5: Rotas

**Files:**
- Modify: `backend/app/api/endpoints/financeiro_conciliacao.py`
- Test: `backend/tests/test_financeiro_conciliacao_baixar.py`

**Interfaces:**
- Consumes: Tasks 1 e 2.
- Produces (prefixo `/financeiro/conciliacao`):
  - `GET /baixar-no-tiny` → `{"itens": [ItemDaBaixa], "total": {"quantidade": int, "valor": float}, "sem_conta": [ItemDaBaixa]}`; `ItemDaBaixa = {titulo_id, nome, documento, numero, vencimento, valor, data_movimento, banco, criterio, conta_destino}`. `itens` = com `conta_destino`; `sem_conta` = sem.
  - `POST /baixar-no-tiny` corpo `{"titulos": [int, ...]}` (1..500, sem repetidos) → 202 com o pedido; algum id fora dos `itens` atuais → 409 `{"mensagem", "fora": [ids]}`; pedido aberto → 409 `{"mensagem", "pedido"}` (como `inadimplencia.py:126-135`). Grava `parametros={"titulos": [...]}`, `pedido_por=usuario.username`.
  - `GET /baixar-no-tiny/pedido` → `null` ou `{pedido: PedidoDeAtualizacao-like + parametros, resumo: {baixado, ja_pago_no_tiny, divergente, erro} | null, problemas: [{titulo_id, nome, numero, valor, resultado, detalhe}]}` (problemas = linhas não `baixado` do pedido).
- [ ] **Step 1:** testes: `test_previa_separa_sem_conta`; `test_post_grava_pedido_com_ids`; `test_post_id_fora_409`; `test_post_com_pedido_aberto_409`; `test_get_pedido_com_resumo_e_problemas`; `test_so_diretoria` (papel financeiro → 403); `test_fora_do_agente` (rota não está em `ROTAS_DO_AGENTE`; `tests/test_agente_capacidades.py` segue verde).
- [ ] **Step 2–4.** Rodar também `tests/test_financeiro_conciliacao.py`.
- [ ] **Step 5:** commit `feat(conciliacao): rotas da baixa no tiny`.

### Task 6: VPS — script e timer

**Files:**
- Create: `deploy/atender-baixar-receber.sh`, `deploy/systemd/datacore-baixar-receber.service`, `deploy/systemd/datacore-baixar-receber.timer`
- Modify: `backend/README.md` (seção de jobs/timers: uma linha com o timer novo e o comando de instalação)

**Interfaces:** copiar a estrutura de `deploy/atender-baixas.sh` e das units `datacore-baixas-receber.*`. Diferenças: `pegar --tipo baixar_receber`; espera as mesmas unidades e **também** `datacore-baixas-receber.service`; roda `docker exec <container> python -m app.jobs.baixar_receber --pedido "$PEDIDO"` com `ORIGEM_FORCADA=manual` via `rodar-job.sh` se ele aceitar args do job (ler `rodar-job.sh`); depois, **sempre que alguma baixa foi tentada** (códigos 0 e 4), `extrair_contas --tipo receber --so-reconferir`; fecha o pedido: 0 → sucesso; 4 → sucesso com detalhe "alguns títulos não foram baixados — veja o resumo"; outro → falha.
- [ ] **Step 1:** `bash -n deploy/atender-baixar-receber.sh` e `systemd-analyze verify` nas units (se disponível localmente; senão só `bash -n`).
- [ ] **Step 2:** commit `feat(deploy): timer da baixa no tiny`.

### Task 7: Tela — bloco "Baixar no Tiny"

**Files:**
- Create: `frontend/src/pages/financeiro/BaixarNoTiny.tsx`, `frontend/src/pages/financeiro/BaixarNoTiny.test.tsx`
- Modify: `frontend/src/services/conciliacao.ts` (tipos + `fetchBaixarNoTiny()`, `pedirBaixaNoTiny(titulos: number[])`, `fetchPedidoDeBaixa()`), `frontend/src/pages/financeiro/AbaConciliacao.tsx` (renderiza `<BaixarNoTiny />` entre os cards e "Pendências")

**Interfaces:** consome as rotas da Task 5. Componente busca os próprios dados (como `AbaConciliacao`). Primitivos de `../../design-system/ui` (Card, Table, Button, Modal com prop `erro`, Alert, Badge, Checkbox se existir — senão `input type=checkbox` com `focus-visible:ring-2`). Sem hex, sem paleta crua.
Comportamento (spec, seção "Tela"): título "Baixar no Tiny"; linha-resumo "N títulos a receber pagos no banco (casamento forte) · R$ X"; tabela com checkbox por linha (todos marcados ao carregar) e "marcar todos"; botão "Baixar N títulos no Tiny (R$ X)" desabilitado com 0 marcados; Modal de confirmação com o texto "Isto baixa N títulos no Tiny e não se desfaz por aqui. Baixa errada se estorna à mão no Tiny."; durante pedido aberto: "Baixando no Tiny… (pedido às HH:MM por <usuario>)" e consulta a cada 10 s (`setInterval` limpo no unmount); concluído: "X baixados · Y já estavam pagos no Tiny · Z com problema" + lista dos problemas com motivo, e recarrega a prévia; `sem_conta` não vazio → nota "N fora: conta sem correspondente no Tiny configurado (<bancos>)"; 409 do POST → Alert com a mensagem; falha de rede → `Alert variant="danger"`. Prévia vazia e sem pedido → o bloco não aparece.
- [ ] **Step 1:** testes: `mostra a previa com todos marcados e o total`; `desmarcar muda o total do botao`; `confirmar chama pedirBaixaNoTiny com os ids marcados`; `pedido aberto desabilita e mostra andamento`; `pedido concluido mostra resumo e problemas`; `sem_conta mostra a nota`; `409 mostra Alert`; `sem itens e sem pedido nao renderiza`. (Fake timers para o polling.)
- [ ] **Step 2–4.** Suíte do front nos dois fusos; lint; prettier nos arquivos tocados.
- [ ] **Step 5:** commit `feat(conciliacao): bloco baixar no tiny na aba conciliacao`.

## Entrega (sessão principal, não subagente)

1. Revisão final da branch inteira; merge na `main`; varrer; push.
2. Migration 024 em produção (scp → docker cp → psql, autorização de 07/12).
3. Exemplo de `TINY_CONTA_DESTINO_POR_CONTA` no clipboard com as 4 chaves BANK de `operacao.contas_bancarias`; **Erick** preenche os nomes do Tiny no `datacore-api`.
4. Deploy `datacore-api` e `datacore-sistema`; instalar timer na VPS (`ssh vps62`, pedir autorização na hora).
5. **Primeira baixa real com 1 título**, escolhido com o Erick, conferida no Tiny antes de liberar o lote.
