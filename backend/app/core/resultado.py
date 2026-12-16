"""Balancete lido do gold: um papel só, `fato_contas_pagar` por `mes_dre`/`grupo_dre`, o mesmo do `dre_mensal`.

Spec: docs/superpowers/specs/2026-12-16-quatro-entregas-design.md (seção 2.2). Nenhuma conta de
negócio além de somar e agrupar. Tabela gold ausente devolve 12 meses zerados, sem saídas e com
`dbt_em`.
"""
from datetime import date, datetime
from typing import List, Literal, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.gold import dbt_em, existe

FUSO = ZoneInfo("America/Sao_Paulo")
TIPOS_DE_AJUSTE = ("desconsiderada", "outro_grupo", "mes_da_apuracao")


def hoje_sp() -> date:
    return datetime.now(FUSO).date()


def ano_corrente_sp() -> int:
    return hoje_sp().year


class GrupoDoBalancete(BaseModel):
    grupo: str
    valores: List[float]  # 12 meses


class AjusteDoBalancete(BaseModel):
    tipo: Literal["desconsiderada", "outro_grupo", "mes_da_apuracao"]
    contas: int
    valor: float


class Balancete(BaseModel):
    ano: int
    vendas: List[float]
    servicos: List[float]
    saidas: List[GrupoDoBalancete] = []
    parcelado_para_depois: float = 0
    ajustes: List[AjusteDoBalancete] = []
    dbt_em: Optional[datetime] = None


SQL_ENTRADAS = text("""
SELECT mes_numero, receita_vendas, receita_servicos FROM gold.dre_mensal WHERE ano = :ano
""")

SQL_SAIDAS = text("""
SELECT grupo_dre AS grupo, extract(month FROM mes_dre)::int AS mes, sum(valor) AS valor
FROM gold.fato_contas_pagar
WHERE NOT cancelada AND natureza <> 'desconsiderada' AND extract(year FROM mes_dre) = :ano
GROUP BY 1, 2
""")

SQL_PARCELADO = text("""
SELECT coalesce(sum(valor), 0) FROM gold.fato_contas_pagar
WHERE parcela_de_parcelamento AND NOT cancelada
  AND extract(year FROM data_emissao) = :ano AND extract(year FROM mes_dre) > :ano
""")

SQL_AJUSTES = text("""
SELECT
  count(*) FILTER (WHERE natureza = 'desconsiderada')                         AS d_contas,
  coalesce(sum(valor) FILTER (WHERE natureza = 'desconsiderada'), 0)          AS d_valor,
  count(*) FILTER (WHERE grupo_dre <> grupo_balancete)                        AS g_contas,
  coalesce(sum(valor) FILTER (WHERE grupo_dre <> grupo_balancete), 0)         AS g_valor,
  count(*) FILTER (WHERE NOT parcela_de_parcelamento
                   AND mes_dre <> date_trunc('month', data_emissao))          AS m_contas,
  coalesce(sum(valor) FILTER (WHERE NOT parcela_de_parcelamento
                   AND mes_dre <> date_trunc('month', data_emissao)), 0)      AS m_valor
FROM gold.fato_contas_pagar
WHERE NOT cancelada AND extract(year FROM mes_dre) = :ano
""")


def _ordem(grupo: str):
    return (grupo == "sem", int(grupo) if grupo.isdigit() else 10**9, grupo)


def balancete(db: Session, ano: int) -> Balancete:
    vendas, servicos = [0.0] * 12, [0.0] * 12
    saidas: dict = {}
    parcelado = 0.0
    aj = [(0, 0.0)] * 3
    if existe(db, "gold.dre_mensal"):
        for mes, v, s in db.execute(SQL_ENTRADAS, {"ano": ano}):
            vendas[mes - 1] = float(v or 0)
            servicos[mes - 1] = float(s or 0)
    if existe(db, "gold.fato_contas_pagar"):
        for grupo, mes, valor in db.execute(SQL_SAIDAS, {"ano": ano}):
            saidas.setdefault(grupo or "sem", [0.0] * 12)[mes - 1] += float(valor or 0)
        parcelado = float(db.execute(SQL_PARCELADO, {"ano": ano}).scalar() or 0)
        r = db.execute(SQL_AJUSTES, {"ano": ano}).one()
        aj = [(r.d_contas, float(r.d_valor)), (r.g_contas, float(r.g_valor)), (r.m_contas, float(r.m_valor))]
    return Balancete(
        ano=ano, vendas=vendas, servicos=servicos,
        saidas=[GrupoDoBalancete(grupo=g, valores=saidas[g]) for g in sorted(saidas, key=_ordem)],
        parcelado_para_depois=parcelado,
        ajustes=[AjusteDoBalancete(tipo=t, contas=c, valor=v) for t, (c, v) in zip(TIPOS_DE_AJUSTE, aj)],
        dbt_em=dbt_em(db),
    )
