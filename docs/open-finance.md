# Open Finance — o que a Pluggy entrega

Catálogo do que o DataCore consegue ler dos bancos da empresa pelo Open Finance,
levantado em 07/12/2026 com Santander e Itaú conectados. É a base para usar
esses dados no Gerenciamento Financeiro.

> Repo público: este documento descreve **campos e comportamento**, nunca
> valores, números de conta ou documentos.

## Como a conexão funciona

- **Agregador:** Pluggy (`api.pluggy.ai`), credenciais `PLUGGY_CLIENT_ID` /
  `PLUGGY_CLIENT_SECRET` no `datacore-api`.
- **Meu Pluggy:** o titular conecta os bancos em meu.pluggy.ai (grátis, até 5
  contas da mesma titularidade, sem uso comercial). Depois, na tela
  `/open-finance`, escolhe o conector **MeuPluggy** no widget. **Aceita conta PJ.**
- **Um item por banco:** cada autorização pelo widget cria um item novo na
  Pluggy, e cada item espelha **um** banco. Hoje são três itens: Santander,
  Itaú e um abandonado na espera (`WAITING_USER_INPUT`).
- **Consentimento:** vale 12 meses (`consentExpiresAt`). Precisa renovar antes
  de vencer.
- **Atualização:** a Pluggy agenda sozinha uma sincronização diária
  (`nextAutoSyncAt`). Falta confirmar se ela roda mesmo antes de descartar o job
  de `PATCH /items/{id}`.
- **Webhook:** `POST /pluggy/webhook?segredo=...` recebe `item/created`,
  `item/updated` etc. e grava itens, contas e saldo. Hoje grava **só** isso.

## Produtos disponíveis

Os dois itens trazem os mesmos produtos: `ACCOUNTS`, `CREDIT_CARDS`,
`TRANSACTIONS`, `PAYMENT_DATA`, `INVESTMENTS`, `INVESTMENTS_TRANSACTIONS`,
`IDENTITY`, `LOANS`, `BROKERAGE_NOTE` e `EXCHANGE_OPERATIONS`.

### Contas — `GET /accounts?itemId=`

| Campo | O que é |
|---|---|
| `type` / `subtype` | `BANK/CHECKING_ACCOUNT` (conta corrente) ou `CREDIT/CREDIT_CARD` |
| `name`, `number` | nome que o banco dá e número da conta |
| `balance` | saldo. **Na conta corrente não inclui a aplicação automática.** |
| `bankData.automaticallyInvestedBalance` | quanto está na aplicação automática (o ContaMax no Santander) |
| `bankData.overdraftContractedLimit` / `overdraftUsedLimit` | limite do cheque especial e quanto está usado |
| `bankData.transferNumber` | banco/agência/conta formatados |
| `creditData` | cartão: `creditLimit`, `availableCreditLimit`, `minimumPayment`, `balanceDueDate`, `brand`, `level`, `status` |

⚠️ **Saldo disponível de verdade = `balance` + `automaticallyInvestedBalance`.**
No Santander, o `balance` sozinho mostra só uma fração do dinheiro. No Itaú, os
dois campos vêm com o mesmo valor: confirmar contra o internet banking antes de
somar, para não contar duas vezes.

⚠️ **Cartão:** `balance` positivo é a fatura (quanto se deve). Nunca entra na
soma do caixa.

### Extrato — `GET /v2/transactions?accountId=`

- A v1 (`/transactions`) foi desligada (responde 410). A v2 não aceita
  `pageSize` nem `cursor`: a resposta traz `next` no formato
  `?accountId=...&after=...`, e a próxima página é `/v2/transactions` + `next`.
- **Histórico:** 12 meses.
- **Conta corrente:** volume mensal na casa das centenas de lançamentos no
  Santander e das dezenas no Itaú, todos `POSTED`.

