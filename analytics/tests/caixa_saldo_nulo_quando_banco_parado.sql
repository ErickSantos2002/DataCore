-- O saldo inicial do caixa nunca é um total parcial: se algum banco escolhido está parado
-- há mais de 3 dias (ou sem saldo lido), ou a conciliação sem rodada há mais de 3 dias, `saldo_inicial` tem que ser nulo, com motivo.
-- Devolve linha (= falha) quando a regra quebra. Spec 2026-12-08-caixa-com-saldo-real.
with parado as (
    select 1
    from {{ source('operacao', 'itens_escolhidos') }} e
    where e.atualizado_na_pluggy is null
       or e.atualizado_na_pluggy < now() - interval '3 days'
)
select s.*
from {{ ref('caixa_saldo_inicial') }} s
where (exists (select 1 from parado) and s.saldo_inicial is not null)
   -- conciliação parada: o saldo contaria duas vezes o que já está no banco
   or (s.saldo_inicial is not null and coalesce(
         (select max(iniciada_em) from {{ source('operacao', 'conciliacao_rodadas') }})
           < now() - interval '3 days', true))
   or (s.saldo_inicial is null and s.saldo_motivo is null)
   or s.inicio_projecao not between current_date and current_date + 1
