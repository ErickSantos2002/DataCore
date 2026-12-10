{#
  `custo_bancario_mensal` — o que os bancos cobraram, por mês, banco e tipo de custo: tarifa
  de conta, tarifa de cartão, juros e IOF (da conta e do cartão). Para o Midas responder
  "quanto o banco nos custou".
  Entrega 5 do Open Finance; spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  ## Lado BANK (conta corrente)

  - Fonte: `stg_movimentos_banco` (contas BANK dos itens escolhidos, só movimentos externos),
    lado `pagar`. Entra o que a natureza classificou como `tarifa` e o IOF — natureza
    `imposto` pela regra `categoria Pluggy IOF` (a mesma de `REGRA_IOF` em
    `app/core/conciliacao_sql.py`).
  - `tipo_custo` vem da regra que classificou o movimento: `iof` = só a regra
    `categoria Pluggy IOF`; senão, pela categoria Pluggy, `juros` = `Interests charged`; as
    demais tarifas = `tarifa_conta`.
  - ⚠️ Débito BANK de categoria Pluggy `Credit card fees` NÃO entra em tipo nenhum: no dado
    real (10/12/2026, ~R$ 10,9 mil) é pagamento da fatura do cartão ("PROVISAO GASTO CART
    CRED", "GASTOS CARTAO DE CREDITO", "CARTAO CREDITO ANUIDADE"), não tarifa. O que há de
    tarifa ali dentro já está nas transações do cartão — o lado CREDIT abaixo e
    `cartao_gastos_mensal`. Contar o débito da conta somaria a fatura inteira como custo.
  - Débitos de descrição `TARIFA ...` que a Pluggy rotula como IOF NÃO são `iof`: a regra 15
    do seed os decide como tarifa bancária de fato (vence a da categoria), e entram em
    `tarifa_conta` (ou `juros`, pela categoria).

  ## Lado CREDIT (cartão)

  - Fonte: as mesmas transações de `cartao_gastos_mensal` — contas `CREDIT` de item escolhido,
    `classe = 'externo'` —, só as saídas (`valor_caixa < 0`): categoria Pluggy
    `Credit card fees` = `tarifa_cartao`; `Tax on financial operations` = `iof_cartao`.
    Estorno não abate (o custo é o cobrado). `banco` vem do item escolhido.
  - ⚠️ `cartao_gastos_mensal` também mostra essas tarifas e esse IOF, como categorias de
    gasto do cartão. São visões diferentes do mesmo dinheiro: não somar uma com a outra.

  `valor` é o custo, sempre positivo. Uma linha por (mes, banco, tipo_custo).
#}

with

conta as (

    select
        date_trunc('month', data)::date                                 as mes,
        banco,
        case
            when natureza_regra = 'categoria Pluggy IOF'  then 'iof'
            when categoria_pluggy = 'Interests charged'    then 'juros'
            else 'tarifa_conta'
        end                                                             as tipo_custo,
        valor
    from {{ ref('stg_movimentos_banco') }}
    where lado = 'pagar'
      and categoria_pluggy is distinct from 'Credit card fees'
      and (natureza = 'tarifa'
           or (natureza = 'imposto' and natureza_regra = 'categoria Pluggy IOF'))

),

cartao as (

    select
        date_trunc('month', t.data)::date                               as mes,
        e.banco,
        case t.categoria
            when 'Credit card fees'             then 'tarifa_cartao'
            when 'Tax on financial operations'  then 'iof_cartao'
        end                                                             as tipo_custo,
        -t.valor_caixa                                                  as valor
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c
      on c.conta_id = t.conta_id and c.tipo = 'CREDIT'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = c.item_id
    where t.classe = 'externo'
      and t.valor_caixa < 0
      and t.categoria in ('Credit card fees', 'Tax on financial operations')

),

custos as (

    select * from conta
    union all
    select * from cartao

)

select
    mes,
    banco,
    tipo_custo,
    count(*)                                                            as movimentos,
    round(sum(valor), 2)                                                as valor
from custos
group by 1, 2, 3
