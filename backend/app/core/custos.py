"""Custos e dívida: só lê e formata o que o dbt já calculou (entrega 5 do Open Finance).

Lê `gold.custo_bancario_mensal`, `gold.cartao_posicao`, `gold.cartao_gastos_mensal`,
`gold.divida_posicao`, `gold.investimentos_posicao` e `gold.investimentos_diario`. Nenhuma conta
de negócio aqui. Tabela gold ausente (dbt ainda não rodou) ou vazia devolve resposta vazia.
"""
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.gold import dbt_em, existe


class LinhaBancaria(BaseModel):
    mes: date
    banco: str
    tipo_custo: str
    movimentos: int
    valor: float


class CustoBancario(BaseModel):
    linhas: List[LinhaBancaria] = []
    dbt_em: Optional[datetime] = None


class CartaoPosicao(BaseModel):
    conta_id: str
    banco: Optional[str] = None
    nome: Optional[str] = None
    limite: Optional[float] = None
    disponivel: Optional[float] = None
    usado: Optional[float] = None
    pct_usado: Optional[float] = None
    vencimento_fatura: Optional[date] = None
    lido_em: Optional[datetime] = None


class GastoDeCartao(BaseModel):
    mes: date
    conta_id: str
    banco: Optional[str] = None
    cartao: Optional[str] = None
    categoria_pluggy: Optional[str] = None
    compras: Optional[int] = None
    valor: float
    maior_estabelecimento: Optional[str] = None


class Cartoes(BaseModel):
    cartoes: List[CartaoPosicao] = []
    gastos: List[GastoDeCartao] = []
    dbt_em: Optional[datetime] = None


class Divida(BaseModel):
    divida_id: str
    origem: str
    credor: Optional[str] = None
    descricao: Optional[str] = None
    saldo: Optional[float] = None
    parcela_valor: Optional[float] = None
    parcelas_restantes: Optional[int] = None
    proximo_vencimento: Optional[date] = None
    ultimo_vencimento: Optional[date] = None
    estimado: Optional[bool] = None
    sobrepoe_tiny: Optional[bool] = None
    lido_em: Optional[datetime] = None
    referencia: Optional[date] = None


class Dividas(BaseModel):
    dividas: List[Divida] = []
    dbt_em: Optional[datetime] = None


class PosicaoInvestimento(BaseModel):
    investimento_id: str
    banco: Optional[str] = None
    tipo: Optional[str] = None
    subtipo: Optional[str] = None
    nome: Optional[str] = None
    emissor: Optional[str] = None
    saldo: Optional[float] = None
    taxa: Optional[float] = None
    tipo_taxa: Optional[str] = None
    vencimento: Optional[date] = None
    data_posicao: Optional[date] = None


class SaldoDiario(BaseModel):
    investimento_id: str
    data_posicao: date
    saldo: Optional[float] = None


class Investimentos(BaseModel):
    posicoes: List[PosicaoInvestimento] = []
    diario: List[SaldoDiario] = []
    dbt_em: Optional[datetime] = None


def _linhas(db: Session, tabela: str, colunas: str, ordem: str) -> list:
    """Linhas da tabela gold, ou lista vazia se o dbt ainda não a criou."""
    if not existe(db, tabela):
        return []
    return db.execute(text(f"SELECT {colunas} FROM {tabela} ORDER BY {ordem}")).mappings().all()


def bancario(db: Session) -> CustoBancario:
    linhas = _linhas(db, "gold.custo_bancario_mensal", "mes, banco, tipo_custo, movimentos, valor",
                     "mes DESC, banco, tipo_custo")
    return CustoBancario(linhas=[LinhaBancaria(**l) for l in linhas], dbt_em=dbt_em(db))


def cartoes(db: Session) -> Cartoes:
    posicoes = _linhas(db, "gold.cartao_posicao",
                       "conta_id::text AS conta_id, banco, nome, limite, disponivel, usado, pct_usado,"
                       " vencimento_fatura, lido_em", "banco, nome, conta_id")
    gastos = _linhas(db, "gold.cartao_gastos_mensal",
                     "mes, conta_id::text AS conta_id, banco, cartao, categoria_pluggy, compras, valor,"
                     " maior_estabelecimento", "mes DESC, banco, conta_id, categoria_pluggy")
    return Cartoes(cartoes=[CartaoPosicao(**l) for l in posicoes],
                   gastos=[GastoDeCartao(**l) for l in gastos], dbt_em=dbt_em(db))


def divida(db: Session) -> Dividas:
    linhas = _linhas(db, "gold.divida_posicao",
                     "divida_id, origem, credor, descricao, saldo, parcela_valor, parcelas_restantes,"
                     " proximo_vencimento, ultimo_vencimento, estimado, sobrepoe_tiny, lido_em,"
                     " referencia", "origem, saldo DESC NULLS LAST, divida_id")
    return Dividas(dividas=[Divida(**l) for l in linhas], dbt_em=dbt_em(db))


def investimentos(db: Session) -> Investimentos:
    posicoes = _linhas(db, "gold.investimentos_posicao",
                       "investimento_id, banco, tipo, subtipo, nome, emissor, saldo, taxa, tipo_taxa,"
                       " vencimento, data_posicao", "saldo DESC NULLS LAST, investimento_id")
    diario = _linhas(db, "gold.investimentos_diario", "investimento_id, data_posicao, saldo",
                     "data_posicao, investimento_id")
    return Investimentos(posicoes=[PosicaoInvestimento(**l) for l in posicoes],
                         diario=[SaldoDiario(**l) for l in diario], dbt_em=dbt_em(db))
