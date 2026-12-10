{#
  `cartao_gastos_mensal` — quanto se gastou no cartão, por mês, cartão e categoria Pluggy.
  Para o Midas responder "onde o cartão está indo". Entrega 5 do Open Finance;
  spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  - Fonte: transações de contas `CREDIT` de item escolhido, `classe = 'externo'`. O pagamento
    da fatura (`fatura_cartao`) fica fora: não é gasto.
  - Em conta CREDIT a compra tem `valor_caixa` negativo e o estorno, positivo.
  - `compras` = nº de compras (saídas); `valor` = valor líquido (compras − estornos); pode ficar negativo no raro mês em que um estorno, por exemplo de compra do mês anterior, supera o gasto da categoria que o recebe; categoria nula vira `sem_categoria`.
  - Estorno abate o gasto, não vira gasto negativo isolado: se a categoria do estorno tem compra
    no mesmo (mês, conta), abate ela; se não tem, abate a categoria de maior gasto da conta no
    mês; só fica numa linha própria (`compras = 0`) se a conta não teve compra nenhuma no mês.
  - `maior_estabelecimento` = contraparte (ou descrição) da maior compra do grupo.
  - As categorias `Credit card fees` e `Tax on financial operations` (tarifa e IOF do cartão)
    também entram em `custo_bancario_mensal` (`tarifa_cartao`, `iof_cartao`): visões
    diferentes do mesmo dinheiro, não somar uma com a outra.
  - Uma linha por (mes, conta_id, categoria_pluggy).
#}

with

base as (

    select
        date_trunc('month', t.data)::date                               as mes,
        c.conta_id,
        c.banco,
        c.nome                                                          as cartao,
        coalesce(t.categoria, 'sem_categoria')                          as categoria,
        t.valor_caixa,
        coalesce(nullif(t.contraparte_nome, ''), t.descricao)           as estabelecimento
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c
      on c.conta_id = t.conta_id and c.tipo = 'CREDIT'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = c.item_id
    where t.classe = 'externo' and t.valor_caixa <> 0

),

gasto_categoria as (

    select mes, conta_id, categoria, -sum(valor_caixa) as gasto
    from base
    where valor_caixa < 0
    group by 1, 2, 3

),

maior_categoria as (

    select distinct on (mes, conta_id) mes, conta_id, categoria
    from gasto_categoria
    order by mes, conta_id, gasto desc, categoria

)

select
    b.mes,
    b.conta_id,
    b.banco,
    b.cartao,
    case when b.valor_caixa > 0 and g.categoria is null and m.categoria is not null
         then m.categoria else b.categoria end                          as categoria_pluggy,
    count(*) filter (where b.valor_caixa < 0)                           as compras,
    round(-sum(b.valor_caixa), 2)                                       as valor,
    (array_agg(b.estabelecimento order by b.valor_caixa asc)
        filter (where b.valor_caixa < 0))[1]                            as maior_estabelecimento
from base b
left join gasto_categoria g
  on g.mes = b.mes and g.conta_id = b.conta_id and g.categoria = b.categoria
left join maior_categoria m on m.mes = b.mes and m.conta_id = b.conta_id
group by 1, 2, 3, 4, 5
