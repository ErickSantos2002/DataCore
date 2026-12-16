# Inadimplência por CNPJ — para o HS.OS

Entrega de 16/12/2026. Nenhuma rota nova e nenhuma rota sai: muda a **chave da empresa** e
alguns campos das respostas de `/inadimplencia`. O papel de quem lê continua o mesmo
(financeiro).

## A chave mudou

O campo `empresa` (e o `{empresa}` das rotas) era a **raiz do CNPJ** (8 dígitos): uma linha
juntava todas as filiais. Agora é o **CNPJ inteiro** (14 dígitos, só números): cada filial
é uma empresa, com a sua cobrança. CPF (11 dígitos) e o cliente sem documento (`nome:` +
hash) continuam iguais.

- Chave de 8 dígitos guardada do lado do HS.OS não serve mais: `GET
  /inadimplencia/empresas/{8 dígitos}` volta 404. Pegar a chave de novo na lista ou na fila.
- As filiais da mesma raiz agora vêm ligadas pelo **grupo** (abaixo). Para ver o grupo
  inteiro, buscar a raiz: `GET /inadimplencia/empresas?busca=<8 dígitos>` traz só os CNPJs
  que começam por ela.
- `empresas_inadimplentes` dos indicadores passa a contar CNPJs, não raízes: o número sobe.

## Campos que mudaram

**`GET /inadimplencia/empresas` (lista) e `GET /inadimplencia/fila-do-dia` (`itens[]`):**

- Sai `filiais` (a contagem de filiais da raiz).
- Entra `grupo` — a raiz do CNPJ, 8 dígitos; `null` para CPF e sem documento.
- Entra `cnpjs_no_grupo` — quantos CNPJs da mesma raiz estão devendo, ele incluído
  (1 quando não há grupo).
- `documento` agora é sempre o CNPJ formatado (`00.000.000/0000-00`), o CPF formatado ou
  `null`. Antes podia vir "raiz · N filiais".

**`GET /inadimplencia/empresas/{empresa}` (detalhe):**

- Sai `filiais` (a lista de CNPJs com títulos, valor e nome).
- Entram `grupo` e `cnpjs_no_grupo`, como na lista.
- Entra `observacao_do_grupo` (bool). A observação fixa mostrada é a do CNPJ; se ele não
  tem uma, vem a da raiz, com `observacao_do_grupo = true`.
- `eventos[]` e os ciclos (`ciclo`, `ciclos_anteriores[]`) ganham `do_grupo` (bool): `true`
  é histórico da raiz, de antes da mudança para CNPJ. Esse histórico aparece em cada filial
  do grupo; nada foi copiado. `ciclo` (o aberto) é sempre do próprio CNPJ.
- O campo `filial_cnpj` dos eventos continua: vem preenchido só nos eventos antigos.

**Registrar contato (`POST /inadimplencia/empresas/{empresa}/eventos`):** o campo
`filial_cnpj` não é mais usado — a empresa já é o CNPJ. Se vier, a API ignora (sem erro) e
o evento é gravado sem filial. (O agente não escreve no ciclo; vale só se algum fluxo do
HS.OS montar esse corpo.)

## Status novo: `migrado`

Na migração, cada cobrança aberta pela raiz foi encerrada com status **`migrado`** e um
evento do sistema ("Cobrança passou a ser por CNPJ; o histórico segue visível em cada
filial."). Na sincronização seguinte o sistema abre uma cobrança por CNPJ devedor, com
status `sem_contato`. `migrado` só aparece em ciclo encerrado e na linha do tempo, nunca
como status da empresa na lista.

## O que a skill deve fazer

- Falar em CNPJ, não em "empresa com N filiais": "Alfa — 11.222.333/0001-81". Quando
  `cnpjs_no_grupo > 1`, dizer "o grupo tem N CNPJs devendo".
- Pergunta sobre o grupo inteiro ("quanto a Alfa deve?"): buscar pela raiz e somar.
- Na linha do tempo, marcar o que é `do_grupo` ("do grupo, antes da mudança para CNPJ").
- Ler `migrado` como "migrado para CNPJ", não como pago nem perda.
