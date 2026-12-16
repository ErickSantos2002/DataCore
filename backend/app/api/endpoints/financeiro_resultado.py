"""Resultado do ano: Balancete (entradas e saídas por grupo) e DRE com margem por linha, lidos do gold. Acesso: diretoria (ids 1, 3 e 4);
a rota também está em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`."""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core import resultado
from app.core import security as acesso
from app.models.database import SessionLocal

router = APIRouter(prefix="/financeiro", tags=["Financeiro — Resultado"],
                   dependencies=[Depends(acesso.DIRETORIA)])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/balancete", response_model=resultado.Balancete)
def balancete(ano: Optional[int] = Query(None, ge=2015, le=2100), db: Session = Depends(get_db)):
    return resultado.balancete(db, ano if ano is not None else resultado.ano_corrente_sp())


@router.get("/resultado", response_model=resultado.Resultado)
def resultado_do_ano(ano: Optional[int] = Query(None, ge=2015, le=2100), db: Session = Depends(get_db)):
    hoje = resultado.hoje_sp()
    return resultado.resultado(db, ano if ano is not None else hoje.year, hoje)
