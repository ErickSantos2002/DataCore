{#
  Regra de negócio (6.1): nenhuma emissão ou liquidação passa de hoje + 30 dias.

  Parceira de `regra_datas_nao_sao_futuras` (que só avisa). Data um pouco à frente é
  lançamento adiantado e acontece; data a mais de 30 dias é erro de digitação de ano
  (2062 em vez de 2026) e envenena a série temporal. Só esta trava o build.

  Vencimento futuro é NORMAL e não entra aqui.
#}

{{ config(severity = 'error') }}


select 'nota' as origem, id::text as chave, 'data_emissao' as coluna, data_emissao as data
from {{ ref('stg_notas_fiscais') }} where data_emissao > {{ hoje_sp() }} + 30

union all
select 'conta', id::text, 'data_emissao', data_emissao
from {{ ref('stg_contas_receber') }} where data_emissao > {{ hoje_sp() }} + 30

union all
select 'conta', id::text, 'liquidacao', liquidacao
from {{ ref('stg_contas_receber') }} where liquidacao > {{ hoje_sp() }} + 30

union all
select 'nfse', id::text, 'data_emissao', data_emissao
from {{ ref('stg_servicos') }} where data_emissao > {{ hoje_sp() }} + 30
