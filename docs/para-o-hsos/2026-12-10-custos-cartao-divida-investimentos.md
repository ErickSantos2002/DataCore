# Custos bancários, cartões, dívida e investimentos — para o Midas

Entrega 5 da série do Open Finance. Seis tabelas novas no gold, sem rota nova: o Midas lê
direto do schema `gold` (como as demais), atualizadas a cada `dbt_build` (3× ao dia). Só
contas/itens escolhidos (um item por banco).

## `gold.custo_bancario_mensal`

Mês × `banco` × `tipo_custo`, com `movimentos` e `valor` (sempre positivo).

| `tipo_custo` | O que é | 12 meses (dez/2026) |
|---|---|---|
| `tarifa_conta` | tarifas da conta corrente (PIX, TED, pacote, título vencido...) | ~R$ 11,7 mil |
| `iof_cartao` | IOF cobrado dentro da fatura do cartão | ~R$ 1,3 mil |
| `juros` | juros cobrados na conta | ~R$ 1,0 mil |
| `tarifa_cartao` | tarifa cobrada dentro do cartão | ~R$ 140 |
| `iof` | IOF de verdade na conta | ~R$ 100 |

- Débito "TARIFA ..." que a Pluggy rotula como IOF é tarifa (decidido na onda 3), não `iof`.
- Pagamento de fatura do cartão debitado na conta (Bradesco "GASTOS CARTAO DE CREDITO",
  "PROVISAO GASTO CART CRED") **não** é custo: é a fatura, já contada nos gastos do cartão.
- `iof_cartao` e `tarifa_cartao` também aparecem em `cartao_gastos_mensal` como categoria de
  gasto. São visões diferentes: não somar as duas tabelas.

## Cartões

- **`gold.cartao_posicao`** — um por cartão vigente (hoje 3): `banco`, `nome`, `limite`,
  `disponivel`, `usado` (= limite − disponível), `pct_usado`, `vencimento_fatura`, `lido_em`.
- **`gold.cartao_gastos_mensal`** — mês × `conta_id` × `categoria_pluggy` (nula vira
  `sem_categoria`): `compras`, `valor` líquido (compras − estornos) e
  `maior_estabelecimento`. Estorno sem compra na mesma categoria abate a categoria de maior
  gasto do cartão no mês; por isso `valor` pode, raramente, ficar negativo. ~R$ 228 mil desde
  abr/2026.

## `gold.divida_posicao`

Uma linha por dívida, por `origem`: `pluggy` (empréstimo com saldo e cheque especial usado),
`tiny_parcelamento` (lote parcelado em aberto no Tiny) e `extrato_giro` (estimado pela última
"PARCELA GIRO n/N" do extrato: `saldo = parcelas restantes × parcela`, sem juros,
`estimado = true`).

**Não somar origens.** As ~181 parcelas do Itaú no Tiny (~R$ 3,1 mi até jul/2030) são os
**dois contratos de capital de giro** (~R$ 32 mil todo dia 14 e ~R$ 34 mil todo dia 21, 44
parcelas restantes cada, ~R$ 1,4 mi + ~R$ 1,5 mi pelo extrato) **mais dois seguros** (~R$ 1 mil
cada, "DEBITO SEGURO" no extrato). As linhas do giro vêm com `sobrepoe_tiny = true`.

- A diferença Tiny (~3,1 mi) × extrato (~2,9 mi) é, em boa parte, parcela de out–dez já paga
  no banco e não baixada no Tiny. Por isso o `proximo_vencimento` do Tiny pode estar no
  passado sem a parcela estar atrasada.
- A Pluggy não entrega o giro do Itaú em `/loans`; hoje a origem `pluggy` está vazia
  (Pronampe quitado, cheque especial sem uso).

## Investimentos

- **`gold.investimentos_posicao`** — posição atual (saldo > 0): `banco`, `tipo`, `subtipo`,
  `nome`, `emissor`, `saldo`, `taxa`, `tipo_taxa`, `vencimento`, `data_posicao`. Hoje: CDB do
  Santander (103% CDI, vence 2030) e fundo de renda fixa do Itaú, ~R$ 1,39 mi juntos.
- **`gold.investimentos_diario`** — uma linha por investimento e `data_posicao`, gravada a
  cada build. **O histórico começa em 10/12/2026** e não pode ser refeito (a Pluggy só dá a
  posição atual). `data_posicao` é a data que o banco informa e chega com alguns dias de
  atraso: o histórico tem buracos e a mesma data pode ser regravada.

## Conciliação

O casamento provável P2 (valor e data, sem CNPJ) só casa saída de tarifa com título da
categoria "9.3 - Tarifas Bancárias" — que é como o Financeiro lança as tarifas, uma a uma. Na
prática, nada muda hoje; evita casar tarifa com título de outra natureza.
