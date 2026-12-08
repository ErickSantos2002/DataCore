-- O `banco_sem_tiny` nunca traz movimento com casamento forte na conciliação (esse já tem
-- conta no Tiny). Provável pode — vem com o título provável ao lado.
{{ config(severity = 'error') }}

select b.transacao_id
from {{ ref('banco_sem_tiny') }} b
join {{ source('operacao', 'conciliacao_casamentos') }} c
  on c.transacao_id = b.transacao_id and c.forca = 'forte'
