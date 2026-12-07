# Conciliação extrato × Tiny — design

Entrega 2 de 5 da série "análise financeira com os bancos". A entrega 1 (base
bancária e aba Bancos) está no ar desde 07/12/2026:
`docs/superpowers/specs/2026-12-07-base-bancaria-aba-bancos-design.md`.

## Por quê

O Erick e o Nicholson querem saber o que **de fato** aconteceu com o dinheiro,
não só o que foi lançado no Tiny:

- o que o Tiny diz que está aberto, mas já foi recebido ou pago no banco;
- o que foi faturado (NF-e de venda e NFS-e) e ainda não entrou no banco;
- que dinheiro entrou ou saiu do banco sem título nenhum no Tiny.

Esta entrega é a base das próximas. A cobrança (entrega 3) passa a tirar da
lista quem já pagou, e o caixa (entrega 4) usa o que foi recebido e pago de
fato.

## Decisões do Erick (07/12/2026)

- **Só mostrar.** O DataCore aponta o que casou. A baixa no Tiny continua
  manual. A baixa com um clique pode vir numa entrega seguinte, depois que a
  qualidade do casamento estiver medida.
- **Job Python que grava o resultado numa tabela.** Descartados: modelos no dbt
  (o casamento um para um e a soma de vários títulos ficam frágeis em SQL) e
  cálculo na hora pela API (pesado, sem resultado guardado para as próximas
  entregas e para o Midas).

## O que os dados mostram (medido em 07/12, de dez/2025 em diante)

- Contas a receber: 1.662 pagas (R$ 9,7 mi) e 524 em aberto (R$ 2,7 mi),
  quase todas com o CNPJ do cliente. O `historico` cita a nota de origem
  ("Ref. a NF nº 8247 … (parcela 6/10)").
- Entradas externas no banco: 1.666 (R$ 10,5 mi), 86% com o CNPJ do pagador.
  48% delas já casam com um título por CNPJ, valor e data próxima.
- 64 títulos em aberto no Tiny (R$ 166 mil) já têm a entrada no banco.
- Sem CNPJ, as entradas que mais pesam são:
  - "CR COB … CONF RECEBIMENTO" (boleto liquidado, Santander): 144, R$ 1,16 mi;
  - Getnet (maquininha): 55, R$ 127 mil, várias vendas num valor só.
- Contas a pagar: só 17 dos 371 títulos em aberto e 64% dos pagos têm o CNPJ
  do fornecedor. As saídas do banco trazem o documento em pouco mais da metade
  dos casos. O casamento a pagar vai acertar menos que o a receber.
- "TED 033.4021.HEALTH S D" é transferência entre contas nossas sem CNPJ, e
  hoje escapa da classe `interno`.

## Objetivos

1. Um job diário casa movimentos do banco com títulos do Tiny e grava cada
   casamento com a sua força (forte ou provável) e o critério que o produziu.
2. Uma aba **Conciliação** no Gerenciamento Financeiro mostra as pendências:
   - recebido ou pago de fato, ainda aberto no Tiny (para dar a baixa);
   - faturado e não recebido;
   - nota faturada sem título no Tiny;
   - movimento do banco sem título.
3. Medir a qualidade: quanto do dinheiro que passou pelo banco ficou casado,
   por critério, para decidir depois se a baixa com um clique é segura.

## Fora desta entrega

- Escrever no Tiny (baixa).
- Desmembrar os lotes da Getnet em vendas.
- Fatura do cartão corporativo contra contas a pagar.
- Correção manual de um casamento pela tela ("não é este título"). Fica para
  quando aparecerem erros reais. Até lá, um casamento errado se corrige
  ajustando a regra.
- A cobrança em si (entrega 3) e o caixa (entrega 4).

## O que não pode acontecer

- **Casamento errado apresentado como certo.** É o equivalente, nesta entrega,
  ao "saldo errado na tela" da entrega 1. Na dúvida (dois candidatos
  empatados), não casa: deixa o movimento e o título como pendentes.
- **Um movimento casado com dois títulos que somam mais que ele, ou um título
  casado com dois movimentos.** O casamento é um para um, exceto no caso
  explícito "uma entrada paga vários títulos do mesmo CNPJ", em que a soma bate
  exatamente.
- **Transferência entre contas nossas, aplicação, resgate, fatura de cartão ou
  retirada de sócio tratadas como receita ou despesa.** Só movimentos da classe
  `externo` entram.

## Desenho

### O job `conciliar_bancos`

`app/jobs/conciliar_bancos.py`, no mesmo padrão dos outros jobs
(`registrar_execucao`, `rodar-job.sh`). Timer diário depois da Pluggy (15:30
UTC) e das contas do Tiny (10:00 UTC): sugestão **16:15 UTC**, antes do dbt das
17:45.

