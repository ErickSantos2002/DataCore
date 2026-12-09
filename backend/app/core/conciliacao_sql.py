"""Pedaços de SQL do universo da conciliação, compartilhados por job e API.

O job `app.jobs.conciliar_bancos`, a API `financeiro_conciliacao` e a base bancária
`financeiro_bancos` importam daqui, para listar exatamente o mesmo universo. Este módulo
não importa nada de `app.api` nem de `app.jobs` (senão volta o import circular).
"""
from __future__ import annotations

from app.core import bancos
from app.core.config import settings

DESCONHECIDO = "Banco desconhecido"
FOLGA_DIAS = 60

# Um item por banco: o mais recente entre os não removidos e com pelo menos uma conta
# (item sem conta, p.ex. com erro de login, não substitui o que tem dados). A regra mora
# na view da migration 020, lida também pelo dbt (`gold.caixa_saldo_inicial`).
_ITENS_ESCOLHIDOS = "SELECT * FROM operacao.itens_escolhidos"

# Movimentos: contas BANK dos itens escolhidos (um item por banco); `e.banco` é o banco.
DE_ONDE_MOVIMENTOS = f"""
      FROM operacao.pluggy_transacoes t
      JOIN operacao.pluggy_contas c ON c.conta_id = t.conta_id AND c.tipo = 'BANK'
      JOIN ({_ITENS_ESCOLHIDOS}) e ON e.item_id = t.item_id
"""
MOVIMENTO_EXTERNO = "t.classe = 'externo' AND t.valor_caixa <> 0"

# Títulos (colunas sem alias): fora os excluídos, os cancelados e os de sócio.
# Parâmetro: :socios (documentos em dígitos).
FILTRO_TITULOS_BASE = """
           excluida_na_origem_em IS NULL
       AND COALESCE(lower(situacao), '') <> 'cancelada'
       AND (cliente_cpf_cnpj IS NULL
            OR regexp_replace(cliente_cpf_cnpj, '\\D', '', 'g') <> ALL(:socios))
"""
# Janela do casamento: títulos liquidados/vencidos antes do extrato não concorrem.
# Parâmetros: :inicio, :folga.
FILTRO_JANELA = "COALESCE(liquidacao, vencimento) >= CAST(:inicio AS date) - :folga"

# Natureza do movimento `t`, a mesma do dbt (`stg_movimentos_banco`): o primeiro padrão do
# seed `silver.natureza_movimento` (por `ordem`) do lado do movimento que bate por ILIKE.
# A regra de IOF vira natureza `iof`: no seed é `imposto`, mas IOF não tem título de
# imposto no Tiny e não pode entrar no P3. Sem a tabela a consulta falha — de propósito:
# a rodada não regrava tudo como "sem natureza" em silêncio.
REGRA_IOF = "categoria Pluggy IOF"

# Contraparte normalizada como a macro `normalizar_texto` do dbt — a origem é
# `analytics/macros/normalizar_texto.sql`; mudou lá, mudar aqui. Invisíveis somem, espaços
# especiais viram espaço, minúsculas, sem acento, espaço colapsado, pontas aparadas.
_CONTRAPARTE_NORMALIZADA = r"""
    nullif(btrim(regexp_replace(
        translate(
            lower(translate(translate(t.contraparte_nome::text,
                chr(173) || chr(8203) || chr(8204) || chr(8205) || chr(65279), ''),
                chr(160) || chr(9) || chr(8239) || chr(12288), '    ')),
            'áàâãäéèêëíìîïóòôõöúùûüçñ',
            'aaaaaeeeeiiiiooooouuuucn'),
        '\s+', ' ', 'g')), '')
"""

NATUREZA_DO_MOVIMENTO = f"""
      LEFT JOIN LATERAL (
            SELECT CASE WHEN n.regra = '{REGRA_IOF}' THEN 'iof' ELSE n.natureza END AS natureza
              FROM silver.natureza_movimento n
             WHERE n.lado = CASE WHEN t.valor_caixa < 0 THEN 'pagar' ELSE 'receber' END
               AND CASE n.campo
                     WHEN 'categoria'   THEN t.categoria
                     WHEN 'descricao'   THEN t.descricao
                     WHEN 'contraparte' THEN {_CONTRAPARTE_NORMALIZADA}
                   END ILIKE n.padrao
             ORDER BY n.ordem
             LIMIT 1
      ) nat ON true
"""


def documentos_socios() -> list[str]:
    return [bancos.so_digitos(d) for d in bancos.lista_da_config(settings.SOCIOS_DOCUMENTOS)]