| Campo | Preenchido | O que é |
|---|---|---|
| `date`, `amount`, `type` (`CREDIT`/`DEBIT`), `description`, `descriptionRaw` | sempre | o lançamento |
| `category` / `categoryId` | sempre | categoria da Pluggy (em inglês: `Transfer - PIX`, `Taxes`, `Fixed income`...) |
| `operationType` | sempre | tipo do Open Finance: `PIX`, `TED`, `BOLETO`, `TARIFA_SERVICOS_AVULSOS`, `CONVENIO_ARRECADACAO`, `OPERACAO_CREDITO`, `RESGATE_APLIC_FINANCEIRA`, `RENDIMENTO_APLIC_FINANCEIRA`, `ENCARGOS_JUROS_CHEQUE_ESPECIAL`... |
| `paymentData.paymentMethod` | sempre | `PIX`, `TED`, `TEF`, `BOLETO`, `OTHER` |
| `paymentData.payer.documentNumber` | ~90% dos lançamentos (Santander) | **CPF/CNPJ de quem pagou** |
| `paymentData.receiver.documentNumber` | ~80% dos lançamentos (Santander) | **CPF/CNPJ de quem recebeu** |
| `paymentData.payer/receiver.name`, banco, agência, conta | parcial | nome e dados bancários da contraparte |
| `merchant.cnpj`, `businessName`, `cnae` | ~30% | estabelecimento identificado pela Pluggy |

No Itaú, o documento da contraparte vem em ~55–70% dos lançamentos e o nome
quase nunca.

- **Cartão:** além dos campos acima, `creditCardMetadata` traz `billId`
  (fatura), `billPostDate`, `billForecastDate`, `cardNumber` (final),
  `payeeMCC`, parcelas (`installmentNumber`/`totalInstallments`) e
  `amountInAccountCurrency` em compra no exterior. Há lançamentos `PENDING`
  (ainda não fechados). O valor da compra vem **positivo**.

### Investimentos — `GET /investments?itemId=`

Por aplicação: `type`/`subtype` (CDB, fundo de renda fixa...), `name`,
`issuer`/`issuerCNPJ`, `balance`, `amount`, `amountOriginal`,
`amountWithdrawal`, `rate`/`rateType`/`fixedAnnualRate`, `issueDate`,
`dueDate`, `taxes`, `status` e a data da posição (`date`). Aplicações já
resgatadas continuam aparecendo com saldo zero.

Movimentos: `GET /investments/{id}/transactions`, com `movementType`,
`amount`, `netAmount`, `expenses` (IR, IOF, taxas) e `tradeDate`.

### Empréstimos — `GET /loans?itemId=`

`productName`, `contractAmount`, `contractDate`, `dueDate`, `CET`,
`interestRates`, `contractedFees`, `installments` (total, pagas, a vencer,
atrasadas, restantes), `payments.contractOutstandingBalance` (saldo devedor),
`payments.releases` (pagamentos feitos) e `warranties`.

⚠️ **Incompleto:** o capital de giro do Itaú (parcela mensal debitada na conta)
**não aparece** em `/loans`. Só aparece a parcela no extrato
(`OPERACAO_CREDITO`). A dívida bancária continua vindo do balancete.

### Identidade — `GET /identity?itemId=`

Razão social, CNPJ, data de abertura, endereços, telefones, e-mails, sócios
(`parties`, `qualifications`) e relacionamentos financeiros. Serve para
conferir que o item é mesmo da empresa, não para mostrar na tela.

## O que o DataCore guarda hoje

Desde 07/12/2026 (migration 018), cada atualização de um item grava tudo (webhook
`item/created|updated|login_succeeded` e, de reserva, o timer diário
`tiny-extrator-pluggy` às 15:30 UTC):

| Tabela (`operacao`) | Conteúdo |
|---|---|
| `pluggy_eventos` | todo evento do webhook, com payload e erro |
| `pluggy_itens` | item, banco (pelo código bancário), status, erro, datas de atualização e consentimento |
| `pluggy_contas` | conta, saldo, aplicação automática, cheque especial, dados do cartão |
| `pluggy_saldos_diarios` | foto do saldo por conta e dia (histórico começa em 07/12/2026) |
| `pluggy_transacoes` | extrato de 12 meses, relido inteiro a cada sincronização, com contraparte, valor de caixa e classe (`externo`, `interno`, `socio`, `aplicacao`, `fatura_cartao`) |
| `pluggy_investimentos` / `pluggy_emprestimos` | posição da última leitura |

