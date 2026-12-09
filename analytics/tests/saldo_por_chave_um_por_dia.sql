-- A foto de saldo usada pela `semana_pelo_banco` é uma só por (chave da conta, dia): na
-- reconexão do banco o mesmo dia pode ter foto do item velho e do novo, e vale a de
-- `lido_em` mais recente. Devolve linha (= falha) se sobrar duplicata depois do
-- `distinct on` — senão o saldo da semana contaria a conta duas vezes.
-- Spec 2026-12-09-reconexao-de-banco.
with fotos_por_chave as (

    select distinct on (cb.chave, f.dia) cb.chave, f.dia, f.disponivel
    from {{ source('operacao', 'pluggy_saldos_diarios') }} f
    join {{ source('operacao', 'contas_bancarias') }} cb on cb.conta_id = f.conta_id
    join (select distinct chave from {{ source('operacao', 'contas_bancarias') }}
           where vigente and tipo = 'BANK') v on v.chave = cb.chave
    order by cb.chave, f.dia, f.lido_em desc

)
select chave, dia, count(*) as fotos
from fotos_por_chave
group by chave, dia
having count(*) > 1
