# Inadimplência por CNPJ (16/12/2026)

## Por quê

A Inadimplência agrupa os devedores pela raiz do CNPJ (8 dígitos). Uma linha "Alfa · 8
filiais" junta 8 cobranças que, na prática, são separadas: uma filial nem sempre paga pela
outra, e cada uma tem o seu contato. O Erick quer controlar quem está cobrando quem, por
CNPJ (16/12).

## Decidido com o Erick

- A chave da empresa passa a ser o **CNPJ inteiro** (14 dígitos). O CPF continua inteiro e
  o cliente sem documento continua pelo nome normalizado, como hoje.
- **O grupo continua visível e clicável:** embaixo do nome, o CNPJ completo e "grupo: N
  CNPJs devendo", só quando N > 1. O clique filtra a lista pela raiz.
- **Migração:** as cobranças abertas por raiz são encerradas com status `migrado` e um
  evento. O sistema abre uma cobrança por CNPJ devedor na rodada seguinte. O histórico do
  grupo (eventos e observação fixa) aparece em cada filial, marcado como do grupo. Nada é
  copiado.

## O que muda

**Backend (`app/core/inadimplencia.py`, `app/services/cobranca.py`, rotas de
`/inadimplencia`).**

1. Em `SQL_BASE`, a chave `empresa` = `doc` quando `length(doc) = 14`, no lugar de
   `left(doc, 8)`. CPF e o caso `nome:` ficam iguais.
2. Em `empresas`: sai `filiais` (com `cnpj_unico`) e entram `grupo` (a raiz, 8 dígitos,
   nulo para CPF e nome) e `cnpjs_no_grupo` (quantos CNPJs da mesma raiz estão devendo,
   `atraso > 0`, contando ele mesmo). `documento_exibido` passa a devolver o CNPJ
   formatado (00.000.000/0000-00), o CPF formatado, ou nulo.
3. Os modelos `EmpresaDevedora` (lista), o item da fila do dia e `DetalheDaEmpresa` trocam
   `filiais` por `grupo: Optional[str]` e `cnpjs_no_grupo: int`. `DetalheDaEmpresa.filiais`
   e a classe `Filial` saem. Os campos que o HS.OS lê mudam: recado no lote final.
4. **Busca pela raiz:** a busca da lista já procura o texto dentro do documento do título.
   A busca de 8 dígitos exatos (o clique no grupo) deve trazer **só** os CNPJs que começam
   por ela (prefixo), e não os que a contêm no meio. A regra: busca só de dígitos com
   exatamente 8 → prefixo. O resto fica como está.
5. **Histórico do grupo no detalhe:** a linha do tempo de um CNPJ traz os eventos dos
   ciclos dele **e** os dos ciclos da raiz (`c.empresa = left(:empresa, 8)`, só quando a
   empresa tem 14 dígitos). Cada evento ganha `do_grupo: bool`. Os ciclos listados no
   detalhe seguem a mesma regra. A observação fixa vale a do CNPJ e, se não houver, a da
   raiz, com `observacao_do_grupo: bool`. Ao gravar, a observação vale sempre o CNPJ.
6. **Filial no contato:** `registrar_evento` não aceita mais `filial_cnpj`, porque a
   empresa já é uma filial. O campo continua na tabela para os eventos antigos, e
   `filiais_da_empresa` sai. Um evento antigo que tenha `filial_cnpj` continua mostrando a
   filial na linha do tempo.
7. **Sincronizar não fecha ciclo de raiz.** Na fase que fecha cobranças quitadas, um ciclo
   com `length(empresa) = 8` é ignorado. Sem isso, o código novo fecharia cada cobrança
   por raiz como "paga" antes de a migração rodar. Isso vale para qualquer ordem entre
   deploy e migração.
8. **Indicadores:** `empresas_inadimplentes` passa a contar CNPJs. O código não muda além
   da chave. Rotular "CNPJs" onde o texto diz "empresas" é decisão do construtor: só se o
   rótulo hoje confundir.

**Migration `backend/migrations/025_cobranca_por_cnpj.sql`**, idempotente, numa transação:
para cada ciclo aberto com `length(empresa) = 8`, gravar `status = 'migrado'` e
`encerrado_em = now()`, e inserir o evento `tipo = 'sistema'`, `registrado_por = 'sistema'`
(o mesmo valor que `cobranca.SISTEMA` usa), `status_anterior` = o status antigo,
`status_novo = 'migrado'` e a anotação "Cobrança passou a ser por CNPJ; o histórico segue
visível em cada filial.". Ela roda depois do deploy da API. A primeira sincronização
seguinte abre os ciclos por CNPJ.

**Frontend (`pages/inadimplencia/`).**

- `TabelaDeEmpresas`: embaixo do nome, o documento formatado e, se `cnpjs_no_grupo > 1`,
  um botão-link "grupo: N CNPJs devendo" que preenche a busca com o `grupo` (8 dígitos).
  O clique não abre o modal da linha.
- `FilaDoDia`: a mesma linha de documento e grupo, mas sem o clique.
- `ModalDaEmpresa` / `TitulosDaEmpresa`: sem o agrupamento por filial, numa lista só. O
  cabeçalho mostra o documento e o grupo.
- `FormularioDeContato`: sai o select "Filial".
- `LinhaDoTempo`: evento `do_grupo` com a marca "do grupo, antes da mudança para CNPJ". O
  bloco da observação diz "do grupo" quando `observacao_do_grupo`.
- Status `migrado`: rótulo "Migrado para CNPJ" onde o status aparece (linha do tempo,
  ciclos antigos). Ele nunca aparece como status de empresa na lista, porque o ciclo
  migrado já está encerrado.
- Placeholder dos Indicadores, "Nome ou CNPJ (a raiz pega as filiais)": continua certo.
- Exportar Excel: as colunas acompanham a lista (CNPJ e grupo no lugar de filiais).

## Fora do escopo

Contas a Receber, Conciliação, "Pagos no banco" (já é por título) e o dbt.

## Testes

Backend: chave por CNPJ (duas filiais da mesma raiz viram duas empresas, com
`cnpjs_no_grupo = 2`); a busca de 8 dígitos por prefixo; o histórico e a observação do
grupo no detalhe; sincronizar não fecha ciclo de raiz; a migration encerra os ciclos e é
idempotente (rodar duas vezes não duplica o evento); registrar contato sem filial. Os
testes existentes de inadimplência e cobrança são atualizados para a chave nova. Frontend:
a linha com o grupo clicável preenche a busca; a fila mostra o grupo; o modal sem as
filiais; a linha do tempo com a marca do grupo; o formulário sem o select.

## Entrega

Merge na main, varredura, push. Deploy do `datacore-sistema` primeiro (o front novo
funciona com a API antiga; o antigo quebra com a API nova e com o status `migrado`),
depois a `datacore-api`, depois a migration 025 aplicada pelo Claude (scp + docker cp +
psql, autorizado), antes do próximo timer de `extrair_contas`/`conciliar_bancos`. Pedir ao
Financeiro para recarregar a página.
Conferir em produção: zero ciclos abertos por raiz e ciclos novos por CNPJ (depois da
próxima sincronização ou disparo manual, se houver rota). Recado HS.OS
`docs/para-o-hsos/2026-12-16-inadimplencia-por-cnpj.md`, sem enviar.
