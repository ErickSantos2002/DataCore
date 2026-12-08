# O mês pelo banco — regime de caixa para o Midas (frente 3 do Open Finance)

Criado em 08/12/2026. Série: ver `2026-12-08-caixa-com-saldo-real-design.md` (frente 1).

## Por quê

O DRE (`gold.dre_mensal`) e o Balancete da tela contam o mês pela **emissão** da conta no
Tiny (parcelamento pelo vencimento). Isso diz se o mês deu lucro "no papel", não se o
dinheiro entrou. Com o extrato do Open Finance dá para contar o mesmo mês pelo **dinheiro
que passou no banco** e comparar: "o DRE de outubro deu lucro de X, mas o caixa encolheu Y
por causa de Z".

## Quem usa (decisão do Erick, 08/12/2026)

**O Midas.** "Tudo basicamente vai ser focado no Midas"; tela e sistema entram depois, num
plano completo que junta as frentes da série. Abordagem A escolhida pelo Erick.

## Abordagens

- **A. Duas tabelas no gold (escolhida):** `caixa_mensal_realizado` (mês × linha do DRE ×
  origem da classificação) e `caixa_x_competencia_mensal` (mês: papel × banco).
- B. Só totais por natureza do movimento. Rápido, mas não compara com o DRE.
- C. Colunas de caixa dentro do `dre_mensal`. Descartada: dois "custos de outubro" que não
  batem na mesma tabela confundem (o cabeçalho do `dre_mensal` argumenta isso).

## Objetivo

1. **`gold.caixa_mensal_realizado`** — o que entrou e saiu das contas correntes em cada
   mês, classificado nas linhas do DRE, dizendo quanto de cada linha é certo (conta do
   Tiny casada) e quanto é palpite. O total do mês fecha exato com o extrato.
2. **`gold.caixa_x_competencia_mensal`** — uma linha por mês: as mesmas linhas no DRE
   (papel) e no banco (caixa), a diferença, e a variação do saldo.
3. Especificação para o HS.OS (`docs/para-o-hsos/`).

## Não objetivos / anti-objetivos

- Não muda o DRE nem o Balancete; não é tela; não escreve fora do dbt.
- Não esconde palpite: toda linha diz de onde veio a classificação.
- Não inventa mês: mês em que algum banco ainda não tinha extrato vem marcado, e o Midas
  não compara mês incompleto.

## Como funciona

### Universo

Todos os movimentos das contas `BANK` dos itens de `operacao.itens_escolhidos`, menos a
classe `interno` (transferência entre contas nossas: soma zero). Cada classe vira:

| Classe | Linha no caixa |
|---|---|
| `externo` | classificada como abaixo |
| `fatura_cartao` | `cartao` |
| `socio` | saída → `dividendos` (retirada); entrada → `aporte_socio` (linha própria) |
| `aplicacao` | `aplicacao_financeira` (líquido: resgate − aplicação). Fica FORA do resultado de caixa operacional; entra na variação do saldo. |

### Classificação do `externo` (origem, na ordem)

1. **`tiny`** — casamento forte: a linha do DRE da(s) conta(s) casada(s)
   (`fato_contas_pagar.linha_dre` no a pagar). Movimento casado com várias contas: o
   valor é repartido entre elas pela proporção do `valor_titulo`. No a receber, casado é
   `recebimento_de_clientes`.
2. **`categoria_sugerida`** — sem casamento forte, a categoria que a contraparte mais usa
   no Tiny, levada à linha do DRE pelo seed `categoria_dre`. A regra sai do
   `banco_sem_tiny` para um modelo silver compartilhado (`stg_contraparte_categoria`,
   histórico de 12 meses a partir de hoje) e vale para TODO o extrato, não só 180 dias.
   *(Decisão do Claude: o mix de origem de um mês velho pode mudar com o build — é
   palpite, e a coluna `origem` diz.)* No a receber, toda sugestão vai para
   `recebimento_de_clientes` (o `categoria_dre` só mapeia o a pagar).
