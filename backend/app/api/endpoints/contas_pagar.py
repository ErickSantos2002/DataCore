from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from app.core import security as acesso  # papéis: espelho de permissoes.ts
from sqlalchemy.orm import Session
from typing import List, Optional

from app.core.contas_agregado import (
    ORDENACOES_DE_CONTAS,
    PaginaDeContas,
    QUITADAS_A_PAGAR,
    ResumoDeContas,
    pagina_de_contas,
    resumo_de_contas,
)
from app.core.lancar_no_tiny import PRIORIDADES, LancarNoTiny, lancar_no_tiny
from app.core.paginacao import Pagina, limite_query, offset_query, paginar

from app.models.contas_pagar import ContasPagar as ContasPagarModel
from app.schemas.contas_pagar import ContasPagar
from app.models.database import SessionLocal

router = APIRouter(prefix="/contas_pagar", tags=["Contas a Pagar"])

# A data que o período da tela recorta e o gráfico agrupa (`/resumo` e `/pagina`).
# Vencimento, e não emissão: conta a pagar se planeja pelo dia em que vence — e
# o lançamento de outubro/2026 com as parcelas até 2031 caía inteiro num mês só.
CAMPO_DO_PERIODO = "vencimento"


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/", dependencies=[Depends(acesso.FINANCEIRO)], response_model=List[ContasPagar])
def listar_contas_pagar(
    situacao: Optional[str] = Query(None),
    data_inicio: Optional[str] = Query(None),
    data_fim: Optional[str] = Query(None),
    vencimento_inicio: Optional[str] = Query(None),
    vencimento_fim: Optional[str] = Query(None),
    incluir_excluidas: bool = Query(
        False,
        description=(
            "Incluir contas que o Tiny não reconhece mais. Fora por padrão: quando uma "
            "conta atrasa, o financeiro exclui a antiga e emite outra com id novo — a "
            "antiga fica no banco em aberto e é dívida que já foi substituída."
        ),
    ),
    db: Session = Depends(get_db),
):
    query = db.query(ContasPagarModel)

    # Conta que sumiu da origem sai por padrão. Não é limpeza de dado: a linha fica no
    # banco porque o compromisso existiu, e o job a marca em `excluida_na_origem_em` ao
    # reconferir. O que estava errado era contá-la como se ainda estivesse aberta.
    if not incluir_excluidas:
        query = query.filter(ContasPagarModel.excluida_na_origem_em.is_(None))

    if situacao:
        query = query.filter(ContasPagarModel.situacao == situacao)

    if data_inicio and data_fim:
        query = query.filter(ContasPagarModel.data_emissao.between(data_inicio, data_fim))
    elif data_inicio:
        query = query.filter(ContasPagarModel.data_emissao >= data_inicio)
    elif data_fim:
        query = query.filter(ContasPagarModel.data_emissao <= data_fim)

    if vencimento_inicio and vencimento_fim:
        query = query.filter(ContasPagarModel.vencimento.between(vencimento_inicio, vencimento_fim))
    elif vencimento_inicio:
        query = query.filter(ContasPagarModel.vencimento >= vencimento_inicio)
    elif vencimento_fim:
        query = query.filter(ContasPagarModel.vencimento <= vencimento_fim)

    return query.order_by(ContasPagarModel.vencimento).all()


# ─────────────────────────────────────────────────────────────────────────────
# O que a tela desenha, somado no banco (item 9.4)
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/resumo", dependencies=[Depends(acesso.FINANCEIRO)], response_model=ResumoDeContas)
def resumo_contas_pagar(
    situacao: Optional[List[str]] = Query(None, description="Situações (repetível)"),
    categoria: Optional[List[str]] = Query(None, description="Categorias (repetível)"),
    contraparte: Optional[List[str]] = Query(None, description="Fornecedors (repetível)"),
    data_inicio: Optional[date] = Query(None, description="Vencimento a partir de (inclusive)"),
    data_fim: Optional[date] = Query(None, description="Vencimento até (inclusive)"),
    prazo: Optional[str] = Query(
        None,
        pattern="^(vencidas|a_vencer)$",
        description="`vencidas` (venceu e não foi quitada nem cancelada) ou `a_vencer`",
    ),
    db: Session = Depends(get_db),
):
    """KPIs, evolução, categorias e ranking de fornecedor — do recorte inteiro.

    A tela baixava a tabela toda para calcular isto no navegador: 7,9 MB por
    abertura, medido em 2026-09-09. As regras que decidem o que é *quitado*, o que
    é *aberto* e o que é *faturado* estão em `core/contas_agregado.py`, escritas
    uma vez para as duas telas.
    """
    if data_inicio and data_fim and data_fim < data_inicio:
        raise HTTPException(
            status_code=422,
            detail="`data_fim` não pode ser anterior a `data_inicio`.",
        )

    return resumo_de_contas(
        db,
        tabela="contas_pagar",
        campo_emissao="data_emissao",
        campo_periodo=CAMPO_DO_PERIODO,
        quitadas=QUITADAS_A_PAGAR,
        situacoes=situacao,
        categorias=categoria,
        contrapartes=contraparte,
        data_inicio=data_inicio,
        data_fim=data_fim,
        hoje=date.today(),
        prazo=prazo,
    )


