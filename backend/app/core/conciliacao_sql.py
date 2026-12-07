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
# (item sem conta, p.ex. com erro de login, não substitui o que tem dados).
_ITENS_ESCOLHIDOS = f"""
    SELECT DISTINCT ON (COALESCE(banco, '{DESCONHECIDO}'))
           item_id, COALESCE(banco, '{DESCONHECIDO}') AS banco, status, erro,
           atualizado_na_pluggy, consentimento_expira
      FROM operacao.pluggy_itens
     WHERE removido_em IS NULL
       AND EXISTS (SELECT 1 FROM operacao.pluggy_contas pc WHERE pc.item_id = pluggy_itens.item_id)
     ORDER BY COALESCE(banco, '{DESCONHECIDO}'), atualizado_na_pluggy DESC NULLS LAST, criado_em DESC
"""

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


def documentos_socios() -> list[str]:
    return [bancos.so_digitos(d) for d in bancos.lista_da_config(settings.SOCIOS_DOCUMENTOS)]
