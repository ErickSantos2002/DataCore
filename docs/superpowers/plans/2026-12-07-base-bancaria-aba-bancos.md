# Base bancária + aba Bancos — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gravar no `datacore` tudo o que a Pluggy entrega dos bancos (saldos completos, extrato, cartões, investimentos, empréstimos, foto diária de saldo) e mostrar a posição de caixa real numa aba Bancos do Gerenciamento Financeiro.

**Architecture:** Uma função `sincronizar_item(db, item_id)` lê tudo de um item na Pluggy e grava em tabelas `operacao.pluggy_*`. Dois gatilhos chamam a função: o webhook (`item/created|updated|login_succeeded`) e um job diário de reserva. As regras de negócio (banco pelo código, disponível por banco, classe do movimento, contraparte, sinal de caixa) moram num módulo puro. A API `/financeiro/bancos*` lê só o banco de dados. A aba React consome essa API.

**Tech Stack:** FastAPI + SQLAlchemy `text()` + Postgres (migrations SQL manuais em `backend/migrations/`), pytest com Pluggy dublê; React + TypeScript + Vitest + design system em `frontend/src/design-system/ui`, recharts.

**Spec:** `docs/superpowers/specs/2026-12-07-base-bancaria-aba-bancos-design.md` (catálogo de campos em `docs/open-finance.md`).

## Global Constraints

