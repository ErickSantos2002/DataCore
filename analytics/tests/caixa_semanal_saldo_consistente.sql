{#
  O caixa com saldo real (spec 2026-12-08-caixa-com-saldo-real) fecha consigo mesmo:
  - a projeção começa no `inicio_projecao` do saldo inicial;
  - saldo projetado nulo ⇔ saldo inicial nulo;
  - o já resolvido no banco nunca é negativo;
  - `semana_abaixo_do_piso`, quando existe, é uma semana do horizonte (0 a 12).
#}

{{ config(severity = 'error') }}

select c.semana, c.data_referencia, si.inicio_projecao, c.saldo_inicial, c.saldo_projetado,
       c.entrada_ja_recebida_no_banco, c.saida_ja_paga_no_banco, c.semana_abaixo_do_piso
from {{ ref('caixa_semanal') }} c
cross join {{ ref('caixa_saldo_inicial') }} si
where c.data_referencia <> si.inicio_projecao
   or (c.saldo_projetado is null) <> (c.saldo_inicial is null)
   or c.entrada_ja_recebida_no_banco < 0
   or c.saida_ja_paga_no_banco < 0
   or c.semana_abaixo_do_piso not between 0 and 12
