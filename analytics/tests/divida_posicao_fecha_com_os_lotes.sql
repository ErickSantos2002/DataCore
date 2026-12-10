-- A posição da dívida fecha com as fontes:
--   1. cada lote de parcelamento do Tiny (`parcela_de_parcelamento` do `fato_contas_pagar`)
--      com conta em aberto vira UMA linha `tiny_parcelamento`, com saldo = soma do saldo
--      aberto do lote e parcelas = contas abertas; lote todo pago não aparece;
--   2. `extrato_giro` nunca tem parcelas restantes negativas e o saldo é restantes × parcela;
--   3. `pluggy` só traz saldo positivo.
{{ config(severity = 'error') }}

with lotes as (
    select
        'tiny|' || s.fornecedor_nome_normalizado || '|' || f.categoria_codigo
            || '|' || f.data_emissao                                   as divida_id,
        sum(f.saldo)                                                    as saldo,
        count(*)                                                        as parcelas
    from {{ ref('fato_contas_pagar') }} f
    join {{ ref('stg_contas_pagar') }} s on s.id = f.sk_conta
    where f.parcela_de_parcelamento and f.em_aberto
    group by 1
),
modelo as (
    select divida_id, saldo, parcelas_restantes as parcelas
    from {{ ref('divida_posicao') }}
    where origem = 'tiny_parcelamento'
)
select coalesce(l.divida_id, m.divida_id) as divida_id,
       'tiny: saldo/parcelas do lote'      as problema,
       l.saldo as esperado, m.saldo as obtido
from lotes l
full join modelo m on m.divida_id = l.divida_id
where l.divida_id is null or m.divida_id is null
   or abs(l.saldo - m.saldo) > 0.01 or l.parcelas <> m.parcelas
union all
select divida_id, 'giro: restantes negativas ou saldo fora de restantes x parcela',
       parcelas_restantes * parcela_valor, saldo
from {{ ref('divida_posicao') }}
where origem = 'extrato_giro'
  and (parcelas_restantes < 0
       or abs(saldo - parcelas_restantes * parcela_valor) > 0.01
       or not estimado)
union all
select divida_id, 'pluggy: saldo não positivo', null, saldo
from {{ ref('divida_posicao') }}
where origem = 'pluggy' and not (saldo > 0)