- Repo público: nenhum número de conta, CPF/CNPJ real, valor real ou IP em código, teste, comentário ou `.md`. Testes usam dados fictícios. `scripts/varrer.sh` antes de todo push. `git add` por caminho.
- Código, comentários, mensagens e commits em português do Brasil.
- Extrato só por `GET /v2/transactions?accountId=` (sem `pageSize` e sem `cursor`). A resposta traz `results` e `next`, que vem como query (`?accountId=...&after=...`). A próxima página é `"/v2/transactions" + next`. `next` nulo encerra.
- Disponível: **Santander** = `balance` + `bankData.automaticallyInvestedBalance`. **Itaú** = só `balance`. Outro banco = sem regra, fica fora dos totais.
- Código bancário → banco: `033` Santander, `341` Itaú, `237` Bradesco. Bancos esperados na tela: Santander, Itaú, Bradesco.
- CNPJ da empresa: `settings.NFSE_CNPJ`. Não repetir o número em lugar nenhum.
- Cartão: `balance` positivo é fatura e nunca entra no disponível. Compra no cartão vem com `amount` positivo, e o valor de caixa inverte o sinal.
- Rotas novas de dados: guarda `acesso.DIRETORIA` / `DIRETORIA_IDS`. Entram em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` com `DIRETORIA_IDS` (o Midas lê).
- Webhook responde em < 5 s: a sincronização continua em `BackgroundTasks`, como hoje.
- Migration nova: `backend/migrations/018_base_bancaria.sql`, idempotente (`IF NOT EXISTS`), com cabeçalho POR QUÊ / REVERSÃO no estilo da 017.
- Testes do backend: `cd backend && .venv/bin/pytest`. Do frontend: `cd frontend && npx vitest run <arquivo>`, e `npx tsc --noEmit`.

## Review Focus

1. **Banco reconectado:** dois itens não removidos do mesmo banco. A tela e os totais usam só o item com `atualizado_na_pluggy` mais recente, senão o saldo dobra. → teste em Task 6.
2. **Lançamento pendente do cartão que some:** uma leitura posterior não traz mais um `PENDING`. Ele sai da tabela, e os `POSTED` antigos fora da janela ficam. → teste em Task 4.
3. **"PAGAMENTO CARTAO DE CREDITO GETNET"** é recebimento de venda por maquininha, não fatura. Classe `externo`, não `fatura_cartao`. → teste em Task 3.
4. **Item em `WAITING_USER_INPUT` ou com erro:** o job pula o item e não derruba os outros. O webhook de erro não apaga as contas. → testes em Task 5.
5. **Conta de cartão sem `bankData`:** herda o banco da conta corrente do mesmo item. Item sem conta corrente fica com banco nulo e aparece como "Banco desconhecido", sem quebrar. → testes em Task 3 e Task 4.

---

### Task 1: Migration 018

**Files:**
- Create: `backend/migrations/018_base_bancaria.sql`
- Test: `backend/tests/test_pluggy_sincronizacao.py` (fixture `migration_018`, que aplica 017 e 018 como a `migration_017` de `tests/test_pluggy.py`)

**Interfaces:**
- Produces (todas em `operacao`):
  - `pluggy_itens` + `atualizado_na_pluggy timestamptz`, `proxima_sincronizacao timestamptz`, `consentimento_expira timestamptz`
  - `pluggy_contas` + `banco text`, `aplicacao_automatica numeric`, `cheque_especial_limite numeric`, `cheque_especial_usado numeric`, `cartao_limite numeric`, `cartao_disponivel numeric`, `cartao_pagamento_minimo numeric`, `cartao_vencimento date`
  - `pluggy_saldos_diarios (conta_id text REFERENCES pluggy_contas, dia date, saldo numeric, aplicacao_automatica numeric, lido_em timestamptz default now(), PRIMARY KEY (conta_id, dia))`
  - `pluggy_transacoes (transacao_id text PK, conta_id text NOT NULL REFERENCES pluggy_contas, item_id uuid NOT NULL, data date NOT NULL, valor numeric NOT NULL, valor_caixa numeric NOT NULL, tipo text, descricao text, descricao_bruta text, categoria text, tipo_operacao text, metodo text, status text, contraparte_documento text, contraparte_tipo_documento text, contraparte_nome text, classe text NOT NULL, fatura_id text, payload jsonb NOT NULL, lido_em timestamptz default now())`, com índices `(conta_id, data DESC)` e `(contraparte_documento)`
  - `pluggy_investimentos (investimento_id text PK, item_id uuid NOT NULL, tipo text, subtipo text, nome text, emissor text, saldo numeric, taxa numeric, tipo_taxa text, vencimento date, data_posicao date, payload jsonb NOT NULL, lido_em timestamptz default now())`
  - `pluggy_emprestimos (emprestimo_id text PK, item_id uuid NOT NULL, produto text, valor_contratado numeric, saldo_devedor numeric, parcelas_total int, parcelas_pagas int, vencimento_final date, payload jsonb NOT NULL, lido_em timestamptz default now())`
  - Dono das tabelas igual ao da 017 (copiar o `ALTER TABLE ... OWNER` dela).

- [ ] **Step 1: Write the failing test** `test_018_cria_tabelas_e_colunas(engine, migration_018)`: `inspect(engine)` em `operacao` tem as 5 tabelas novas/alteradas com as colunas acima, e aplicar a 018 duas vezes não dá erro.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_pluggy_sincronizacao.py -v` → FAIL (arquivo da migration não existe).
- [ ] **Step 3: Write `018_base_bancaria.sql`.**
- [ ] **Step 4: Run** o mesmo comando → PASS, e `tests/test_pluggy.py` continua passando.
- [ ] **Step 5: Commit** `feat(open-finance): migration 018 da base bancaria`.

### Task 2: Cliente da Pluggy — extrato v2, investimentos, empréstimos

**Files:**
- Modify: `backend/app/services/pluggy.py`
- Test: `backend/tests/test_pluggy.py` (amplia o dublê `pluggy_falsa`)

**Interfaces:**
- Produces:
  - `listar_transacoes(conta_id: str) -> list[dict]`: segue `next` até nulo. Limite de 100 páginas, depois `ErroPluggy("paginação do extrato não terminou")`.
  - `listar_investimentos(item_id: str) -> list[dict]`: `GET /investments?itemId=`, campo `results`.
  - `listar_emprestimos(item_id: str) -> list[dict]`: `GET /loans?itemId=`, campo `results`.

- [ ] **Step 1: Write the failing tests:**
  - `test_extrato_segue_o_next`: o dublê responde a `/v2/transactions` com 2 páginas (a 1ª com `next="?accountId=c1&after=X"`). O resultado tem as transações das duas páginas, e a 2ª chamada foi para `/v2/transactions` com a query do `next` e sem `pageSize`.
  - `test_extrato_sem_fim_vira_erro`: `next` sempre preenchido → `ErroPluggy`.
  - `test_investimentos_e_emprestimos`: devolvem `results` de `/investments` e `/loans` com `params={"itemId": ITEM}`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_pluggy.py -v` → FAIL (funções não existem).
- [ ] **Step 3: Implement** as três funções em `pluggy.py`. A página seguinte é chamada com o caminho `"/v2/transactions" + next`, sem `params`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(open-finance): cliente le extrato v2, investimentos e emprestimos`.

