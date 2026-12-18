"""Lançar no Tiny: saídas que passaram pelo banco e não têm conta a pagar no Tiny.

A lista do Financeiro (bloco "Lançar no Tiny" em Contas a Pagar) e do Midas no HS.OS.
Fonte: `gold.banco_sem_tiny` (dbt), que já traz a natureza, a categoria sugerida, a
prioridade e o título provável. Aqui só se recorta o que é operacional e se separa
o que talvez já esteja lançado. A lista esvazia sozinha: quando a conta entra no Tiny
e a conciliação roda, o movimento ganha casamento forte e sai do gold.

Plano: docs/superpowers/plans/2026-12-09-lancar-no-tiny.md (Task 4).
"""
import re
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy import TextClause, bindparam, text
from sqlalchemy.orm import Session

# IOF tem natureza `imposto` no seed, mas vem junto do câmbio/empréstimo e não se lança à
# parte. A regra tem um nome só, o da conciliação.
from app.core.conciliacao_sql import REGRA_IOF

# Antes disso o Financeiro não lança pelo banco: o passado fica de fora da lista.
INICIO_DA_LISTA = date(2026, 10, 1)
# Fora: `divida`, `tarifa`, `dividendos`, `investimento`... — não viram conta a pagar.
NATUREZAS_DA_LISTA = ("fornecedor", "imposto", "folha", "cartao", "importacao", "outros")
PRIORIDADES = ("alta", "media", "baixa")
DIAS_BANCO_PARADO = 3

# A condição da lista sobre o alias `b` de `gold.banco_sem_tiny`, sem o lado. Fonte única:
# a Conciliação marca com ela a saída sem título que está "na lista do Financeiro".
# Parâmetros em `parametros_da_lista()`; `:naturezas_lista` é expanding.
CONDICAO_DA_LISTA = """b.natureza IN :naturezas_lista
   AND b.natureza_regra IS DISTINCT FROM :regra_iof
   AND b.data >= :inicio_lista"""


# O nome do parâmetro como o `text()` o lê: `:nome` inteiro, sem ser o `::` de cast nem
# prefixo de outro nome (`:naturezas_lista_x`). A busca por substring pegava os dois.
_PARAMETRO_DA_LISTA = re.compile(r"(?<!:):naturezas_lista\b")


def texto_com_a_lista(sql: str) -> TextClause:
    """`text(sql)`, com `:naturezas_lista` expanding quando a condição da lista está no SQL.
    Declarar o bindparam sem ele no texto é erro do SQLAlchemy, por isso a checagem."""
    if _PARAMETRO_DA_LISTA.search(sql):
        return text(sql).bindparams(bindparam("naturezas_lista", expanding=True))
    return text(sql)


def parametros_da_lista() -> dict:
    return {"naturezas_lista": list(NATUREZAS_DA_LISTA), "regra_iof": REGRA_IOF,
            "inicio_lista": INICIO_DA_LISTA}


class TituloProvavel(BaseModel):
    id: int
    valor: float
    vencimento: date
    fornecedor: Optional[str]


class SaidaSemConta(BaseModel):
    transacao_id: str
    data: date
    dias_parado: int
    valor: float
    banco: Optional[str]
    contraparte: Optional[str]
    documento: Optional[str]
    descricao: Optional[str]
    natureza: str
    categoria_sugerida: Optional[str]
    categoria_sugerida_peso: Optional[float]
    prioridade: str
    titulo_provavel: Optional[TituloProvavel] = None


class TotalDaPrioridade(BaseModel):
    prioridade: str
    quantidade: int
    valor: float


class BancoParado(BaseModel):
    banco: str
    atualizado_em: Optional[datetime]


class LancarNoTiny(BaseModel):
    lancar: List[SaidaSemConta]            # sem título provável
    talvez_lancadas: List[SaidaSemConta]   # com título provável: conferir antes de lançar
    totais: List[TotalDaPrioridade]        # só de `lancar`, uma por prioridade pedida (alta, media, baixa)
    conciliacao_rodada_em: Optional[datetime]
    bancos_parados: List[BancoParado]


