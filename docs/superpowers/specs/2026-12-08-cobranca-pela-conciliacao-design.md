# Cobrança afinada pela conciliação (entrega 3 do Open Finance)

Criado em 08/12/2026. Série: `2026-12-07-base-bancaria-aba-bancos-design.md` (1) e
`2026-12-07-conciliacao-design.md` (2).

## Por quê

A página `/inadimplencia` considera inadimplente o título vencido há mais de 30 dias
que o Tiny não marcou como pago. A baixa no Tiny é manual e atrasa — às vezes meses.
A conciliação (entrega 2) já sabe quais títulos o banco recebeu.

Medido em 08/12/2026: 127 títulos (R$ 342 mil) recebidos no banco e abertos no Tiny;
**76 deles (R$ 150 mil, 55 empresas) estão hoje na lista de inadimplentes**. O
financeiro corre o risco de cobrar quem já pagou, e o número de inadimplência que a
diretoria e o Midas leem está inflado.

Uma amostra dos casamentos foi conferida em 08/12 (critério R3, grupos CSN e VIX):
nenhum casamento errado.

## Objetivo

Quem já pagou no banco sai da cobrança e da conta da inadimplência, mas continua
visível como baixa pendente no Tiny. Nada além disso — o Erick não apontou outro
incômodo na cobrança hoje.

## Decisões do Erick (08/12/2026)

- **Abordagem B** (escolhida entre três):
  - A. tratar como pago e sumir da tela — descartada: um casamento errado esconderia um
    devedor real sem ninguém ver, e a baixa no Tiny seguiria esquecida;
  - **B. sair da conta, mas continuar à vista num grupo "Pago no banco, falta baixar
    no Tiny"** — escolhida;
  - C. só uma etiqueta, título segue no total — descartada: o número continua errado
    em R$ 150 mil.
- **Casamento provável não esconde.** Só casamento `forte` tira o título da conta. O
  `provavel` (R3: valor e data, sem pagador) fica na cobrança como hoje, com o aviso
  "possível pagamento em DD/MM (banco)".

## Como funciona

### Regra do título

Um título a receber é **pago no banco** quando, na última rodada da conciliação, tem
casamento `forte` em `operacao.conciliacao_casamentos` (lado `receber`) e o Tiny
ainda não o marcou como pago.

Para a inadimplência, título pago no banco conta como **quitado**: sem atraso, fora do
vencido, do inadimplente, das faixas e dos contadores, e a empresa deixa de aparecer
como devedora se não sobrar outro título vencido. A data de pagamento dele passa a ser
a data do movimento no extrato.

Título com casamento `provavel` não muda de conta: segue em aberto, com o aviso.

"O Tiny ainda não marcou como pago" segue `QUITADAS_A_RECEBER` da inadimplência
(pago/recebido), não o critério da conciliação.

**Chamada nossa — total a receber:** o título pago no banco sai também do "Total a
receber" (dinheiro que já entrou não é a receber). A taxa de inadimplência da carteira
muda nos dois termos — numerador e denominador — de forma coerente. Hoje são
R$ 342 mil a menos no total, dos quais ~R$ 190 mil nem vencidos.

**Chamada nossa — rodada velha não vale:** só conta a rodada da conciliação com até
3 dias (`conciliacao_rodadas.iniciada_em`). Se a última for mais velha (Pluggy fora do
ar, banco desconectado), nenhum título é tratado como pago no banco: tudo volta à
cobrança como hoje e a aba mostra o aviso "conciliação desatualizada desde DD/MM". O
`sincronizar` também não fecha ciclo por pagamento no banco nesse caso.

### Ciclo de cobrança

O `sincronizar` (já roda no fim do `extrair_contas`) passa a usar a mesma regra: se a
empresa não tem mais título vencido porque o restante foi pago no banco, o ciclo fecha
com status `pago` e a anotação **"Pago no banco (falta baixa no Tiny)."**, em vez de
"Sem títulos vencidos no Tiny.". Promessa cumprida por pagamento no banco não vira
`quebrada` (a ordem abre → fecha → quebra já garante isso) e a anotação de quebra
passa a dizer "sem pagamento no Tiny nem no banco".

