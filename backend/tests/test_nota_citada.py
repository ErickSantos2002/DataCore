"""A nota citada no histórico do título: o SQL (`CITADAS_SQL`) tem de bater com
`nota_do_historico` (inadimplência). Dados fictícios — repo público."""
from datetime import date

import pytest
from sqlalchemy import text

from app.core.inadimplencia import nota_do_historico
from app.core.nota_citada import CITADAS_SQL
from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_pluggy_sincronizacao import migration_018  # noqa: F401

# (histórico, o que o SQL tem de achar, o que `nota_do_historico` tem de dizer)
CASOS = [
    ("Ref. a NF nº 000123", {("NF", "123")}, "NF 123"),
    ("Referente NF452", {("NF", "452")}, "NF 452"),
    ("NF 7751", {("NF", "7751")}, "NF 7751"),
    ("nf nº 12", {("NF", "12")}, "NF 12"),
    ("NF n° 88", {("NF", "88")}, "NF 88"),
    ("RPS nº 004089 - Referente a NF 384", {("RPS", "4089")}, "NFS-e 384"),
    ("Ref. a RPS nº 4023", {("RPS", "4023")}, "RPS 4023"),
    ("NFS-e 99", set(), None),
]


def _citadas(engine):
    with engine.begin() as c:
        return {(l[0], l[1]) for l in c.execute(text(CITADAS_SQL))}


@pytest.mark.parametrize("historico,esperado,rotulo", CASOS)
def test_citadas_bate_com_nota_do_historico(engine, titulos, historico, esperado, rotulo):  # noqa: F811
    t = titulos.receber(100, date(2026, 12, 10))
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET historico = :h WHERE id = :i"),
                  {"h": historico, "i": t})
    assert _citadas(engine) == esperado
    assert nota_do_historico(historico) == rotulo


def test_citadas_ignora_excluida_e_cancelada(engine, titulos):  # noqa: F811
    a = titulos.receber(100, date(2026, 12, 10), excluida=True)
    b = titulos.receber(100, date(2026, 12, 10), situacao="cancelada")
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET historico = 'NF 5'"))
    assert _citadas(engine) == set()
