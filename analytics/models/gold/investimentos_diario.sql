{#
  `investimentos_diario` — foto do saldo de cada investimento por data de posição, para o
  Midas contar a evolução. O histórico começa no primeiro build em prod: a Pluggy só entrega
  a posição atual.
  Entrega 5 do Open Finance; spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  - Incremental, `merge` na chave (`investimento_id`, `data_posicao`): rodar o build de novo
    no mesmo dia regrava a mesma linha, não duplica.
  - Parte de `investimentos_posicao` (saldo > 0, última leitura, item escolhido).
  - `data_posicao` = a data da Pluggy; se vier nula, a data da leitura (`lido_em::date`).
  - Um dia sem build não tem linha: não se inventa saldo.
#}

{{ config(
    materialized = 'incremental',
    unique_key = ['investimento_id', 'data_posicao'],
    incremental_strategy = 'merge'
) }}

select
    investimento_id,
    coalesce(data_posicao, lido_em::date) as data_posicao,
    banco,
    tipo,
    subtipo,
    nome,
    emissor,
    saldo,
    taxa,
    tipo_taxa,
    vencimento,
    lido_em
from {{ ref('investimentos_posicao') }}
