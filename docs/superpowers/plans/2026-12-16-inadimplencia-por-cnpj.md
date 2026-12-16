# Inadimplência por CNPJ — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Inadimplência passa a tratar cada CNPJ como uma empresa (cobrança, status, contato), com o grupo da raiz visível e clicável.

**Architecture:** No backend, troca-se a chave `empresa` do `SQL_BASE` para o CNPJ de 14 dígitos e entram `grupo`/`cnpjs_no_grupo`. O detalhe passa a ler também o histórico da raiz. A migration 025 encerra os ciclos por raiz. O frontend acompanha os campos novos.

**Tech Stack:** FastAPI + SQLAlchemy `text()`, pytest (Postgres de teste na porta 55432); React + TS + Vitest.

**Spec:** `docs/superpowers/specs/2026-12-16-inadimplencia-por-cnpj-design.md`

## Global Constraints

- pt-BR no código, nos comentários, na interface e nos commits. Commit no imperativo e terminado com uma linha em branco e `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Repo público: só dados fictícios nos testes e docs. Os CNPJs de teste podem ser fictícios no formato válido (ex.: raiz `11222333`, filiais `11222333000181` e `11222333000262`).
- `git add` por caminho, nunca `-A`.
- A chave `empresa` só muda para CNPJ de 14 dígitos. CPF (11) e `nome:` + md5 ficam iguais.
- Pré-existentes, ignorar: 3 erros de tsc (Radio.test.tsx, Inadimplencia.test.tsx) e o teste FE "mudar qualquer filtro volta para a página 1".

## Review Focus

1. **Título com CNPJ pontuado e sem pontuação** do mesmo cliente: cai na mesma empresa, porque a chave é feita dos dígitos (`doc`). Teste na Task 1.
2. **Busca de 8 dígitos que aparece no meio de outro CNPJ:** não traz o outro. Teste na Task 1.
3. **Ciclo por raiz aberto depois do deploy e antes da migration:** a sincronização não o fecha como pago. Teste na Task 1.
4. **Migration rodada duas vezes:** não duplica o evento nem reabre. Teste na Task 2.
5. **CNPJ sem ciclo próprio e sem observação própria, mas com histórico da raiz:** o detalhe mostra o do grupo, marcado. Teste na Task 2.

---

### Task 1: Backend — chave por CNPJ, grupo, busca por prefixo, sincronizar

**Files:** Modify `backend/app/core/inadimplencia.py` (`SQL_BASE`, `empresas`, `documento_exibido`, os modelos da lista e da fila, a busca da lista, a fila do dia), `backend/app/services/cobranca.py` (`sincronizar`). Tests: `backend/tests/test_inadimplencia_consultas.py`, `test_inadimplencia_api.py`, `test_inadimplencia_fila.py`, `test_cobranca_sincronizar.py`, mais o que quebrar pela chave nova.

**Interfaces (produz):**
- No CTE `empresas`: as colunas `grupo text` (`left(empresa, 8)` quando `length(empresa) = 14`, senão NULL) e `cnpjs_no_grupo int` (contagem de empresas do mesmo `grupo` no próprio `empresas`; 1 quando `grupo` é NULL). Saem `filiais` e `cnpj_unico`.
- `documento_exibido(empresa: str) -> Optional[str]`: 14 dígitos → `00.000.000/0000-00`; 11 → `000.000.000-00`; `nome:` → None.
- Os modelos da lista (`EmpresaDevedora` ou o nome atual) e o item da fila: `grupo: Optional[str]`, `cnpjs_no_grupo: int`, e sai `filiais`.

- [ ] **Step 1: Testes que falham:**
  - `test_filiais_viram_empresas_separadas`: dois títulos vencidos, `11222333000181` e `11.222.333/0002-62` → duas linhas, cada uma com `grupo == "11222333"` e `cnpjs_no_grupo == 2`. `documento` é `"11.222.333/0001-81"` e `"11.222.333/0002-62"`.
  - `test_mesmo_cnpj_com_e_sem_pontuacao_e_uma_empresa`.
  - `test_cpf_e_sem_documento_iguais` (a chave e o documento de hoje).
  - `test_busca_8_digitos_e_prefixo`: a busca `"11222333"` traz as duas filiais e não traz um CNPJ `99112223330001`... (use um CNPJ fictício que **contenha** `11222333` no meio).
  - `test_fila_do_dia_traz_grupo`.
  - `test_sincronizar_nao_fecha_ciclo_de_raiz`: um ciclo aberto com `empresa = "11222333"` continua aberto depois de `sincronizar`, e um ciclo é aberto para cada CNPJ inadimplente.
- [ ] **Step 2:** `.venv/bin/pytest tests/test_inadimplencia*.py tests/test_cobranca*.py -q` → os novos falham.
- [ ] **Step 3: Implementar.** A contagem do grupo vem de uma window `count(*) OVER (PARTITION BY grupo)` sobre o resultado agregado de `empresas` (depois do HAVING). Ajuste os testes existentes que esperavam a raiz.
- [ ] **Step 4:** a mesma suíte e `tests/test_agente_capacidades.py` passam.
- [ ] **Step 5: Commit** `feat(inadimplencia): empresa por CNPJ, com o grupo da raiz`.

### Task 2: Backend — detalhe com o histórico do grupo, contato sem filial, migration 025

**Files:** Modify `backend/app/core/inadimplencia.py` (`detalhe_da_empresa`, os modelos `DetalheDaEmpresa`, do evento e do ciclo; sai `Filial`, sai `filiais_da_empresa`), `backend/app/services/cobranca.py` (`registrar_evento`/modelo de entrada: sai `filial_cnpj`). Create `backend/migrations/025_cobranca_por_cnpj.sql`, `docs/para-o-hsos/2026-12-16-inadimplencia-por-cnpj.md`. Tests: `backend/tests/test_inadimplencia_api.py` (detalhe), `test_cobranca_*.py`, um teste novo da migration (siga o padrão de `test_inadimplencia_migracao.py`).

**Interfaces (produz):**
- `DetalheDaEmpresa`: `grupo: Optional[str]`, `cnpjs_no_grupo: int`, `observacao_do_grupo: bool`. Saem `filiais` e `Filial`.
- O evento do detalhe ganha `do_grupo: bool`. O ciclo listado no detalhe também ganha `do_grupo: bool`.
- A entrada de registrar contato/evento sem `filial_cnpj`. Se o campo vier, a API o ignora: o pydantic padrão do projeto ignora extras? Confira. Se o padrão for proibir extras, aceite o campo e descarte, para não quebrar um cliente antigo (HS.OS).

- [ ] **Step 1: Testes que falham:**
  - `test_detalhe_traz_historico_do_grupo`: um ciclo encerrado `migrado` na raiz `11222333` com um evento `contato`, e o detalhe de `11222333000181` traz esse evento com `do_grupo=True`. Um evento do ciclo do próprio CNPJ vem com `do_grupo=False`.
  - `test_observacao_do_grupo_quando_nao_ha_propria` e `test_observacao_propria_vence_a_do_grupo`. Gravar a observação grava na chave de 14 dígitos.
  - `test_cpf_nao_procura_grupo`.
  - `test_registrar_contato_sem_filial`: o evento é gravado com `filial_cnpj` nulo.
  - `test_migration_025_encerra_ciclos_de_raiz`: dois ciclos abertos (um de raiz com status `respondeu` e um de CNPJ) → depois da migration, o de raiz está encerrado com `status='migrado'` e um evento `sistema` com `status_anterior='respondeu'` e `status_novo='migrado'`, e o de CNPJ continua aberto. Rodar de novo não cria outro evento.
- [ ] **Step 2:** rode os testes → falham.
- [ ] **Step 3: Implementar.** A migration é idempotente porque só pega os ciclos abertos com `length(empresa) = 8`. Faça o UPDATE ... RETURNING e o INSERT do evento num CTE ou num bloco `DO`, numa transação. O cabeçalho do arquivo segue o padrão das migrations vizinhas (uso, spec, roda **depois** do deploy). O recado HS.OS lista os campos que mudaram na lista, na fila e no detalhe, a chave por CNPJ e o `filial_cnpj` descartado.
- [ ] **Step 4:** `.venv/bin/pytest tests/test_inadimplencia*.py tests/test_cobranca*.py tests/test_agente_capacidades.py -q` → passa.
- [ ] **Step 5: Commit** `feat(inadimplencia): histórico do grupo no detalhe; migration 025 encerra cobrança por raiz`.

### Task 3: Frontend — lista, fila e Excel por CNPJ com o grupo clicável

**Files:** Modify `frontend/src/services/inadimplencia.ts` (tipos: `grupo`, `cnpjs_no_grupo`, sai `filiais`), `frontend/src/pages/inadimplencia/TabelaDeEmpresas.tsx` (+ test), `FilaDoDia.tsx`, o export do Excel (ache onde ele monta as colunas), `servidorFalso.ts` e os fixtures dos testes.

**Interfaces (consome):** os campos da Task 1. A busca da lista é o estado/controle que a `AbaCobranca`/`FiltrosDeCobranca` já têm. O clique deve escrever nele, e o caminho exato está no código.

- [ ] **Step 1: Testes que falham:**
  - `"linha mostra o CNPJ e o grupo clicável"`: com `cnpjs_no_grupo: 3, grupo: "11222333"`, aparece "grupo: 3 CNPJs devendo". O clique põe "11222333" na busca e **não** abre o modal.
  - `"sem grupo quando é o único CNPJ"`: com `cnpjs_no_grupo: 1`, o texto não aparece.
  - `"fila mostra o grupo sem link"`.
  - O Excel tem a coluna CNPJ e a coluna grupo, e não tem a coluna filiais (se o export tiver teste, ajuste; se não tiver, teste a função que monta as linhas).
- [ ] **Step 2:** `npx vitest run src/pages/inadimplencia src/pages/Inadimplencia.test.tsx` → falham.
- [ ] **Step 3: Implementar.** O botão-link usa o estilo de link/botão discreto que o design system já tem.
- [ ] **Step 4:** a mesma suíte, `npx tsc -b` (sem erro novo) e `npx eslint src/pages/inadimplencia src/services/inadimplencia.ts`.
- [ ] **Step 5: Commit** `feat(inadimplencia): lista por CNPJ com o grupo clicável`.

### Task 4: Frontend — modal sem filiais, histórico do grupo, contato sem filial

**Files:** Modify `frontend/src/services/inadimplencia.ts` (detalhe: `grupo`, `cnpjs_no_grupo`, `observacao_do_grupo`; o evento e o ciclo com `do_grupo`; sai `Filial`/`filiais`; o corpo do contato sem `filial_cnpj`), `ModalDaEmpresa.tsx`, `TitulosDaEmpresa.tsx` (+ test), `FormularioDeContato.tsx`, `LinhaDoTempo.tsx`, os fixtures.

- [ ] **Step 1: Testes que falham:**
  - `"títulos numa lista só, sem grupo por filial"`.
  - `"formulário de contato sem o campo Filial"`: o select não existe e o POST não manda `filial_cnpj`.
  - `"evento do grupo marcado"`: com `do_grupo: true`, aparece "do grupo, antes da mudança para CNPJ".
  - `"observação do grupo marcada"`.
  - `"status migrado tem rótulo"`: "Migrado para CNPJ".
  - `"cabeçalho do modal mostra o grupo"`.
- [ ] **Step 2:** a suíte falha.
- [ ] **Step 3: Implementar.** Um evento antigo com `filial_cnpj` continua mostrando " · filial X".
- [ ] **Step 4:** `npx vitest run src/pages/inadimplencia src/pages/Inadimplencia.test.tsx && npx tsc -b && npx eslint src/pages/inadimplencia src/services/inadimplencia.ts`.
- [ ] **Step 5: Commit** `feat(inadimplencia): detalhe por CNPJ com o histórico do grupo`.

### Task 5 (orquestrador): revisar e entregar

- [ ] Revisão final do branch e as suítes completas.
- [ ] Merge, varredura, push, deploy da `datacore-api`, migration 025 em produção, deploy do `datacore-sistema`. Conferir: zero ciclos abertos de 8 dígitos.