**Chamada nossa:** o `conciliar_bancos` (16:15 UTC) também chama o `sincronizar` ao
terminar, para o ciclo fechar no mesmo dia da conciliação e não só na próxima carga
de contas. Se o `sincronizar` falhar ali, o job segue (registra o erro), como no
`extrair_contas`.

Se um título perder o casamento numa rodada seguinte, ele volta a contar como aberto e
o ciclo reabre pelo caminho normal (abertura de ciclo novo). Não há reversão especial.

### Indicadores (safra)

A safra usa a data do movimento como data de liquidação do título pago no banco. Um
título que venceu em junho e foi pago no banco em junho deixa de contar como safra
inadimplente. **Chamada nossa**, coerente com a regra acima.

### Tela (aba Cobrança)

- Card novo **"Pago no banco, falta baixar no Tiny"** ao lado dos atuais ("Sem contato",
  "Promessas nos próximos 7 dias", ...). Mostra quantidade de títulos e valor. Clicar
  lista esses títulos — cliente, número, vencimento, valor, data e banco do pagamento,
  critério — para quem dá baixa no Tiny trabalhar por ela.
- Esse card mostra **todos** os títulos a receber pagos no banco e abertos no Tiny,
  vencidos ou não (é a lista de baixas, não de inadimplência). **Chamada nossa:** o card
  ignora os filtros da aba.
- No modal da empresa, título pago no banco aparece riscado/esmaecido com "pago no banco
  em DD/MM"; título com casamento provável aparece normal, com o aviso de possível
  pagamento.

### Quem vê o quê (decisão do Erick, 08/12)

O financeiro (papel `financeiro`) é operacional: fatura, cobra e dá baixa — não faz
gestão financeira, que é só do Erick e do Nicholson. Ele vê **só o que usa no
trabalho**:

| Campo | Financeiro | Diretoria (Erick, Nicholson) |
|---|---|---|
| Cliente, nº do título, vencimento, valor | sim | sim |
| Data do pagamento e banco em que entrou (para dar a baixa na conta certa no Tiny) | sim | sim |
| Aviso "possível pagamento em DD/MM" no provável | sim | sim |
| Critério e força do casamento, descrição/contraparte do extrato, valor do movimento agrupado | não | sim |
| Aviso de conciliação desatualizada | sim (só "dados do banco desatualizados") | sim, com data da rodada |

A API não manda ao financeiro os campos que ele não vê (não basta esconder na tela).
Saldo, extrato e a aba Conciliação continuam só da diretoria.

**Chamadas nossas:** o formato exato da lista (dentro da aba ou num painel do card) e o
visual do riscado ficam com quem constrói, seguindo o padrão da página.

## Fora desta entrega

- Baixa com um clique no Tiny (segue manual, decisão da entrega 2).
- Contas a pagar (pago no banco, aberto no Tiny) — é da entrega 4 (caixa).
- Mudar a carência, as faixas ou a forma de cobrança por empresa.
- Os minors adiados da conciliação (regex "NF 1234", lista fixa de bancos etc.).

## O que não pode acontecer

- **Devedor real escondido.** Só casamento `forte` tira da conta; todo título tirado
  continua visível no card novo e no modal.
- **Conta diferente entre a lista, os cards, o modal, a safra e o ciclo.** A regra
  "pago no banco" vem de um lugar só (o `SQL_BASE` de `app/core/inadimplencia.py`), de
  onde todos leem.
- **Rota mais lenta de forma perceptível.** A junção com `conciliacao_casamentos` é por
  chave única `(lado, titulo_id)`.

## O que fica com quem constrói

- Como encaixar a regra no `SQL_BASE` (ex.: coluna `pago_no_banco` e `data_pagamento_banco`
  no CTE `titulos`, `quitada` passando a considerar o pago no banco).
- Nome da rota ou parâmetro que alimenta o card novo.
- Testes: os de `tests/test_inadimplencia*.py` e da cobrança cobrem a regra; casos
  mínimos: forte some da conta e aparece no card; provável fica na conta com aviso;
  empresa toda paga no banco fecha o ciclo com a anotação nova; título que perde o
  casamento volta.
