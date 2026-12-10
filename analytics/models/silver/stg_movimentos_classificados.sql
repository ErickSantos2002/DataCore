{#
  `stg_movimentos_classificados` — cada movimento das contas correntes (itens escolhidos,
  fora transferência entre contas nossas) classificado numa linha do DRE, dizendo de onde
  veio a classificação. Uma linha por (movimento, linha do DRE): casamento forte com
  vários títulos se reparte pelo valor de cada título. É a regra do mês pelo banco
  (frente 3); o mês (`caixa_mensal_realizado`) e a semana (`semana_pelo_banco`) somam
  daqui. Specs: 2026-12-08-mes-pelo-banco-design.md, 2026-12-08-fila-e-semana-design.md
  ⚠️ A sugestão usa o histórico de 12 meses a partir de HOJE: a origem de um movimento
  antigo pode mudar entre builds. O valor não muda.
#}

{# Tabela, não view: o mês, a semana e os testes leem daqui, e a classificação (laterais
   do histórico) custa minutos se recalculada a cada leitura. #}
{{ config(materialized = 'table') }}

with

universo as (

    select
        t.transacao_id,
        t.data,
        date_trunc('month', t.data)::date                               as mes,
        t.classe,
        t.valor_caixa,
        case when t.valor_caixa > 0 then 'entrada' else 'saida' end     as lado,
        abs(t.valor_caixa)                                              as valor,
        e.banco
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c
      on c.conta_id = t.conta_id and c.tipo = 'BANK'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = t.item_id
    where t.classe <> 'interno' and t.valor_caixa <> 0

),

-- --------------------------------------------- classes que já dizem a linha
por_classe as (

    select
        mes, lado,
        case
            when classe = 'fatura_cartao'                    then 'cartao'
            when classe = 'socio' and lado = 'saida'         then 'dividendos'
            when classe = 'socio'                            then 'aporte_socio'
            when classe = 'aplicacao'                        then 'aplicacao_financeira'
        end                                                             as linha_dre,
        case
            when classe = 'fatura_cartao'                    then 'operacional'
            when classe = 'socio' and lado = 'saida'         then 'dividendo'
            when classe = 'socio'                            then 'aporte'
            when classe = 'aplicacao'                        then 'aplicacao'
        end                                                             as natureza_dre,
        'classe'                                                        as origem,
        transacao_id, valor
    from universo
    where classe <> 'externo'

),

-- --------------------------------------------- externo: 1. casado no Tiny
fortes as (

    select
        cc.transacao_id, cc.lado as lado_titulo, cc.titulo_id,
        greatest(coalesce(cc.valor_titulo, 0), 0)                      as peso,
        sum(greatest(coalesce(cc.valor_titulo, 0), 0)) over (partition by cc.transacao_id) as peso_total,
        count(*) over (partition by cc.transacao_id)                    as titulos
    from {{ source('operacao', 'conciliacao_casamentos') }} cc
    where cc.forca = 'forte'

),

pelo_tiny as (

    select
        u.mes, u.lado,
        case
            when f.lado_titulo = 'receber'                 then 'recebimento_de_clientes'
            when fp.natureza = 'desconsiderada'            then 'outras'
            else coalesce(fp.linha_dre, 'sem_categoria')
        end                                                             as linha_dre,
        -- a natureza vem da própria conta (inclui as linhas de exceção, p.ex.
        -- encargos_da_folha, que não estão no seed `categoria_dre`)
        case
            when f.lado_titulo = 'receber'                 then 'entrada_cliente'
            when fp.natureza = 'desconsiderada'            then 'outras'
            else coalesce(fp.natureza, 'operacional')
        end                                                             as natureza_dre,
        'tiny'                                                          as origem,
        u.transacao_id,
        -- repartido pelo valor de cada conta; sem valor, em partes iguais
        u.valor * case when f.peso_total > 0 then f.peso / f.peso_total
                       else 1.0 / f.titulos end                         as valor
    from universo u
    join fortes f on f.transacao_id = u.transacao_id
    left join {{ ref('fato_contas_pagar') }} fp
      on f.lado_titulo = 'pagar' and fp.sk_conta = f.titulo_id
    where u.classe = 'externo'

),

-- --------------------------------------------- externo: 2, 3 e 4 (sem casamento forte)
sem_forte as (

    select
        u.mes, u.lado, u.transacao_id, u.valor,
        m.natureza,
        h.contas_no_tiny_12m,
        cd.linha_dre                                                    as linha_sugerida,
        cd.natureza                                                     as natureza_sugerida
    from universo u
    join {{ ref('stg_movimentos_banco') }} m on m.transacao_id = u.transacao_id
    left join {{ ref('stg_contraparte_categoria') }} h
      on h.lado = m.lado
     and h.chave_doc = coalesce(m.contraparte_raiz, m.contraparte_documento)
    left join {{ ref('categoria_dre') }} cd
      on cd.categoria_codigo = h.categoria_codigo_sugerido
    where u.classe = 'externo'
      and not exists (select 1 from fortes f where f.transacao_id = u.transacao_id)

),

por_palpite as (

    select
        mes, lado, transacao_id, valor,
        case
            when lado = 'saida' and linha_sugerida is not null      then linha_sugerida
            when lado = 'entrada' and contas_no_tiny_12m > 0        then 'recebimento_de_clientes'
            when natureza = 'folha'                                 then 'pessoal'
            when natureza = 'imposto'                               then 'impostos'
            when natureza = 'divida'                                then 'amortizacao_de_divida'
            when natureza = 'tarifa'                                then 'tarifas_bancarias'
            when natureza = 'cartao'                                then 'cartao'
            when natureza = 'importacao'                            then 'importacao'
            when natureza = 'cobranca_boleto'                       then 'recebimento_de_clientes'
            when natureza = 'rendimento'                            then 'rendimento'
            when natureza = 'estorno'                               then 'estorno'
            else 'sem_classificacao'
        end                                                             as linha_dre,
        case
            when lado = 'saida' and linha_sugerida is not null      then 'categoria_sugerida'
            when lado = 'entrada' and contas_no_tiny_12m > 0        then 'categoria_sugerida'
            when natureza in ('folha', 'imposto', 'divida', 'tarifa', 'cartao', 'importacao',
                              'cobranca_boleto', 'rendimento', 'estorno') then 'natureza'
            else 'sem_classificacao'
        end                                                             as origem,
        case
            when lado = 'saida' and linha_sugerida is not null      then natureza_sugerida
            when lado = 'entrada' and contas_no_tiny_12m > 0        then 'entrada_cliente'
            when natureza = 'folha'                                 then 'operacional'
            when natureza = 'imposto'                               then 'imposto'
            when natureza = 'divida'                                then 'divida'
            when natureza = 'tarifa'                                then 'financeiro'
            when natureza = 'cartao'                                then 'operacional'
            when natureza = 'importacao'                            then 'importacao'
            when natureza = 'cobranca_boleto'                       then 'entrada_cliente'
            when natureza in ('rendimento', 'estorno')              then natureza
            else 'sem_classificacao'
        end                                                             as natureza_dre
    from sem_forte

),

tudo as (

    select mes, lado, linha_dre, natureza_dre, origem, transacao_id, valor from por_classe
    union all
    select mes, lado, linha_dre, natureza_dre, origem, transacao_id, valor from pelo_tiny
    union all
    select mes, lado, linha_dre, natureza_dre, origem, transacao_id, valor from por_palpite

)

select
    t.transacao_id,
    u.data,
    t.mes,
    date_trunc('week', u.data)::date                                    as semana,
    u.banco,
    t.lado,
    t.linha_dre,
    t.natureza_dre,
    t.origem,
    t.valor
from tudo t
join universo u on u.transacao_id = t.transacao_id
