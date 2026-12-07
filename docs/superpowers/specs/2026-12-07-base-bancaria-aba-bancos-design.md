# Base bancária + aba Bancos — design

Entrega 1 de 5 da série "análise financeira com os bancos". Catálogo do que a
Pluggy entrega: `docs/open-finance.md`.

## Por quê

O Gerenciamento Financeiro é visto só pelo Erick e pelo Nicholson. Hoje ele
mostra só o que foi lançado no Tiny. O objetivo da série é cruzar Tiny, notas de
serviço e bancos e responder: o que foi faturado e não entrou, o que o Tiny diz
que está aberto mas já foi pago ou recebido, quem cobrar de fato e quanto temos
e vamos ter.

A série, na ordem combinada com o Erick:

1. **Base bancária + aba Bancos** (este documento)
2. Conciliação extrato × contas a receber, contas a pagar e notas de serviço
3. Cobrança afinada pela conciliação
4. Caixa: saldo real no projetado e balancete pelo regime de caixa
5. Custos bancários, cartão, dívida e investimentos

A entrega 1 tem dois papéis. Guarda no nosso banco de dados tudo o que a
Pluggy entrega, que é a base das entregas 2 a 5. E já responde, sozinha,
"quanto temos hoje e onde".

## Objetivos

- Toda atualização de um banco na Pluggy grava no `datacore`: contas com todos
  os saldos, extrato (12 meses na primeira vez, só o novo depois), cartões,
  investimentos e empréstimos, mais uma foto diária do saldo de cada conta.
- Aba **Bancos** no Gerenciamento Financeiro com a posição de caixa real, o
  detalhe por banco, a evolução do saldo e o extrato unificado.
- A tela `/open-finance` lista todas as conexões, não só a última.

## Fora desta entrega

- Conciliação, cobrança, caixa projetado e balancete pelo regime de caixa
  (entregas 2 a 4). A entrega 1 só deixa os dados prontos para elas:
  contraparte normalizada e transferência interna marcada.
- Pedir atualização à Pluggy (`PATCH /items/{id}`). A Pluggy já agenda uma
  sincronização diária por item. Só entra se ficar provado que ela não roda.
- dbt: as tabelas novas ficam em `operacao`. Os modelos vêm com a entrega 2.

## O que não pode acontecer

- **Saldo errado na tela.** Uma posição de caixa errada é pior que nenhuma,
  porque decisões vão sair dela. Na dúvida sobre uma regra de soma, mostrar as
  parcelas separadas, não um total duvidoso.
- **Contar duas vezes.** Cartão não entra no disponível. Aplicação automática
  não pode ser somada quando já está dentro do `balance`.
- **Extrato duplicado ou com buraco**, porque a conciliação vai se apoiar nele.
- **Abrir a aba consultando a Pluggy.** A aba lê só o `datacore`.

## Restrições

- Repo público: nada de número de conta, documento ou valor em código, teste
  ou comentário.
- A Pluggy exige resposta do webhook em até 5 s. A sincronização roda depois da
  resposta, como já é hoje (`BackgroundTasks`).
- Meu Pluggy: uma atualização por dia por item, um item por banco, consentimento
  de 12 meses.
- Extrato só pela `GET /v2/transactions` (a v1 responde 410), paginada por
  `next` (`?accountId=...&after=...`).
- Deploy manual: migration aplicada à mão, timer copiado à mão para a VPS.

## Abordagens consideradas

- **A. Webhook dispara a sincronização completa, com um timer diário de reserva (escolhida pelo Erick).**
  O `item/updated` chega quando a Pluggy termina a atualização diária, e o
  webhook já reage a ele. A mesma função roda num timer diário que cobre aviso
  perdido. Dado fresco, tudo guardado, histórico de saldo.
- B. Só o timer diário. Mais simples, mas pode atrasar até um dia e deixa o
  webhook sem uso.
- C. A aba consulta a Pluggy na hora. Descartada: não guarda o extrato, e sem
  extrato não existem as entregas 2 a 4.

## Desenho

### Uma função de sincronização, dois gatilhos

`sincronizar_item(item_id)`, em `app/services/`, faz:

