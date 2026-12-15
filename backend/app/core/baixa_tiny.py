"""Quais contas a receber podem ser baixadas sozinhas no Tiny.

Elegível = título a receber **aberto** com casamento **forte** a um movimento que ainda
está no universo do extrato, e que ainda não tem baixa `baixado` em `operacao.baixas_tiny`.
O SQL usa os mesmos pedaços de `conciliacao_sql` que o job e a API da conciliação.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.conciliacao_sql import (
    DE_ONDE_MOVIMENTOS, FILTRO_TITULOS_BASE, MOVIMENTO_EXTERNO, documentos_socios,
)
from app.core.config import settings
from app.core.inadimplencia import FRESCOR_DA_CONCILIACAO_DIAS


@dataclass(frozen=True)
class Elegivel:
    titulo_id: int
    id_tiny: str
    nome: Optional[str]
    documento: Optional[str]
    numero: Optional[str]
    vencimento: Optional[date]
    valor: Decimal
    historico: Optional[str]
    transacao_id: str
    data_movimento: date
    banco: str
    conta_chave: str
    criterio: str
    conta_destino: Optional[str]  # None = conta sem nome no mapa


TEXTO_DO_MODELO = "NOME DA CONTA NO TINY"


def mapa_de_contas() -> dict[str, str]:
    """{chave da conta bancária: nome da conta no Tiny}; JSON ausente ou inválido vira {}."""
    bruto = settings.TINY_CONTA_DESTINO_POR_CONTA
    if not bruto or not bruto.strip():
        return {}
    try:
        mapa = json.loads(bruto)
    except ValueError:
        return {}
    if not isinstance(mapa, dict):
        return {}
    # Texto do modelo não é conta: em 15/12/2026 a variável foi colada sem preencher e a
    # prévia ofereceu 73 títulos com contaDestino "NOME DA CONTA NO TINY". Conta sem nome
    # de verdade cai em "sem conta", que é o lado seguro.
    return {str(k): str(v).strip() for k, v in mapa.items()
            if v and str(v).strip() and TEXTO_DO_MODELO not in str(v).upper()}


_SQL = f"""
WITH tit AS (
    SELECT id, id_tiny, cliente_nome, cliente_cpf_cnpj, nro_documento, vencimento, valor,
           historico
      FROM tiny.contas_receber
     WHERE {FILTRO_TITULOS_BASE}
       AND lower(COALESCE(situacao, '')) = 'aberto'
)
SELECT tit.id AS titulo_id, tit.id_tiny::text AS id_tiny, tit.cliente_nome::text AS nome,
       tit.cliente_cpf_cnpj::text AS documento, tit.nro_documento::text AS numero,
       tit.vencimento, tit.valor, tit.historico::text AS historico,
       t.transacao_id, t.data AS data_movimento, e.banco::text AS banco,
       cb.chave AS conta_chave, cas.criterio
  {DE_ONDE_MOVIMENTOS}
  JOIN operacao.conciliacao_casamentos cas ON cas.transacao_id = t.transacao_id
  JOIN operacao.conciliacao_rodadas rod ON rod.id = cas.rodada_id
       AND rod.iniciada_em >= now() - make_interval(days => CAST(:frescor AS int))
  JOIN tit ON tit.id = cas.titulo_id
  JOIN operacao.contas_bancarias cb ON cb.conta_id = t.conta_id
 WHERE cas.lado = 'receber' AND cas.forca = 'forte'
   AND {MOVIMENTO_EXTERNO}
   -- o título ainda é o que foi casado (valor igual ao da rodada)
   AND tit.valor IS NOT NULL AND tit.valor = cas.valor_titulo
   AND NOT EXISTS (SELECT 1 FROM operacao.baixas_tiny b
                    WHERE b.titulo_id = tit.id AND b.resultado = 'baixado')
   {{filtro_ids}}
 ORDER BY tit.valor DESC, tit.id
"""


def elegiveis(db: Session, ids: Optional[Sequence[int]] = None) -> list[Elegivel]:
    """Todos os que cumprem a regra (inclusive sem conta de destino); com `ids`, só esses."""
    if ids is not None and not ids:
        return []
    filtro = "AND tit.id = ANY(:ids)" if ids is not None else ""
    params: dict = {"socios": documentos_socios(), "frescor": FRESCOR_DA_CONCILIACAO_DIAS}
    if ids is not None:
        params["ids"] = [int(i) for i in ids]
    linhas = db.execute(text(_SQL.format(filtro_ids=filtro)), params).mappings().all()
    mapa = mapa_de_contas()
    return [Elegivel(conta_destino=mapa.get(l["conta_chave"]), **l) for l in linhas]
