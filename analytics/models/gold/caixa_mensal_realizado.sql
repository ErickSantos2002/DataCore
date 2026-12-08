{#
  `caixa_mensal_realizado` — o mês pelo BANCO (regime de caixa): o que entrou e saiu das
  contas correntes, classificado nas linhas do DRE, dizendo de onde veio cada
  classificação. O total do mês fecha exato com o extrato. Para o Midas comparar com o
  DRE (`caixa_x_competencia_mensal`). Frente 3 do Open Finance; spec
  docs/superpowers/specs/2026-12-08-mes-pelo-banco-design.md

  Universo: contas BANK dos itens escolhidos, todas as classes menos `interno` (entre
  contas nossas, soma zero). `fatura_cartao` → cartao; `socio` → dividendos (saída) ou
  aporte_socio (entrada); `aplicacao` → aplicacao_financeira (fora do resultado).

  `externo`, por `origem`, a primeira que servir:
  1. `tiny` — casamento forte: a linha do DRE da conta (a pagar) ou recebimento de
     clientes (a receber). Casado com várias contas: repartido pelo valor de cada uma.
  2. `categoria_sugerida` — a categoria que a contraparte mais usa no Tiny
     (`stg_contraparte_categoria`) → seed `categoria_dre`. No a receber, ter conta a
     receber = recebimento de clientes.
  3. `natureza` — o palpite do movimento (seed `natureza_movimento`).
  4. `sem_classificacao`.

  `mes_completo`: o mês acabou (fuso de São Paulo), todo banco já tinha movimento num mês
  anterior (o primeiro mês de cada banco é parcial) e todo banco atualizou na Pluggy depois
  do fim do mês. Conservador de propósito.
  `natureza_dre`: a natureza da linha (operacional, imposto, financeiro, divida,
  importacao, investimento, dividendo, aporte, aplicacao, entrada_cliente, rendimento,
  estorno, outras, sem_classificacao), carregada da origem — é por ela que o comparativo
  separa os baldes.
  ⚠️ A sugestão usa o histórico de 12 meses a partir de HOJE: o mix de origem de um mês
  antigo pode mudar entre builds. O total não muda.
#}

with

universo as (

    select
        t.transacao_id,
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
        coalesce(cc.valor_titulo, 0)                                    as peso,
        sum(coalesce(cc.valor_titulo, 0)) over (partition by cc.transacao_id) as peso_total,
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

),

-- --------------------------------------------- mês completo
inicio_por_banco as (

    select banco, min(mes) as primeiro_mes from universo group by 1

),

bancos_escolhidos as (

    select e.banco, i.primeiro_mes, e.atualizado_na_pluggy
    from {{ source('operacao', 'itens_escolhidos') }} e
    left join inicio_por_banco i on i.banco = e.banco

)

select
    t.mes,
    t.lado,
    t.linha_dre,
    t.natureza_dre,
    t.origem,
    count(distinct t.transacao_id)                                      as movimentos,
    round(sum(t.valor), 2)                                              as valor,
    -- o mês acabou (no fuso de São Paulo), todo banco tem extrato desde antes dele e todo
    -- banco atualizou na Pluggy depois do fim dele (banco parado não fecha o mês)
    t.mes < date_trunc('month', (now() at time zone 'America/Sao_Paulo'))::date
      and not exists (select 1 from bancos_escolhidos b
                       where b.primeiro_mes is null or b.primeiro_mes >= t.mes
                          or b.atualizado_na_pluggy is null
                          or (b.atualizado_na_pluggy at time zone 'America/Sao_Paulo')::date
                             < (t.mes + interval '1 month')::date)
                                                                        as mes_completo
from tudo t
group by t.mes, t.lado, t.linha_dre, t.natureza_dre, t.origem
