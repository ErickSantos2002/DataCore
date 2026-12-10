"""Custos e dívida: custo bancário, cartões, dívida e investimentos (aba Custos e dívida).
Acesso: diretoria (ids 1, 3 e 4); as quatro rotas também estão em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`. Só lê o gold do dbt."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core import custos
from app.core import security as acesso
from app.models.database import SessionLocal

router = APIRouter(prefix="/financeiro/custos", tags=["Financeiro — Custos e dívida"],
                   dependencies=[Depends(acesso.DIRETORIA)])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/bancario", response_model=custos.CustoBancario)
def bancario(db: Session = Depends(get_db)):
    return custos.bancario(db)


@router.get("/cartoes", response_model=custos.Cartoes)
def cartoes(db: Session = Depends(get_db)):
    return custos.cartoes(db)


@router.get("/divida", response_model=custos.Dividas)
def divida(db: Session = Depends(get_db)):
    return custos.divida(db)


@router.get("/investimentos", response_model=custos.Investimentos)
def investimentos(db: Session = Depends(get_db)):
    return custos.investimentos(db)