### Task 3: Regras da base bancária (módulo puro)

**Files:**
- Create: `backend/app/core/bancos.py`
- Test: `backend/tests/test_regras_bancos.py`

**Interfaces:**
- Produces:
  - `BANCO_POR_CODIGO: dict[str, str]` (`{"033": "Santander", "341": "Itaú", "237": "Bradesco"}`), `BANCOS_ESPERADOS: list[str]` (`["Santander", "Itaú", "Bradesco"]`).
  - `banco_do_item(contas: list[dict]) -> str | None`: o primeiro `bankData.transferNumber` de conta `BANK`. Os 3 primeiros dígitos vão para o mapa. Código fora do mapa devolve o próprio código. Sem conta `BANK`, devolve `None`.
  - `disponivel(banco: str | None, saldo: float | None, aplicacao_automatica: float | None) -> float | None`: a regra dos Global Constraints, com `None` tratado como 0 dentro das parcelas. Banco sem regra devolve `None`.
  - `tem_regra_de_saldo(banco: str | None) -> bool`.
  - `so_digitos(doc: str | None) -> str | None`.
  - `contraparte(transacao: dict, tipo_conta: str) -> tuple[str | None, str | None, str | None]`, devolve `(documento, tipo_documento, nome)`. `CREDIT` usa `paymentData.payer`, `DEBIT` usa `paymentData.receiver`. Sem `paymentData`, cai para `merchant` (`cnpj`, tipo `"CNPJ"`, `businessName` ou `name`). Documento só com dígitos.
  - `valor_caixa(amount: float, tipo_conta: str) -> float`: `BANK` → `amount`; `CREDIT` → `-amount`.
  - `classe_do_movimento(transacao: dict, documento_contraparte: str | None, cnpj_empresa: str) -> str`, nesta ordem:
    1. `fatura_cartao` se `operationType == "PAGAMENTO_FATURA"` ou `category == "Credit card payment"`;
    2. `aplicacao` se `operationType` em `{"RESGATE_APLIC_FINANCEIRA", "RENDIMENTO_APLIC_FINANCEIRA", "APLICACAO_FINANCEIRA"}` ou `category` em `{"Fixed income", "Variable income", "Investments", "Proceeds interests and dividends", "Mutual funds"}`;
    3. `interno` se `documento_contraparte == so_digitos(cnpj_empresa)`;
    4. senão `externo`.

- [ ] **Step 1: Write the failing tests** (dados fictícios):
  - `banco_do_item`: `"033/0001/000123-4"` → `"Santander"`. `"341/..."` → `"Itaú"`. `"999/..."` → `"999"`. Só conta `CREDIT` → `None`.
  - `disponivel("Santander", 100, 50) == 150`, `disponivel("Itaú", 100, 100) == 100`, `disponivel("Bradesco", 100, 50) is None`, `disponivel("Santander", 100, None) == 100`.
  - `contraparte`: crédito usa o pagador, débito o recebedor, cartão sem `paymentData` usa o `merchant`, documento `"12.345.678/0001-90"` vira `"12345678000190"`.
  - `valor_caixa(60.16, "CREDIT") == -60.16`, `valor_caixa(-25.02, "BANK") == -25.02`.
  - `classe_do_movimento`: `{"category": "Credit card payment"}` → `fatura_cartao`. `{"operationType": "RESGATE_APLIC_FINANCEIRA"}` → `aplicacao`. Contraparte igual ao CNPJ fictício da empresa → `interno`. **`{"description": "PAGAMENTO CARTAO DE CREDITO GETNET-VIS", "category": "Entrepreneurial activities", "operationType": "OUTROS"}` → `externo`.**
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_regras_bancos.py -v` → FAIL.
- [ ] **Step 3: Implement** `app/core/bancos.py`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(open-finance): regras de banco, saldo e classe do movimento`.

### Task 4: `sincronizar_item` e o webhook usando ela

