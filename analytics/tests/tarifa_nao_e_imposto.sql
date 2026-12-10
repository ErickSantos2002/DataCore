-- Débito cuja descrição começa com TARIFA é tarifa, nunca imposto: a Pluggy rotula a tarifa de
-- manutenção de título vencido do Santander como "Tax on financial operations" (IOF).
-- A regra vale só para `lado = 'pagar'`: estorno de tarifa (entrada) não pode virar `tarifa`.
{{ config(severity = 'error') }}

select transacao_id, descricao, natureza, natureza_regra
from {{ ref('stg_movimentos_banco') }}
where (lado = 'pagar' and descricao ilike 'TARIFA %' and natureza <> 'tarifa')
   or (lado = 'receber' and natureza = 'tarifa')