### Conciliação extrato × Tiny (migration 019)

| Tabela (`operacao`) | Conteúdo |
|---|---|
| `conciliacao_rodadas` | uma linha por execução do job, com o resumo de qualidade (jsonb) |
| `conciliacao_casamentos` | pares extrato × título da última rodada, regravados inteiros; um título casa uma vez só (`forca` forte ou provável, `criterio`) |

- **Classes:** `interno` = contraparte com o CNPJ da empresa ou, sem documento,
  nome da empresa na descrição; `socio` = documento da contraparte na lista de
  sócios (retirada). Só `externo` entra na conciliação.
- **Job:** `conciliar_bancos`, timer `tiny-extrator-conciliacao` às 16:15 UTC
  (13:15 em Brasília), depois da reserva da Pluggy.
- **8 critérios**, do mais forte ao mais fraco: entradas × a receber `R1`, `R1R`,
  `R2` (soma de 2 a 6 títulos), `R2R` (fortes) e `R3` (provável, sem CNPJ);
  saídas × a pagar `P1`, `P1R` (fortes) e `P2` (provável). `R` no fim = variante
  pela raiz do CNPJ. Na dúvida, não casa. Detalhe em
  `docs/superpowers/specs/2026-12-07-conciliacao-design.md`.
- **Tela:** aba **Conciliação** do Gerenciamento Financeiro, lê
  `/financeiro/conciliacao/resumo`, `/pendencias` e `/socio`.
- **Configuração** (`datacore-api`, EasyPanel): `SOCIOS_DOCUMENTOS` e
  `EMPRESA_NOMES_EXTRATO` são lista separada por vírgula, vazia por padrão,
  preenchida no EasyPanel. Nunca no repo.

A aba **Bancos** do Gerenciamento Financeiro lê essas tabelas por
`/financeiro/bancos*`. Regra de saldo disponível: Santander = conta + aplicação
automática; Itaú e Bradesco = só a conta (no Bradesco, a aplicação automática da
corrente é o total corrente + poupança, conferido no Meu Pluggy em 07/12).

## O que isso destrava no Gerenciamento Financeiro

| Ideia | Dados usados | Hoje |
|---|---|---|
| **Posição de caixa real:** saldo por banco + aplicação automática + investimentos, menos fatura do cartão | contas, `bankData`, investimentos | ninguém sabe o saldo; o Tiny não tem |
| **Ponto de partida do caixa projetado** | saldo disponível | o projetado começa sem saldo inicial |
| **Conciliação Tiny × banco:** casar recebimentos e pagamentos do extrato com as contas do Tiny pelo CNPJ da contraparte + valor + data | extrato, `paymentData.*.documentNumber` | baixa manual no Tiny |
| **Inadimplência mais precisa:** título aberto no Tiny que já tem crédito do mesmo CNPJ no banco | extrato + contas a receber | só o Tiny |
| **Balancete pelo regime de caixa:** entradas e saídas que de fato passaram no banco, por mês, ao lado do que o Tiny registra | extrato | só o Tiny |
| **Custo bancário:** tarifas, IOF, juros de cheque especial, por banco e por mês | `operationType`, `category` | invisível |
| **Cartão corporativo:** fatura aberta, limite usado, gastos por categoria/estabelecimento | cartão, `creditCardMetadata`, `merchant` | invisível |
| **Endividamento e investimentos:** saldo devedor, parcelas e taxas; carteira por banco | empréstimos, investimentos | balancete à mão |

## Pendências conhecidas

- Bradesco: regra de saldo definida em 07/12 (só a conta, como o Itaú).
- Confirmar se a sincronização diária automática roda (comparar
  `lastUpdatedAt` no dia seguinte).
- Confirmar a regra do saldo do Itaú (`balance` × `automaticallyInvestedBalance`).
- O extrato do Itaú tinha o último lançamento a uma semana da consulta: ver se
  é falta de movimento ou atraso do banco.
- A tela `/open-finance` mostra só o último item conectado.
- Itens abandonados em `WAITING_USER_INPUT` ficam na Pluggy: limpar.