**Files:**
- Create: `backend/app/services/pluggy_sincronizacao.py`
- Modify: `backend/app/services/pluggy_webhook.py`: `_aplicar` chama `sincronizar_item` para os eventos de `SINCRONIZAM`. Remover `_gravar_contas`, que a função nova substitui. `_gravar_item` passa a gravar as 3 datas novas, e o módulo novo reaproveita.
- Test: `backend/tests/test_pluggy_sincronizacao.py`

**Interfaces:**
- Consumes: Task 1 (tabelas), Task 2 (`buscar_item`, `listar_contas`, `listar_transacoes`, `listar_investimentos`, `listar_emprestimos`), Task 3 (todas as regras).
- Produces: `sincronizar_item(db: Session, item_id: str) -> None`. Faz `commit` no fim. Exceção da Pluggy propaga, e quem chama decide o que fazer.

Comportamento:
1. Item → `pluggy_itens`. `banco` = `banco_do_item(contas)` (não o "MeuPluggy" do conector). `atualizado_na_pluggy` = `lastUpdatedAt`, `proxima_sincronizacao` = `nextAutoSyncAt`, `consentimento_expira` = `consentExpiresAt`.
2. Contas → `pluggy_contas`, com todas as colunas novas (`bankData.automaticallyInvestedBalance`, `overdraftContractedLimit`, `overdraftUsedLimit`; `creditData.creditLimit`, `availableCreditLimit`, `minimumPayment`, `balanceDueDate`). Todas as contas do item recebem o banco do item.
3. Foto do dia → `pluggy_saldos_diarios` com `dia` = data de hoje em `America/Sao_Paulo`. `ON CONFLICT (conta_id, dia) DO UPDATE` (a última leitura vence).
4. Extrato completo de cada conta → upsert em `pluggy_transacoes` por `transacao_id`, com os campos derivados da Task 3. Depois, apaga as transações `PENDING` dessa conta cujo `transacao_id` não veio nesta leitura. *(Decisão: lê sempre a janela inteira de 12 meses. Os ~3,5 mil lançamentos cabem em poucas páginas, e assim não existe buraco nem folga para calibrar. Substitui a carga incremental da spec.)*
5. Investimentos e empréstimos → upsert por id. `saldo_devedor` = `payments.contractOutstandingBalance`. `parcelas_total` = `installments.totalNumberOfInstallments`. `parcelas_pagas` = `installments.paidInstallments`. `vencimento_final` = `dueDate`. `taxa` = `rate` ou `fixedAnnualRate`. `data_posicao` = `date`.

- [ ] **Step 1: Write the failing tests** (dublê da Pluggy com um item fictício: conta `BANK` com `transferNumber` começando em `033`, `balance` 100, `automaticallyInvestedBalance` 50; conta `CREDIT` sem `bankData`; 3 transações; 1 investimento; 1 empréstimo):
  - `test_sincroniza_contas_com_banco_derivado`: as duas contas com `banco == "Santander"`, `aplicacao_automatica == 50` na corrente, `cartao_limite` preenchido no cartão. `pluggy_itens.banco == "Santander"`.
  - `test_foto_do_dia_sobrescreve_no_mesmo_dia`: duas sincronizações seguidas (saldo 100, depois 120) → uma linha só em `pluggy_saldos_diarios`, com 120.
  - `test_extrato_grava_derivados`: crédito de cliente → `classe == "externo"`, `contraparte_documento` só com dígitos. Compra no cartão de 60.16 → `valor_caixa == -60.16`. Reenviar a mesma leitura não duplica.
  - `test_pendente_que_some_e_apagado`: 1ª leitura com um `PENDING` e um `POSTED`, 2ª só com o `POSTED` → sobra 1 linha.
  - `test_investimento_e_emprestimo_gravados`.
  - `test_item_sem_conta_corrente_fica_sem_banco`: só conta `CREDIT` → `banco IS NULL`, sem exceção.
  - Os testes de webhook de `tests/test_pluggy.py` continuam passando (o dublê de lá passa a responder `/v2/transactions`, `/investments` e `/loans` com listas vazias).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_pluggy_sincronizacao.py tests/test_pluggy.py -v` → FAIL.
- [ ] **Step 3: Implement** `pluggy_sincronizacao.py` e ajustar `pluggy_webhook.py`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(open-finance): sincronizacao completa do item pelo webhook`.