Recalcula tudo a cada rodada (apaga e regrava o resultado numa transação só),
com uma janela que começa no primeiro lançamento do extrato (12 meses). A
rodada é determinística: os mesmos dados dão o mesmo resultado. Não existe
estado manual a preservar, porque a correção manual está fora desta entrega.

### Quem entra no casamento

- **Movimentos:** `pluggy_transacoes` da classe `externo`, em contas `BANK`, do
  item escolhido por banco (a mesma regra de "um item por banco" da entrega 1).
  Entrada = `valor_caixa > 0`, saída = `valor_caixa < 0`.
- **Títulos a receber:** `tiny.contas_receber` não excluídos na origem, situação
  `aberto`, `parcial` ou `pago`, com vencimento ou liquidação dentro da janela.
- **Títulos a pagar:** `tiny.contas_pagar`, com o mesmo filtro.
- Documento sempre só com dígitos (`so_digitos`).

### Os critérios, do mais forte ao mais fraco

A cada passo, só entram os movimentos e títulos que ainda não casaram nos
passos anteriores.

**A receber (entradas):**

1. **R1, forte.** Mesmo CNPJ, valor igual (diferença ≤ R$ 0,01) e data do
   movimento dentro da janela do título:
   - título pago: até 5 dias da `liquidacao`;
   - título aberto: entre a emissão (`data`) e o vencimento + 60 dias.
2. **R2, forte.** Mesmo CNPJ e soma exata de 2 a 6 títulos desse CNPJ, todos com
   a data do movimento dentro da janela.
3. **R3, provável.** Movimento sem CNPJ, valor igual e data até 5 dias do
   vencimento (aberto) ou da liquidação (pago), com **um único** título
   candidato. Cobre o "CR COB … CONF RECEBIMENTO" do boleto.

**A pagar (saídas):**

1. **P1, forte.** Mesmo CNPJ, valor igual e data até 5 dias da `liquidacao`
   (pago) ou do vencimento (aberto, até 30 dias depois).
2. **P2, provável.** Valor igual e data até 3 dias, com um único título
   candidato. O CNPJ não pesa: falta na maioria dos títulos a pagar.

**Raiz do CNPJ** *(decisão do Claude)*. Cliente com filial costuma pagar pelo
CNPJ da matriz: 438 títulos pagos casam só pelos 8 primeiros dígitos, com valor
exato e data na janela. Por isso cada critério com CNPJ ganha uma variante pela
raiz, logo depois da versão exata: **R1R** (depois do R1), **R2R** (depois do
R2) e **P1R** (depois do P1). A variante tem a mesma força e um código próprio,
para a qualidade de cada uma ser medida à parte.

**Empate** *(decisão do Claude)*:
- Nos critérios fortes (R1, R1R, R2, R2R, P1, P1R): quando um movimento tem
  mais de um título candidato (ou o contrário), escolhe o de data mais próxima.
  Se a data também empata, não casa nenhum.
- Nos critérios prováveis (R3, P2): o par só casa se for **único dos dois
  lados**. O movimento tem um só título candidato, e esse título tem um só
  movimento candidato. Sem desempate por data, porque sem CNPJ o risco de
  casar errado (tarifas, salários, boletos de mesmo valor) é alto.

### Onde o resultado fica (migration 019)

- `operacao.conciliacao_casamentos`: um registro por par movimento × título.
  Colunas: `transacao_id`, `lado` (`receber` | `pagar`), `titulo_id` (o `id` da
  tabela do Tiny), `forca` (`forte` | `provavel`), `criterio` (`R1`, `R1R`, `R2`, `R2R`, `R3`, `P1`, `P1R`, `P2`),
  `grupo` (o mesmo valor para os títulos de um R2), `valor_movimento`,
  `valor_titulo`, `conciliado_em`.
- `operacao.conciliacao_rodadas`: uma linha por rodada, com os números de
  qualidade:
  - quantos movimentos e quanto dinheiro de cada lado;
  - quantos casaram por critério;
  - quantos ficaram sem par.

### Classe `interno` pelo nome

A regra de classe da entrega 1 (`classe_do_movimento`) ganha um critério:
transferência cuja descrição traz o nome da empresa, como em "TED
033.4021.HEALTH S D", é `interno`. Como a sincronização relê os 12 meses todo
dia, a classe dos lançamentos antigos se corrige na rodada seguinte.

### Classe `socio` (decisão do Erick, 07/12)

Pagamentos ao sócio não são despesa a conciliar. No Tiny, o sócio aparece como
fornecedor em 142 títulos a pagar sem histórico. No banco aparecem
transferências redondas para o CPF dele ("SISPAG FORNECEDORES", Itaú).

