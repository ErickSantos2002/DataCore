# Entrega 5 — custos bancários, cartão, dívida e investimentos

Item 5 da série combinada em 07/12/2026 para o Gerenciamento Financeiro (só Erick e
Nicholson; o Midas lê as mesmas fontes). Segue a regra "Midas primeiro": **gold no dbt +
recado para o HS.OS**, sem tela e sem rota nova — a tela vem num plano de sistema depois.
Desenho delegado: as escolhas abaixo são **decisão do Claude**, a partir do levantamento no
banco em 10/12/2026.

## O que existe hoje (medido em 10/12)

- **Custo bancário** já está no extrato, mas espalhado: `natureza = tarifa` (Bank fees,
  Credit card fees R$ 10,9 mil, Interests charged R$ 1,0 mil, descrição `TARIFA %` desde
  hoje) e IOF real (`natureza = imposto`, regra IOF, R$ 6,4 mil em 12 meses).
- **Cartões:** 3 cartões vigentes (Santander, Bradesco Elo, Bradesco Amex) em
  `operacao.pluggy_contas` com limite, disponível e vencimento; ~420 compras em
  `pluggy_transacoes` (contas CREDIT, classe `externo`), R$ 20–65 mil/mês desde abr/2026.
  Há um cartão de um item abandonado (banco nulo): só vale item escolhido
  (`operacao.itens_escolhidos`).
- **Dívida**, em três fontes que não se cobrem:
  - Pluggy `/loans` (`operacao.pluggy_emprestimos`): Pronampe Santander quitado, cheque
    especial; o capital de giro do Itaú **não vem**.
  - Extrato: "PARCELA GIRO nn/57" (~R$ 33 mil por parcela, natureza `divida`) e consórcio.
  - Tiny: parcelamentos lançados em lote (regra de `fato_contas_pagar.mes_dre`: mesmo
    fornecedor + categoria + emissão, ≥ 2 contas, alguma vencendo > 60 dias) — inclui as
    ~181 parcelas do Itaú até 2030 (~R$ 3,1 mi) e os impostos renegociados (~R$ 500 mil).
- **Investimentos:** CDB Santander (~R$ 933 mil, 103% CDI, vence 2030) e fundo Itaú
  (~R$ 459 mil). `pluggy_investimentos` guarda só a última leitura — não há histórico.

## Entregas (gold)

**1. `gold.custo_bancario_mensal`** — mês × banco × `tipo_custo`
(`tarifa_conta`, `tarifa_cartao`, `juros`, `iof`) com `movimentos` e `valor`.
Fonte: `silver.stg_movimentos_banco` (saídas, contas escolhidas). `tarifa_cartao` =
categoria Credit card fees; `juros` = Interests charged; `iof` = natureza imposto com a
regra IOF; o resto de `tarifa` = `tarifa_conta`. Teste: a soma do modelo bate com a soma
das mesmas naturezas no silver.

**2. `gold.cartao_posicao`** (uma linha por cartão vigente: banco, nome mascarado como já
vem, limite, usado = limite − disponível, disponível, % usado, vencimento da fatura,
`lido_em`) e **`gold.cartao_gastos_mensal`** (mês × cartão × `categoria_pluggy`, com
`compras`, `valor`, e o estabelecimento de maior valor do grupo). Só itens escolhidos.
Compras = transações de conta CREDIT com classe `externo` e saída; estorno no cartão
(entrada) abate o mês.

**3. `gold.divida_posicao`** — uma linha por dívida, com `origem`
(`pluggy`, `tiny_parcelamento`, `extrato_giro`), `credor`, `descricao`, `saldo`,
`parcela_valor`, `parcelas_restantes`, `proximo_vencimento`, `ultimo_vencimento`,
`estimado` (bool) e `lido_em`/`referencia`.
- `pluggy`: empréstimo com `saldo_devedor > 0` e cheque especial usado (> 0).
- `tiny_parcelamento`: por lote da regra do `mes_dre`, só contas em aberto: saldo aberto,
  parcelas abertas, próximo e último vencimento.
- `extrato_giro`: a "PARCELA GIRO n/N" mais recente → `parcelas_restantes = N − n`,
  `saldo = restantes × valor da última parcela`, `estimado = true` (sem juros).
- **Sem total somado entre origens**: o mesmo empréstimo pode estar no Tiny e no extrato
  (as parcelas do Itaú no Tiny podem ser o próprio giro + seguro). O builder confere a
  sobreposição no dado real (valor e vencimento das parcelas do Itaú no Tiny × valor da
  PARCELA GIRO) e registra o achado no comentário do modelo e no recado; se for o mesmo
  contrato, marca a linha do extrato com `sobrepoe_tiny = true`.

**4. `gold.investimentos_posicao`** (atual: banco, tipo, subtipo, nome, emissor, saldo,
taxa, tipo de taxa, vencimento, data da posição; só saldo > 0 e itens escolhidos) e
**`gold.investimentos_diario`** (incremental, chave `investimento_id` + `data_posicao`,
grava a foto de cada build; o histórico começa no primeiro build em prod).

## Ajuste na conciliação (backend)

**5.** O casamento provável `P2` (valor e data, sem CNPJ) não considera saídas com natureza
`tarifa`: 193 tarifas tinham casamento provável espúrio com títulos. Muda em
`backend/app/core/conciliacao.py` / `conciliacao_sql.py`, com teste.

## Fora

- Tela e rotas (vêm no plano de sistema no fim da série).
- Juros embutidos no giro (o extrato só tem a parcela; o saldo é estimado sem juros).
- Separar seguro × empréstimo nas parcelas do Itaú (é lançamento do Financeiro no Tiny).
- Movimentos de investimento (`/investments/{id}/transactions`): a Pluggy entrega, mas o
  DataCore não grava; entra quando houver pedido.

## Publicação

dbt → `datacore-dbt` (os modelos novos nascem no build agendado); backend (5) →
`datacore-api`. Sem migration. Recado em `docs/para-o-hsos/2026-12-10-custos-cartao-divida-investimentos.md`.
