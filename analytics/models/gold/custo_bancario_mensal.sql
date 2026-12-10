{#
  `custo_bancario_mensal` — o que os bancos cobraram, por mês, banco e tipo de custo: tarifa
  de conta, tarifa de cartão, juros e IOF. Para o Midas responder "quanto o banco nos custou".
  Entrega 5 do Open Finance; spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  - Fonte: `stg_movimentos_banco` (contas BANK dos itens escolhidos, só movimentos externos),
    lado `pagar`. Entra o que a natureza classificou como `tarifa` e o IOF — natureza
    `imposto` pela regra `categoria Pluggy IOF` (a mesma de `REGRA_IOF` em
    `app/core/conciliacao_sql.py`).
  - `tipo_custo` vem da regra que classificou o movimento: `iof` = só a regra
    `categoria Pluggy IOF`; senão, pela categoria Pluggy, `tarifa_cartao` = `Credit card fees`
    e `juros` = `Interests charged`; as demais tarifas = `tarifa_conta`.
  - Débitos de descrição `TARIFA ...` que a Pluggy rotula como IOF NÃO são `iof`: a regra 15
    do seed os decide como tarifa bancária de fato (vence a da categoria), e entram em
    `tarifa_conta` (ou `tarifa_cartao`/`juros`, pela categoria).
  - `valor` é o custo, sempre positivo. Uma linha por (mes, banco, tipo_custo).
#}

select
    date_trunc('month', data)::date                                     as mes,
    banco,
    case
        when natureza_regra = 'categoria Pluggy IOF'  then 'iof'
        when categoria_pluggy = 'Credit card fees'     then 'tarifa_cartao'
        when categoria_pluggy = 'Interests charged'    then 'juros'
        else 'tarifa_conta'
    end                                                                 as tipo_custo,
    count(*)                                                            as movimentos,
    round(sum(valor), 2)                                                as valor
from {{ ref('stg_movimentos_banco') }}
where lado = 'pagar'
  and (natureza = 'tarifa'
       or (natureza = 'imposto' and natureza_regra = 'categoria Pluggy IOF'))
group by 1, 2, 3
