-- A razão dos alertas é escrita em português: "9,0×", nunca "9.0×".
{{ config(severity = 'error') }}

select alerta_id, tipo, explicacao
from {{ ref('saidas_fora_do_padrao') }}
where explicacao ~ '\d\.\d×'