### Task 5: Job diário de reserva

**Files:**
- Create: `backend/app/jobs/sincronizar_pluggy.py`
- Create: `deploy/systemd/tiny-extrator-pluggy.timer` (`OnCalendar=*-*-* 15:30:00 UTC`, `Persistent=true`, `Unit=tiny-extrator@sincronizar_pluggy.service`, cabeçalho de comentário como o do estoque)
- Modify: `deploy/rodar-job.sh`: incluir `sincronizar_pluggy` na mensagem de uso.
- Modify: `backend/README.md`: o timer novo na lista do deploy.
- Test: `backend/tests/test_pluggy_sincronizacao.py`

**Interfaces:**
- Consumes: `sincronizar_item` (Task 4), `registrar_execucao` (como em `app/jobs/extrair_estoque.py`).
- Produces: `main(argv=None) -> int`. Sincroniza todo item com `removido_em IS NULL AND status = 'UPDATED'`. Devolve 0 se todos passaram e 1 se algum falhou. Cada item abre e fecha a própria sessão ou faz `rollback` no erro, para a falha de um item não contaminar o próximo.

- [ ] **Step 1: Write the failing tests:**
  - `test_job_pula_item_esperando_usuario`: itens `UPDATED` e `WAITING_USER_INPUT` → só o primeiro é chamado (monkeypatch de `sincronizar_item` para registrar as chamadas).
  - `test_job_segue_quando_um_item_falha`: dois itens, o 1º levanta `ErroPluggy` → o 2º é sincronizado e `main()` devolve 1.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** o job, o timer, a linha do `rodar-job.sh` e o README.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(open-finance): job diario de reserva da sincronizacao`.

### Task 6: API `/financeiro/bancos`

**Files:**
- Create: `backend/app/api/endpoints/financeiro_bancos.py` (registrar em `endpoints/__init__.py` e em `main.py` como os outros, dentro do `PROTEGIDO`)
- Modify: `backend/app/core/security.py`: as 3 rotas em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` com `DIRETORIA_IDS`
- Test: `backend/tests/test_financeiro_bancos.py`. Ampliar `test_diretoria_por_id_ve_notas_de_entrada` em `tests/test_agente_capacidades.py` com as 3 rotas.

**Interfaces:**
- Consumes: tabelas da Task 1, `disponivel` / `tem_regra_de_saldo` / `BANCOS_ESPERADOS` (Task 3).
- Produces (JSON, números como `float`, datas ISO):
  - `GET /financeiro/bancos` →
    ```
    { atualizado_em, totais: { disponivel, investido, faturas, posicao_liquida, bancos_fora_do_total: [str] },
      bancos: [ { banco, conectado, status, erro, atualizado_na_pluggy, consentimento_expira, regra_confirmada,
                  conta_corrente, aplicacao_automatica, disponivel, investido, cheque_especial_limite,
                  cheque_especial_usado, cartao_fatura, cartao_limite, total } ],
      investimentos: [ { banco, nome, tipo, subtipo, emissor, saldo, taxa, vencimento } ],
      emprestimos:   [ { banco, produto, valor_contratado, saldo_devedor, parcelas_total, parcelas_pagas, vencimento_final } ] }
    ```
    - Um registro em `bancos` para cada um de `BANCOS_ESPERADOS`, mais qualquer outro banco conectado. Banco esperado sem item: `conectado: false`, valores nulos.
    - Por banco vale **um item só**: o não removido com `atualizado_na_pluggy` mais recente.
    - `investido` = soma de `pluggy_investimentos.saldo` do item. `cartao_fatura` = soma do `saldo` das contas `CREDIT`. `total` = `disponivel + investido - cartao_fatura`, ou `null` sem regra.
    - Os totais somam só os bancos conectados com regra. Os demais conectados vão para `bancos_fora_do_total`.
    - `investimentos` só com `saldo > 0`.
    - `atualizado_em` = maior `atualizado_na_pluggy`.
  - `GET /financeiro/bancos/saldo-diario?dias=90` (1 ≤ dias ≤ 400) → `[ { dia, bancos: { "<banco>": disponivel }, total } ]`, só contas `BANK`, o mesmo item por banco, `total` só dos bancos com regra.
  - `GET /financeiro/bancos/extrato?banco=&de=&ate=&sentido=entrada|saida&classe=&busca=&pagina=1` (50 por página, mais recente primeiro) → `{ total, pagina, por_pagina, itens: [ { data, banco, tipo_conta, descricao, contraparte_nome, contraparte_documento, categoria, classe, valor_caixa, status } ] }`. `sentido` filtra pelo sinal de `valor_caixa`. `busca` usa `ILIKE` em `descricao` e `contraparte_nome`.

