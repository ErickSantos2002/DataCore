"""Caixa: projeção, alertas, semana e mês pelo banco, realizado, lançamento no Tiny (aba Caixa).
Acesso: diretoria (ids 1, 3 e 4); as seis rotas também estão em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`. Só lê o gold do dbt."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core import caixa
from app.core import security as acesso
from app.models.database import SessionLocal

router = APIRouter(prefix="/financeiro/caixa", tags=["Financeiro — Caixa"],
                   dependencies=[Depends(acesso.DIRETORIA)])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/projecao", response_model=caixa.ProjecaoDoCaixa)
def projecao(db: Session = Depends(get_db)):
    return caixa.projecao(db)


@router.get("/alertas", response_model=caixa.AlertasDeSaida)
def alertas(db: Session = Depends(get_db)):
    return caixa.alertas(db)


@router.get("/semana", response_model=caixa.SemanasPeloBanco)
def semana(db: Session = Depends(get_db)):
    return caixa.semana(db)


@router.get("/mes", response_model=caixa.MesesPeloBanco)
def mes(db: Session = Depends(get_db)):
    return caixa.mes(db)


@router.get("/realizado", response_model=caixa.Realizado)
def realizado(ano: int = Query(..., ge=2000, le=2100), db: Session = Depends(get_db)):
    return caixa.realizado(db, ano)


@router.get("/lancamento", response_model=caixa.LancamentoNoTiny)
def lancamento(db: Session = Depends(get_db)):
    """Saídas do banco sem conta no Tiny por mês e natureza, com o atraso de lançamento.

    Mesmo corte da lista "Lançar no Tiny" (lado pagar, naturezas da lista, desde 01/10/2026).
    `meses` traz os 6 meses mais novos para o gráfico; `na_lista` marca os do corte.
    """
    return caixa.lancamento(db)