1. Busca o item e grava `pluggy_itens`, como hoje. Novo: guarda também
   `lastUpdatedAt`, `nextAutoSyncAt` e `consentExpiresAt`.
2. Busca as contas e grava `pluggy_contas` com todos os saldos (ver abaixo).
3. Grava a foto do dia em `pluggy_saldos_diarios`.
4. Busca o extrato de cada conta e faz upsert em `pluggy_transacoes`.
5. Busca investimentos e empréstimos e grava a posição atual.

Gatilhos:
- O webhook (`item/created`, `item/updated`, `item/login_succeeded`) chama a
  função no lugar da gravação atual de item e contas.
- Job `app/jobs/sincronizar_pluggy.py`, por `deploy/rodar-job.sh`: passa por
  todo item não removido com status `UPDATED`. Timer
  `tiny-extrator@sincronizar_pluggy` uma vez por dia, depois do horário em que a
  Pluggy costuma atualizar (hoje ~14:40 UTC; sugestão: 15:30 UTC).

Um item que falha não impede os outros. O erro fica no evento ou no log do
job.

### Nome do banco

O item espelhado chama todos de "MeuPluggy". O banco sai do código bancário no
início de `bankData.transferNumber` (`033` Santander, `341` Itaú, `237`
Bradesco). Código desconhecido mostra o próprio código.

### Saldos da conta (`pluggy_contas`, colunas novas)

Conta corrente: aplicação automática (`automaticallyInvestedBalance`), limite e
uso do cheque especial. Cartão: limite, disponível, pagamento mínimo e
vencimento da fatura. Mais o banco derivado.

**Disponível de uma conta corrente** (regra por banco, numa função só, com teste):
- **Santander:** `balance` + `automaticallyInvestedBalance`. A aplicação
  automática (ContaMax) vem fora do `balance`.
- **Itaú:** só o `balance`. O campo de aplicação automática vem com o mesmo
  valor do saldo, e somar os dois contaria o dinheiro duas vezes.
- **Banco sem regra** (o Bradesco, até ser conectado e conferido): aparece na
  tabela por banco com conta e aplicação automática em colunas separadas e a
  marca "fora do total". Fica fora dos cards e da linha total do gráfico, com
  aviso. A API devolve as parcelas e o total só dos bancos com regra.
- O Nicholson confirmou em 07/12 que os valores da Pluggy são confiáveis. O
  CDB do Santander e o ContaMax são aplicações diferentes: o CDB entra em
  Investido, e o ContaMax entra em Disponível.

### Histórico de saldo (`pluggy_saldos_diarios`)

Uma linha por conta por dia: saldo, aplicação automática e, no cartão, a fatura.
Na mesma data, a última leitura vence. O histórico começa no dia em que a
entrega for ao ar. A Pluggy não dá saldo passado.

### Extrato (`pluggy_transacoes`)

Uma linha por transação da Pluggy (chave: `id`), com os campos do catálogo e o
JSON original. Campos derivados, para as próximas entregas:

- **Contraparte:** em crédito, o pagador; em débito, o recebedor. Grava
  documento, tipo (CPF/CNPJ) e nome.
- **Classe do movimento** *(decisão do Claude)*. Cada lançamento recebe uma
  classe, e as entregas 2 a 5 filtram por ela:
  - `externo`: entrada ou saída de verdade da empresa. É o padrão.
  - `interno`: contraparte com o CNPJ da empresa (o de `NFSE_CNPJ`; a empresa
    tem um CNPJ só, confirmado em 07/12) ou transferência entre contas nossas.
  - `aplicacao`: aplicação, resgate e rendimento
    (`RESGATE_APLIC_FINANCEIRA`, `RENDIMENTO_APLIC_FINANCEIRA`, descrições de
    aplicação como "APLICACAO CONTAMAX"). O rendimento é receita financeira,
    mas fica nesta classe para a conciliação não tentar casar com título.
  - `fatura_cartao`: o pagamento da fatura nos dois lados, débito na conta
    corrente e crédito na conta do cartão.
  - A regra fica numa função só, com teste, e é fácil de corrigir quando a
    conciliação mostrar um caso que escapou.
- **Valor com sinal de caixa:** entrada positiva, saída negativa. No cartão, a
  compra vem positiva da Pluggy e precisa ser invertida.