- [ ] **Step 1: Write the failing tests** (dados fictícios inseridos direto nas tabelas, usuário com id da diretoria como em `test_diretoria_por_id_ve_notas_de_entrada`):
  - `test_posicao_soma_santander_e_itau_pela_regra`: Santander (saldo 100, aplicação 50, investimento 1000, cartão 30) e Itaú (saldo 200, aplicação 200) → `disponivel == 350`, `investido == 1000`, `faturas == 30`, `posicao_liquida == 1320`. Bradesco aparece com `conectado == False`.
  - `test_banco_sem_regra_fica_fora_do_total`: conta de código `999` → aparece em `bancos` com `total is None` e em `bancos_fora_do_total`, sem mexer nos totais.
  - `test_banco_reconectado_conta_uma_vez`: dois itens Santander, o mais antigo com saldo 999 → só o mais recente entra.
  - `test_investimento_zerado_nao_aparece`.
  - `test_saldo_diario_por_banco_e_total`.
  - `test_extrato_filtra_e_pagina`: 60 lançamentos → página 2 com 10. `sentido=saida` só traz negativos. `busca` acha pelo nome da contraparte.
  - `test_quem_nao_e_diretoria_leva_403` (usuário `comum`).
  - Em `test_agente_capacidades.py`: as 3 rotas aparecem para o id da diretoria.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_financeiro_bancos.py tests/test_agente_capacidades.py -v` → FAIL.
- [ ] **Step 3: Implement** o router e a entrada no `security.py`.
- [ ] **Step 4: Run** → PASS. Depois a suíte inteira `.venv/bin/pytest` → PASS.
- [ ] **Step 5: Commit** `feat(financeiro): API da posicao bancaria, saldo diario e extrato`.

### Task 7: Aba Bancos

**Files:**
- Create: `frontend/src/services/bancos.ts` (mesmo padrão de `services/notasEntrada.ts`: `criarHttp(VITE_NOTAS_URL)`, tipos espelhando a Task 6)
- Create: `frontend/src/pages/financeiro/bancos.ts` (contas puras)
- Create: `frontend/src/pages/financeiro/AbaBancos.tsx`
- Modify: `frontend/src/pages/GerenciamentoFinanceiro.tsx`: `{ valor: "bancos", rotulo: "Bancos" }` no fim de `ABAS` e o `TabsContent` correspondente
- Test: `frontend/src/pages/financeiro/bancos.test.ts`, `frontend/src/pages/financeiro/AbaBancos.test.tsx` (mock de `recharts` e de `services/bancos` como em `AbaNotasEntrada.test.tsx`)

**Interfaces:**
- Consumes: as 3 rotas da Task 6.
- Produces:
  - `services/bancos.ts`: `fetchPosicaoBancaria(): Promise<PosicaoBancaria>`, `fetchSaldoDiario(dias: number): Promise<SaldoDoDia[]>`, `fetchExtrato(recorte: RecorteDoExtrato): Promise<PaginaDoExtrato>`.
  - `pages/financeiro/bancos.ts`:
    - `ROTULO_DA_CLASSE: Record<Classe, string>` (`externo` "Externo", `interno` "Entre contas", `aplicacao` "Aplicação", `fatura_cartao` "Fatura de cartão");
    - `rotuloDaCategoria(categoria: string | null): string` (português para as categorias que aparecem no catálogo, crua no resto);
    - `avisosDaPosicao(posicao: PosicaoBancaria, hoje: Date): string[]`: banco com `erro`; consentimento vencendo em menos de 30 dias; cada banco em `bancos_fora_do_total`.

Layout: o do esboço da spec (seção "A aba Bancos"). A aba busca os próprios dados ao montar, com `Spinner` e `Alert` de erro próprios, e não entra no carregamento da tela-mãe. Usar `KpiCard`, `Table`, `Pagination`, `Input`, `Badge`, `Card` e as cores de `chartTheme`, como na `AbaNotasEntrada`. Valores com `formatarDinheiro` de `lib/dinheiro`. Lançamento `interno` com texto atenuado. A seção de empréstimos leva a frase fixa: "Lista incompleta: a dívida oficial está no balancete."

- [ ] **Step 1: Write the failing tests:**
  - `bancos.test.ts`: `avisosDaPosicao` com consentimento expirando em 10 dias → um aviso que cita o banco. Com 40 dias → nenhum. Com `bancos_fora_do_total: ["999"]` → um aviso que cita "999". `rotuloDaCategoria("Transfer - PIX")` em português, e categoria desconhecida volta crua.
  - `AbaBancos.test.tsx`: renderiza os 4 KPIs com os totais do mock. A linha do Bradesco mostra "não conectado". A busca no extrato chama `fetchExtrato` com `busca`. O erro da API mostra `Alert`.
- [ ] **Step 2: Run** `npx vitest run src/pages/financeiro/bancos.test.ts src/pages/financeiro/AbaBancos.test.tsx` → FAIL.
- [ ] **Step 3: Implement** os arquivos e a aba na tela-mãe.
- [ ] **Step 4: Run** os testes → PASS. `npx tsc --noEmit` limpo. `npx vitest run src/pages/GerenciamentoFinanceiro.test.tsx` continua passando.
- [ ] **Step 5: Commit** `feat(financeiro): aba Bancos com posicao, saldo diario e extrato`.

### Task 8: `/open-finance` lista todas as conexões

**Files:**
- Modify: `backend/app/api/endpoints/pluggy.py`: `GET /pluggy/itens` (`acesso.ADMIN`), lendo `pluggy_itens` não removidos: `item_id, banco, status, status_execucao, erro, atualizado_na_pluggy, consentimento_expira, contas` (quantidade).
- Modify: `frontend/src/services/openFinance.ts`, `frontend/src/pages/OpenFinance.tsx`: lista das conexões no topo, recarregada depois que o widget fecha com sucesso. As contas do item recém-conectado continuam aparecendo como hoje.
- Test: `backend/tests/test_pluggy.py` (`test_lista_itens_so_admin`, `test_lista_itens_ignora_removidos`), teste do front da página se existir. Senão, `OpenFinance.test.tsx` com um caso: lista dois itens.

- [ ] **Step 1: Write the failing tests.**
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(open-finance): tela lista todas as conexoes`.

