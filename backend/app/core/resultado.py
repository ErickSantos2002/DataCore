"""Balancete e Resultado lidos do gold: um papel só, `fato_contas_pagar` por `mes_dre`/`grupo_dre`, o mesmo do `dre_mensal`.

Spec: docs/superpowers/specs/2026-12-16-quatro-entregas-design.md (seções 2.2 e 4). Nenhuma conta de
negócio além de somar e agrupar. Tabela gold ausente devolve 12 meses zerados, sem saídas e com
`dbt_em`.
"""
from datetime import date, datetime, timedelta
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
WHERE parcela_de_parcelamento AND NOT cancelada AND natureza <> 'desconsiderada'
  AND extract(year FROM data_emissao) = :ano AND extract(year FROM mes_dre) > :ano
""")

SQL_AJUSTES = text("""
SELECT
  count(*) FILTER (WHERE natureza = 'desconsiderada')                         AS d_contas,
  coalesce(sum(valor) FILTER (WHERE natureza = 'desconsiderada'), 0)          AS d_valor,
  count(*) FILTER (WHERE natureza <> 'desconsiderada'
                   AND grupo_dre <> grupo_balancete)                          AS g_contas,
  coalesce(sum(valor) FILTER (WHERE natureza <> 'desconsiderada'
                   AND grupo_dre <> grupo_balancete), 0)                      AS g_valor,
  count(*) FILTER (WHERE natureza <> 'desconsiderada' AND grupo_dre = grupo_balancete
                   AND NOT parcela_de_parcelamento
                   AND mes_dre <> date_trunc('month', data_emissao))          AS m_contas,
  coalesce(sum(valor) FILTER (WHERE natureza <> 'desconsiderada' AND grupo_dre = grupo_balancete
                   AND NOT parcela_de_parcelamento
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


# --- Resultado (spec 4): o DRE mês a mês e a margem por linha ----------------------------------------
#
# ATENÇÃO: o `estado` do mês e as `ressalvas` repetem as regras da skill `resultado-mensal` do HS.OS
# (`backend/skills/resultado-mensal/SKILL.md`, consulta 1), que o Midas usa. As duas mudam juntas: quem
# altera uma confere a outra.

COLUNAS_DO_RESULTADO = (
    "receita_vendas", "receita_servicos", "receita_bruta", "impostos_sobre_venda", "receita_liquida",
    "cmv", "lucro_bruto", "despesa_grupo_1_equipe", "despesa_grupo_2_sede",
    "despesa_grupo_3_servicos_de_apoio", "despesa_grupo_4_gerais", "despesa_grupo_5_diretoria",
    "despesa_grupo_6_materiais", "despesa_grupo_9_cartoes", "despesa_grupo_10_outros",
    "despesa_sem_categoria", "despesa_operacional", "resultado_operacional", "despesa_financeira",
    "impostos_sobre_lucro", "resultado", "amortizacao_de_divida", "resultado_apos_divida",
    "importacao", "dividendos", "investimento",
)
SOMAS_DO_ANO = (
    "receita_bruta", "impostos_sobre_venda", "receita_liquida", "cmv", "lucro_bruto", "despesa_operacional",
    "resultado_operacional", "despesa_financeira", "impostos_sobre_lucro", "resultado",
    "amortizacao_de_divida", "resultado_apos_divida", "importacao", "dividendos", "investimento",
)
Estado = Literal["futuro", "em_curso", "provisorio", "fechado", "medido"]


class MesDoResultado(BaseModel):
    mes: date
    mes_numero: int
    receita_vendas: float = 0
    receita_servicos: float = 0
    receita_bruta: float = 0
    impostos_sobre_venda: float = 0
    receita_liquida: float = 0
    cmv: float = 0
    lucro_bruto: float = 0
    despesa_grupo_1_equipe: float = 0
    despesa_grupo_2_sede: float = 0
    despesa_grupo_3_servicos_de_apoio: float = 0
    despesa_grupo_4_gerais: float = 0
    despesa_grupo_5_diretoria: float = 0
    despesa_grupo_6_materiais: float = 0
    despesa_grupo_9_cartoes: float = 0
    despesa_grupo_10_outros: float = 0
    despesa_sem_categoria: float = 0
    despesa_operacional: float = 0
    resultado_operacional: float = 0
    despesa_financeira: float = 0
    impostos_sobre_lucro: float = 0
    resultado: float = 0
    amortizacao_de_divida: float = 0
    resultado_apos_divida: float = 0
    importacao: float = 0
    dividendos: float = 0
    investimento: float = 0
    estado: Estado
    margem_bruta_pct: Optional[float] = None
    margem_pct: Optional[float] = None
    ressalvas: List[str] = []


class AnoDoResultado(BaseModel):
    receita_bruta: float = 0
    impostos_sobre_venda: float = 0
    receita_liquida: float = 0
    cmv: float = 0
    lucro_bruto: float = 0
    despesa_operacional: float = 0
    resultado_operacional: float = 0
    despesa_financeira: float = 0
    impostos_sobre_lucro: float = 0
    resultado: float = 0
    amortizacao_de_divida: float = 0
    resultado_apos_divida: float = 0
    importacao: float = 0
    dividendos: float = 0
    investimento: float = 0
    margem_bruta_pct: Optional[float] = None
    margem_pct: Optional[float] = None
    inclui_mes_em_curso: bool = False
    inclui_provisorio: bool = False


class LinhaDeMargem(BaseModel):
    tipo: str
    linha: str
    receita: float
    participacao_pct: Optional[float] = None
    cmv: Optional[float] = None
    lucro_bruto_com_custo: Optional[float] = None
    margem_bruta_pct: Optional[float] = None
    cobertura_custo_pct: Optional[float] = None
    quantidade: float = 0
    notas: int = 0


class Resultado(BaseModel):
    ano: int
    meses: List[MesDoResultado]
    total_do_ano: AnoDoResultado
    margem: List[LinhaDeMargem] = []
    dbt_em: Optional[datetime] = None


SQL_DRE = text("SELECT * FROM gold.dre_mensal WHERE ano = :ano")

SQL_FECHAMENTO = text("SELECT min(data) FROM gold.dim_tempo WHERE dia_util AND data >= :de")

SQL_FOLHA = text("""
SELECT EXISTS (SELECT 1 FROM tiny.contas_pagar
               WHERE excluida_na_origem_em IS NULL AND categoria LIKE '1.3%'
                 AND data_emissao >= :de AND data_emissao < :ate)
""")

SQL_MARGEM = text("""
SELECT tipo, linha, sum(receita) AS receita, sum(cmv) AS cmv, sum(receita_com_custo) AS receita_com_custo,
       sum(quantidade) AS quantidade, sum(notas) AS notas
FROM gold.margem_por_linha_mensal g
WHERE extract(year FROM g.mes) = :ano AND g.mes <= :m
  AND EXISTS (SELECT 1 FROM gold.dre_mensal d
              WHERE d.ano = :ano AND d.mes_numero = extract(month FROM g.mes)::int AND d.mes_lancado)
GROUP BY tipo, linha
ORDER BY sum(receita) DESC, tipo, linha
""")


def _primeiro_dia(d: date) -> date:
    return d.replace(day=1)


def estado_do_mes(mes: date, mes_lancado: bool, hoje: date, dia_fechamento: Optional[date],
                  folha_anterior: bool) -> str:
    """Regra da skill `resultado-mensal` do HS.OS. `mes` e o `m` de `hoje` são o dia 1."""
    m = _primeiro_dia(hoje)
    anterior = _primeiro_dia(m - timedelta(days=1))
    if not mes_lancado or mes > m:
        return "futuro"
    if mes == m:
        return "em_curso"
    if mes == anterior:
        if (dia_fechamento is not None and hoje < dia_fechamento) or not folha_anterior:
            return "provisorio"
        return "fechado"
    return "medido"


def _pct(x: float, base: float) -> Optional[float]:
    return round(100 * x / base, 1) if base else None


def _ressalvas(r) -> List[str]:
    cobertura = r["cobertura_cmv_pct"]
    frases = []
    if cobertura is not None and float(cobertura) < 95:
        frases.append(f"só {round(float(cobertura))}% da receita de produto tem custo cadastrado: "
                      "o resultado sai acima do real")
    if float(r["cmv_de_outro_ano"] or 0) != 0:
        frases.append("custo da mercadoria de outro ano: lucro aproximado")
    if not r["tem_fatura_cartao"]:
        frases.append("sem fatura de cartão no Tiny: despesa subestimada")
    if float(r["despesa_sem_categoria"] or 0) != 0:
        frases.append("há conta sem categoria no Tiny")
    if float(r["valor_reclassificado_nao_confirmado"] or 0) != 0:
        frases.append("há reclassificação ainda não confirmada pelo Financeiro")
    return frases


def _linhas_de_margem(db: Session, ano: int, m: date) -> List[LinhaDeMargem]:
    linhas = db.execute(SQL_MARGEM, {"ano": ano, "m": m}).mappings().all()
    total = sum(float(r["receita"] or 0) for r in linhas)
    saida = []
    for r in linhas:
        receita = float(r["receita"] or 0)
        base = dict(tipo=r["tipo"], linha=r["linha"], receita=receita, participacao_pct=_pct(receita, total),
                    quantidade=float(r["quantidade"] or 0), notas=int(r["notas"] or 0))
        if r["tipo"] == "produto":
            cmv = float(r["cmv"] or 0)
            com_custo = float(r["receita_com_custo"] or 0)
            lucro = com_custo - cmv
            base.update(cmv=cmv, lucro_bruto_com_custo=lucro, margem_bruta_pct=_pct(lucro, com_custo),
                        cobertura_custo_pct=_pct(com_custo, receita))
        saida.append(LinhaDeMargem(**base))
    return saida


def resultado(db: Session, ano: int, hoje: date) -> Resultado:
    m = _primeiro_dia(hoje)
    anterior = _primeiro_dia(m - timedelta(days=1))
    linhas = {}
    if existe(db, "gold.dre_mensal"):
        for r in db.execute(SQL_DRE, {"ano": ano}).mappings():
            linhas[r["mes_numero"]] = r
    fechamento = None
    if existe(db, "gold.dim_tempo"):
        fechamento = db.execute(SQL_FECHAMENTO, {"de": m + timedelta(days=24)}).scalar()
    folha = False
    if existe(db, "tiny.contas_pagar"):
        folha = bool(db.execute(SQL_FOLHA, {"de": anterior, "ate": m}).scalar())

    meses, soma = [], {c: 0.0 for c in SOMAS_DO_ANO}
    inclui_em_curso = inclui_provisorio = False
    for n in range(1, 13):
        mes = date(ano, n, 1)
        r = linhas.get(n)
        estado = estado_do_mes(mes, bool(r and r["mes_lancado"]), hoje, fechamento, folha)
        valores = {c: float(r[c] or 0) for c in COLUNAS_DO_RESULTADO} if r else {}
        mb = mp = None
        ressalvas: List[str] = []
        if r and estado != "futuro":
            liquida = valores["receita_liquida"]
            mb, mp = _pct(valores["lucro_bruto"], liquida), _pct(valores["resultado"], liquida)
            ressalvas = _ressalvas(r)
            for c in SOMAS_DO_ANO:
                soma[c] += valores[c]
            inclui_em_curso |= estado == "em_curso"
            inclui_provisorio |= estado == "provisorio"
        meses.append(MesDoResultado(mes=mes, mes_numero=n, estado=estado, margem_bruta_pct=mb, margem_pct=mp,
                                    ressalvas=ressalvas, **valores))
    total = AnoDoResultado(
        **soma, margem_bruta_pct=_pct(soma["lucro_bruto"], soma["receita_liquida"]),
        margem_pct=_pct(soma["resultado"], soma["receita_liquida"]),
        inclui_mes_em_curso=inclui_em_curso, inclui_provisorio=inclui_provisorio)
    margem = _linhas_de_margem(db, ano, m) if existe(db, "gold.margem_por_linha_mensal") else []
    return Resultado(ano=ano, meses=meses, total_do_ano=total, margem=margem, dbt_em=dbt_em(db))
