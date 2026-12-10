"""Ajudantes comuns de quem lê o gold do dbt (caixa, custos): tabela existe? quando o dbt rodou?"""
from datetime import datetime
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

SQL_DBT_EM = text("""
SELECT max(fim) FROM operacao.execucoes_job WHERE job = 'dbt_build' AND resultado = 'sucesso'
""")


def existe(db: Session, tabela: str) -> bool:
    return db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": tabela}).scalar()


def dbt_em(db: Session) -> Optional[datetime]:
    if not existe(db, "operacao.execucoes_job"):
        return None
    return db.execute(SQL_DBT_EM).scalar()
