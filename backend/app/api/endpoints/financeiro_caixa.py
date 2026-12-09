"""Caixa projetado e alertas de saída (aba Caixa). Acesso: diretoria (ids 1, 3 e 4); as duas
rotas também estão em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`. Só lê o gold do dbt."""
from fastapi import APIRouter, Depends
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