@router.get("/pagina", dependencies=[Depends(acesso.FINANCEIRO)], response_model=PaginaDeContas)
def pagina_contas_pagar(
    situacao: Optional[List[str]] = Query(None),
    categoria: Optional[List[str]] = Query(None),
    contraparte: Optional[List[str]] = Query(None),
    data_inicio: Optional[date] = Query(None),
    data_fim: Optional[date] = Query(None),
    prazo: Optional[str] = Query(
        None,
        pattern="^(vencidas|a_vencer)$",
        description="`vencidas` (venceu e não foi quitada nem cancelada) ou `a_vencer`",
    ),
    busca: Optional[str] = Query(
        None, max_length=120, description="Procura em fornecedor, categoria, documento e histórico"
    ),
    ordenar_por: str = Query("vencimento"),
    direcao: str = Query("asc", pattern="^(asc|desc)$"),
    limite: int = limite_query(),
    offset: int = offset_query(),
    db: Session = Depends(get_db),
):
    """A tabela da tela, uma página por vez.

    Só pôde ser paginada agora: enquanto os KPIs e os três gráficos eram
    desenhados a partir desta lista, uma primeira página teria sido lida como o
    total — sem erro nenhum. Os agregados saíram para `/resumo` (item 9.4).

    Devolve treze colunas, e não as trinta e poucas da linha de conta: endereço,
    CEP, e-mail e telefone da contraparte não aparecem na tela e não têm por que
    trafegar.
    """
    if ordenar_por not in ORDENACOES_DE_CONTAS:
        raise HTTPException(
            status_code=422,
            detail=f"`ordenar_por` deve ser um de: {', '.join(ORDENACOES_DE_CONTAS)}.",
        )
    if data_inicio and data_fim and data_fim < data_inicio:
        raise HTTPException(
            status_code=422,
            detail="`data_fim` não pode ser anterior a `data_inicio`.",
        )

    return pagina_de_contas(
        db,
        tabela="contas_pagar",
        campo_emissao="data_emissao",
        campo_periodo=CAMPO_DO_PERIODO,
        quitadas=QUITADAS_A_PAGAR,
        situacoes=situacao,
        categorias=categoria,
        contrapartes=contraparte,
        data_inicio=data_inicio,
        data_fim=data_fim,
        busca=busca,
        ordenar_por=ordenar_por,
        direcao=direcao,
        limite=limite,
        offset=offset,
        hoje=date.today(),
        prazo=prazo,
        colunas_extras=["ocorrencia"],
    )


# ─────────────────────────────────────────────────────────────────────────────
# Lançar no Tiny: o que saiu do banco e não tem conta a pagar
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/lancar-no-tiny", dependencies=[Depends(acesso.FINANCEIRO)], response_model=LancarNoTiny)
def lancar_no_tiny_contas_pagar(
    prioridade: List[str] = Query(
        ["alta", "media"], description="Prioridades (repetível): `alta`, `media`, `baixa`"
    ),
    semana: Optional[date] = Query(
        None, description="Qualquer dia da semana (segunda a domingo) a recortar"
    ),
    db: Session = Depends(get_db),
):
    """Saídas do banco desde 01/10/2026 sem conta no Tiny, com a categoria sugerida.

    As que têm título provável vão em `talvez_lancadas` (conferir antes de lançar). A
    lista esvazia sozinha quando a conta entra no Tiny e a conciliação roda.
    `bancos_parados` avisa banco que a Pluggy não atualiza há mais de 3 dias.
    """
    invalidas = [p for p in prioridade if p not in PRIORIDADES]
    if invalidas:
        raise HTTPException(
            status_code=422,
            detail=f"`prioridade` deve ser uma de: {', '.join(PRIORIDADES)}.",
        )
    return lancar_no_tiny(db, prioridades=prioridade, semana=semana)