SQL_LISTA = text(f"""
SELECT b.transacao_id, b.data, b.dias_desde AS dias_parado, b.valor, b.banco,
       b.contraparte_nome AS contraparte, b.contraparte_documento AS documento,
       b.descricao, b.natureza, b.categoria_sugerida, b.categoria_sugerida_peso,
       b.prioridade,
       p.id AS titulo_id, p.valor AS titulo_valor, p.vencimento AS titulo_vencimento,
       p.cliente_nome AS titulo_fornecedor
  FROM gold.banco_sem_tiny b
  LEFT JOIN tiny.contas_pagar p ON p.id = b.casamento_provavel_titulo_id
 WHERE b.lado = 'pagar'
   AND {CONDICAO_DA_LISTA}
   AND b.prioridade IN :prioridades
   AND (CAST(:semana AS date) IS NULL
        OR date_trunc('week', b.data) = date_trunc('week', CAST(:semana AS date)))
 ORDER BY CASE b.prioridade WHEN 'alta' THEN 1 WHEN 'media' THEN 2 ELSE 3 END,
          b.dias_desde DESC, b.transacao_id
""").bindparams(bindparam("naturezas_lista", expanding=True), bindparam("prioridades", expanding=True))

# Banco que a Pluggy não atualiza há dias deixa a lista "limpa" sem estar: a tela avisa.
SQL_BANCOS_PARADOS = text("""
SELECT banco, atualizado_na_pluggy AS atualizado_em
  FROM operacao.itens_escolhidos
 WHERE atualizado_na_pluggy IS NULL
    OR atualizado_na_pluggy < now() - make_interval(days => :dias)
 ORDER BY banco
""")


def rodada_do_gold(db: Session) -> Optional[datetime]:
    """A rodada do dado que a lista mostra: a do gold inteiro (sem o filtro da rota).

    A conciliação roda antes do dbt, então a rodada mais nova pode ainda não estar no gold.
    Gold vazio ("nada para lançar"): cai para a última rodada da conciliação.
    """
    return db.execute(text(
        "SELECT coalesce((SELECT max(conciliacao_rodada_em) FROM gold.banco_sem_tiny),"
        " (SELECT max(iniciada_em) FROM operacao.conciliacao_rodadas))")).scalar()


def lancar_no_tiny(db: Session, *, prioridades: list[str], semana: Optional[date]) -> LancarNoTiny:
    linhas = db.execute(SQL_LISTA, {
        **parametros_da_lista(), "prioridades": list(prioridades), "semana": semana,
    }).mappings().all()

    lancar: List[SaidaSemConta] = []
    talvez: List[SaidaSemConta] = []
    for l in linhas:
        d = {k: v for k, v in l.items() if not k.startswith("titulo_")}
        if l["titulo_id"] is not None:
            d["titulo_provavel"] = TituloProvavel(
                id=l["titulo_id"], valor=l["titulo_valor"], vencimento=l["titulo_vencimento"],
                fornecedor=l["titulo_fornecedor"])
            talvez.append(SaidaSemConta(**d))
        else:
            lancar.append(SaidaSemConta(**d))

    # Uma linha por prioridade pedida, zerada se não tem item: a tela não deduz ausência.
    totais = []
    for p in PRIORIDADES:
        if p not in prioridades:
            continue
        da_prioridade = [s for s in lancar if s.prioridade == p]
        totais.append(TotalDaPrioridade(prioridade=p, quantidade=len(da_prioridade),
                                        valor=round(sum(s.valor for s in da_prioridade), 2)))

    rodada_em = rodada_do_gold(db)
    parados = db.execute(SQL_BANCOS_PARADOS, {"dias": DIAS_BANCO_PARADO}).mappings().all()
    return LancarNoTiny(lancar=lancar, talvez_lancadas=talvez, totais=totais,
                        conciliacao_rodada_em=rodada_em,
                        bancos_parados=[BancoParado(**p) for p in parados])
