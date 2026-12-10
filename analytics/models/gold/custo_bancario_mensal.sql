{#
  `custo_bancario_mensal` — o que os bancos cobraram, por mês, banco e tipo de custo: tarifa
  de conta, tarifa de cartão, juros e IOF. Para o Midas responder "quanto o banco nos custou".
  Entrega 5 do Open Finance; spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  - Fonte: `stg_movimentos_banco` (contas BANK dos itens escolhidos, só movimentos externos),
    lado `pagar`. Entra o que a natureza classificou como `tarifa` e o IOF — natureza
    `imposto` pela regra `categoria Pluggy IOF` (a mesma de `REGRA_IOF` em
    `app/core/conciliacao_sql.py`).
  - `tipo_custo` pela categoria Pluggy: `iof` = `Tax on financial operations`; `tarifa_cartao`
    = `Credit card fees`; `juros` = `Interests charged`; demais tarifas = `tarifa_conta`.
    O IOF vem por dois caminhos: a regra do IOF (natureza `imposto`) e os débitos de
    descrição `TARIFA ...` (regra 15 do seed, que vence a da categoria) que a Pluggy
    rotula como IOF — estes são a maior parte do IOF e a natureza deles é `tarifa`.
  - `valor` é o custo, sempre positivo. Uma linha por (mes, banco, tipo_custo).
#}

select
    date_trunc('month', data)::date                                     as mes,
    banco,
    case
        when categoria_pluggy = 'Tax on financial operations' then 'iof'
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
