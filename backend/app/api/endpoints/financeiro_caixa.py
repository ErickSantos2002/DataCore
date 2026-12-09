"""Caixa: projeção, alertas, semana e mês pelo banco, realizado (aba Caixa).
Acesso: diretoria (ids 1, 3 e 4); as cinco rotas também estão em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`. Só lê o gold do dbt."""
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