Carga: na primeira sincronização da conta, os 12 meses. Depois, a partir da
última data gravada menos uma folga de alguns dias, para pegar lançamentos que
o banco registra com atraso. Cartão tem lançamento `PENDING`, que muda ou some
quando a fatura fecha. Um pendente que não volta numa leitura posterior que
cobre a data dele sai da tabela.

### Investimentos e empréstimos

Uma linha por aplicação e por contrato, com a posição da última leitura. Os
principais campos ficam em colunas e o JSON original vai junto. Aplicação com
saldo zero continua gravada, mas não aparece na tela. Os empréstimos vêm
incompletos (o Giro do Itaú não aparece) e por isso **não** entram na posição
de caixa nesta entrega.

### API

Novo router `financeiro_bancos`, com a guarda `DIRETORIA` das outras rotas do
Gerenciamento Financeiro. Na prática, essa guarda libera só o Erick e o
Nicholson: dos três ids da lista, um não existe em `auth.usuarios`.
Conferido em 07/12.

O **Midas** (o agente financeiro do HS.OS, que entra com o token de agente)
também lê as três rotas. Elas entram em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` e no
`GET /agente/capacidades`, com teste. Decisão do Erick em 07/12.

- `GET /financeiro/bancos`: posição atual. Contas por banco, totais, investimentos,
  cartões e o estado de cada conexão (última atualização, erro, consentimento
  a vencer).
- `GET /financeiro/bancos/saldo-diario?dias=`: série para o gráfico.
- `GET /financeiro/bancos/extrato?banco=&de=&ate=&sentido=&busca=&pagina=`:
  extrato unificado e paginado.

### A aba Bancos

Sexta aba do Gerenciamento Financeiro. *(Decisão do Claude)* Os bancos
esperados (Santander, Itaú, Bradesco) ficam numa lista fixa no backend, junto
do mapa de código bancário. Assim, um banco ainda não conectado aparece como
"não conectado".

```
 Visão Geral | Balancete | Centro de Custo | Meta | Notas de Entrada | [Bancos]

 Atualizado hoje 11:42 · Santander ✓ · Itaú ✓ · Bradesco não conectado
 ⚠ (aviso se uma conexão deu erro ou o consentimento vence em < 30 dias)

 ┌ Disponível ──┐ ┌ Investido ───┐ ┌ Faturas de cartão ┐ ┌ Posição líquida ┐
 │ conta + aplic│ │ CDB, fundos  │ │ a pagar           │ │ disp + inv − fat │
 └──────────────┘ └──────────────┘ └───────────────────┘ └──────────────────┘

 Por banco
 Banco     | Conta | Aplic. autom. | Investido | Cheque esp. (uso/limite) | Cartão (fatura/limite) | Total
 Santander |  ...  |      ...      |    ...    |          ...             |          ...           |  ...
 Itaú      |  ...  |      ...      |    ...    |          ...             |           —            |  ...

 Saldo disponível por dia   (linha por banco + total; começa no dia em que entrar no ar)

 Extrato   [banco ▾] [entradas/saídas ▾] [período] [buscar…]
 Data | Banco | Descrição | Contraparte | Categoria | Valor
 ...  (paginado; transferência interna em cinza)

 Investimentos (aplicação, emissor, vencimento, taxa, saldo)
 Empréstimos (aviso: lista incompleta, a dívida oficial está no balancete)
```

A aba carrega os próprios dados ao ser aberta. Não entra no carregamento de
faturamento e contas a pagar das outras abas.

### Tela `/open-finance`

Lista todas as conexões (banco derivado, estado, última atualização,
vencimento do consentimento) em vez de só a última conectada.

## Pendências fora do código


- O Bradesco é conectado quando der, pelo mesmo fluxo.
- Limpar na Pluggy o item abandonado em `WAITING_USER_INPUT`.

## Deixado para quem for construir

- Nomes de colunas e de tabelas novas, dentro do padrão de `operacao`.
- A folga exata da carga incremental e o horário final do timer.
- Se o webhook chama a função inteira ou só parte dela quando `item/updated`
  chega para um item que acabou de ser sincronizado pelo job.
- Visual da aba: seguir o design system e os padrões das abas que já existem.