### Task 9: No ar

Sem código novo. Cada passo é conferido pelo resultado.

- [ ] **Step 1:** `bash scripts/varrer.sh` na raiz → nada novo apontado nos arquivos desta entrega. `git push`.
- [ ] **Step 2:** Aplicar a 018 em produção. Com o OK do Erick, como na 017: `docker exec` no container do banco do `datacore`, com o usuário dono. Conferir as 4 tabelas novas e as colunas.
- [ ] **Step 3:** Implantar `datacore-api` no EasyPanel e conferir `/health` ou o log de subida.
- [ ] **Step 4:** Na VPS, rodar `deploy/rodar-job.sh sincronizar_pluggy` uma vez → código 0. Conferir no banco: transações de Santander e Itaú com 12 meses, investimentos, empréstimos, uma linha de saldo diário por conta, `pluggy_itens.banco` = Santander/Itaú.
- [ ] **Step 5:** Copiar `deploy/systemd/tiny-extrator-pluggy.timer` e o `rodar-job.sh` para a VPS (`/etc/systemd/system/` e `/opt/datacore-jobs/`), `systemctl daemon-reload`, `systemctl enable --now tiny-extrator-pluggy.timer`, `systemctl list-timers | grep pluggy`.
- [ ] **Step 6:** Implantar `datacore-sistema`. Abrir a aba Bancos como diretoria e conferir: disponível ≈ Santander (conta + ContaMax) + Itaú (conta), investido = CDB + fundo, Bradesco "não conectado".
- [ ] **Step 7:** Atualizar `docs/open-finance.md` (seção "O que o DataCore guarda hoje") e commitar.