- Variável nova de configuração com os documentos dos sócios (lista, vazia por
  padrão, preenchida no EasyPanel; nunca no código, porque o repo é público).
- `classe_do_movimento` ganha a classe `socio`: contraparte com documento de
  sócio. A ordem fica fatura de cartão, aplicação, interno, sócio e, por último,
  externo.
- Movimentos `socio` ficam fora do casamento. Títulos a pagar (e a receber) de
  sócio também ficam fora das pendências.
- A aba mostra um bloco à parte, "Retiradas do sócio", com o total no período e
  a lista dos movimentos.

### As pendências que a tela mostra

Todas saem das tabelas do Tiny, do extrato e de `conciliacao_casamentos`, na
consulta da API:

| Pendência | Regra |
|---|---|
| **Recebido de fato, aberto no Tiny** | título a receber `aberto`/`parcial` com casamento |
| **Pago de fato, aberto no Tiny** | título a pagar `aberto` com casamento |
| **Faturado e não recebido** | título a receber `aberto` sem casamento (já vencido ou a vencer, separados) |
| **Nota sem título no Tiny** | NF-e de venda autorizada (a mesma regra de "nota de venda" que o faturamento já usa) cujo número não aparece no `historico` de nenhum título a receber ("Ref. a NF nº N"), ou NFS-e não cancelada cujo **número do RPS** não aparece ("RPS nº N"). Os títulos de serviço citam o RPS, não o número da NFS-e: 734 das 764 NFS-e desde jun/2026 acham título assim |
| **Entrada sem título** | entrada `externo` sem casamento |
| **Saída sem título** | saída `externo` sem casamento |
| **Baixado no Tiny sem movimento** | título `pago` sem casamento. É informativo: pode ter sido pago em dinheiro, numa conta não conectada ou por um dos lotes (Getnet) |

### API

Router `financeiro_conciliacao`, guarda `DIRETORIA`, rotas na lista do agente
com `DIRETORIA_IDS` (o Midas lê):

- `GET /financeiro/conciliacao/resumo`: a última rodada (data, números de
  qualidade) e, para cada pendência, a quantidade e o valor.
- `GET /financeiro/conciliacao/socio?de=&ate=`: total e lista das
  retiradas do sócio.
- `GET /financeiro/conciliacao/pendencias?tipo=&banco=&de=&ate=&busca=&pagina=`:
  a lista de uma pendência, paginada, com os dados do título (cliente ou
  fornecedor, documento, vencimento, valor, situação no Tiny) e, quando houver,
  do movimento (data, banco, descrição, contraparte, valor, força, critério).

### A aba Conciliação

Sétima aba do Gerenciamento Financeiro, depois de Bancos.

```
 Conciliado em hoje 16:15 · 72% do dinheiro que entrou e 41% do que saiu casados

 ┌ Baixar no Tiny ──────┐ ┌ Faturado e não recebido ┐ ┌ Nota sem título ┐ ┌ Movimento sem título ┐
 │ a receber + a pagar   │ │ vencido / a vencer       │ │ NF-e + NFS-e     │ │ entradas / saídas    │
 └───────────────────────┘ └──────────────────────────┘ └──────────────────┘ └──────────────────────┘

 [Recebido, aberto no Tiny] [Pago, aberto no Tiny] [Faturado não recebido] [Nota sem título]
 [Entrada sem título] [Saída sem título] [Baixado sem movimento]        [banco ▾] [período] [buscar…]

 Cliente/fornecedor | Doc | Vencimento | Valor do título | Movimento (data · banco · valor) | Força
 ...  (paginado; "provável" destacado para conferir antes de baixar)

 Retiradas do sócio: total no período + lista

 Qualidade por critério (R1 R1R R2 R2R R3 P1 P1R P2): quantos casaram e quanto dinheiro
```

A aba carrega os próprios dados. Não entra no carregamento da tela-mãe.

## Restrições

- Repo público: nada de CNPJ, valor ou nome real em código, teste ou
  comentário. O nome da empresa na regra do `interno` sai de uma variável
  nova de configuração (lista de nomes, vazia por padrão, preenchida no
  EasyPanel), não de texto fixo no código.
- O job roda dentro do container da API, por `docker exec` (`rodar-job.sh`).
  Hoje são ~3.700 movimentos e ~4.000 títulos: cabe em memória.
- Deploy manual: migration aplicada à mão, timer copiado para a VPS.

## Deixado para quem for construir

- Nomes de colunas e índices dentro do padrão de `operacao`.
- Como buscar a soma de 2 a 6 títulos (R2) sem explodir as combinações: por
  exemplo, só entre títulos do mesmo CNPJ dentro da janela, com corte por
  quantidade.
- O horário final do timer.
- Visual da aba: seguir o design system e a aba Bancos.
