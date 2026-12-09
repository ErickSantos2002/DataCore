# Reconexão de banco sem perder histórico — design curto

Onda 3 do plano do Open Finance (`2026-12-08-plano-sistema-open-finance.md`), grupo
"Reconexão de banco / Pluggy". Caminho aprovado pelo Erick em 09/12/2026.

## Por quê

Ao reconectar um banco no Meu Pluggy nasce um item novo com contas de `conta_id` novo.
O extrato volta inteiro (12 meses) e a conciliação refaz os casamentos a cada rodada,
mas a foto diária de saldo (`operacao.pluggy_saldos_diarios`) fica presa ao `conta_id`
antigo, e a Pluggy não devolve saldo passado: o histórico de saldo da aba Bancos e da
`gold.semana_pelo_banco` recomeça do zero. O Santander vai ser reconectado nos próximos
dias. E uma conta que some da Pluggy dentro do mesmo item continua em
`pluggy_contas` com a última foto, somando saldo velho no caixa.

## Abordagens

- **A (escolhida): identidade estável da conta numa view.** `banco + tipo + número` não
  muda na reconexão. Uma view nova junta os `conta_id` que são a mesma conta e marca qual
  conta está vigente; os leitores do saldo passam a usar a chave estável. Sem mexer em
  dado gravado, reversível com um `DROP VIEW`.
- B: reescrever o `conta_id` antigo para o novo nas fotos a cada reconexão. Mexe em dado
  histórico, precisa de um passo manual ou de lógica no job, e erra calado se o número
  mudar de formato.
- C: só documentar. O custo cresce a cada dia de foto acumulada.

## O que muda

- **Migration 023:** view `operacao.contas_bancarias`, uma linha por `conta_id` (todos
  os itens, removidos inclusive): `conta_id, item_id, banco, tipo, numero, chave,
  escolhida, vigente`.
  - `banco` = `coalesce(pluggy_contas.banco, pluggy_itens.banco, 'Banco desconhecido')`
    (o mesmo desconhecido da `itens_escolhidos`).
  - `chave` = `banco || '|' || tipo || '|' || coalesce(subtipo, '') || '|' || coalesce(numero, conta_id::text)` (o subtipo separa corrente e poupança de mesmo número) — sem
    número, a conta não junta com nada (cai no comportamento de hoje).
  - `escolhida` = o item está em `operacao.itens_escolhidos`.
  - `vigente` = `escolhida` e a conta foi lida na última leitura do item:
    `lido_em >= max(lido_em) das contas do mesmo item - interval '1 hour'`.
  - Dono e permissões no molde da 020.
- **Saldo de hoje** (`gold.caixa_saldo_inicial`): só contas `vigente` (some a foto velha).
- **Histórico de saldo** (`gold.semana_pelo_banco` e `GET /financeiro/bancos/saldo-diario`):
  fotos de todas as contas cuja `chave` é de uma conta vigente; por `(chave, dia)` vale a
  foto de `lido_em` mais recente; "dia completo" = toda chave vigente com foto.
- Extrato, conciliação e o resto do dbt seguem pelo `itens_escolhidos` (o extrato volta
  inteiro no item novo).

## Fora

- "Início do extrato contado por banco, não por conta" (frente 3) e o resto da onda 3.
- Apagar o item antigo na Pluggy.

## Sucesso

Depois de reconectar o Santander, a aba Bancos continua mostrando o saldo dos dias
anteriores à reconexão, a `semana_pelo_banco` mantém o saldo das semanas passadas e o
caixa de hoje soma só contas lidas na última leitura.