3. **`natureza`** — senão, pela natureza do movimento (frente 2): folha → `pessoal`;
   imposto → `impostos` (o banco não diz se é sobre venda ou lucro); dívida →
   `amortizacao_de_divida`; tarifa → `tarifas_bancarias`; cartão → `cartao`; importação →
   `importacao`; cobranca_boleto → `recebimento_de_clientes`; cliente →
   `recebimento_de_clientes` SÓ se a contraparte tem conta a receber no Tiny (senão
   `sem_classificacao` — empréstimo ou devolução de fornecedor não inflam a receita);
   rendimento → `rendimento`; estorno → `estorno`.
4. **`sem_classificacao`** — o resto (fornecedor sem histórico, outros), na linha
   `sem_classificacao` do lado.

### `gold.caixa_mensal_realizado` — colunas

`mes`, `lado` (entrada/saida), `linha_dre`, `origem` (tiny, categoria_sugerida,
natureza, sem_classificacao, classe), `movimentos`, `valor` (positivo),
`mes_completo`. Chave:
(mes, lado, linha_dre, origem).

Fecha: por mês, soma das entradas − saídas = soma do `valor_caixa` do universo.

### `mes_completo` (decisão do Claude)

O mês já terminou (`mes < mês corrente`) E todo banco escolhido tem movimento num mês
ANTERIOR a ele (o primeiro mês de extrato de cada banco é tratado como parcial — não há
data de início gravada, e o primeiro movimento pode não ser no dia 1º). Conservador: um
mês bom pode ficar marcado incompleto; um incompleto nunca passa por completo.

### `gold.caixa_x_competencia_mensal` — colunas

Uma linha por mês do extrato:
Pares que comparam a MESMA coisa nos dois lados (decisão do Claude, revisão de 08/12 —
o `resultado` do DRE desconta CMV, que não existe no banco; a contrapartida de caixa do
estoque é a importação, que fica em par próprio):

| Banco | Papel (`dre_mensal`) |
|---|---|
| `entradas_clientes` | `receita_bruta` |
| `saidas_operacionais` (linhas de natureza `operacional` do seed) | `despesa_operacional` |
| `impostos` | `impostos_sobre_venda + impostos_sobre_lucro` |
| `tarifas_bancarias` | `despesa_financeira` |
| `resultado_caixa` = entradas_clientes − saídas operacionais − impostos − tarifas | `resultado_papel_sem_cmv` = `resultado + cmv` |
| `importacao` | `importacao` (e `cmv` ao lado, só informativo) |
| `amortizacao_de_divida` | `amortizacao_de_divida` |
| `dividendos` | `dividendos` |
| `investimento` (linhas de natureza `investimento`: equipamentos, investimentos) | `investimento` |

Só no banco: `aporte_socio`, `rendimento`, `estorno`, `aplicacao_financeira_liquida`,
`sem_classificacao_entrada`, `sem_classificacao_saida`, `outras` (o que o seed marca como
`desconsiderada` e cai em casamento forte), e `variacao_saldo` (soma de tudo, sem o
interno). Diferença de cada par = banco − papel.

- **confiança**: `pct_saida_classificada_pelo_tiny`, `pct_saida_por_palpite`,
  `pct_saida_sem_classificacao`; `mes_completo`.

## O que não pode acontecer

- **Mês incompleto comparado como completo** — `mes_completo` em toda linha; o recado do
  HS.OS manda ignorar.
- **Caixa que não fecha com o extrato** — teste de severidade `error`.
- **Dinheiro contado duas vezes** — o interno fica fora; movimento casado com várias contas
  é repartido, nunca somado inteiro em cada uma.

## O que fica com quem constrói

- O mapeamento exato natureza → linha (macro ou seed), com o código da categoria tirado de
  `categoria_sugerida` (texto "6.8 - …").
- Testes: fechamento com o extrato; chave única; `mes_completo` coerente.
- A lista de linhas "operacionais" sai do seed `categoria_dre` (natureza `operacional`).
