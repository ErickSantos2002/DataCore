"""Inadimplência x conciliação: título pago no banco (casamento forte e fresco) conta como quitado.

Spec: docs/superpowers/specs/2026-12-08-cobranca-pela-conciliacao-design.md
Dados fictícios — repo público.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.semente_conciliacao import conciliacao_pronta, limpar_conciliacao, pagar_no_banco  # noqa: F401
from tests.semente_contas import contas, tabela_contas  # noqa: F401
from tests.test_inadimplencia_migracao import rodar_migracao
from tests.test_pluggy_sincronizacao import migration_018  # noqa: F401

HOJE = date.today()
DOC = "22.222.222/0001-22"


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine, conciliacao_pronta):  # noqa: F811
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS tiny.configuracoes ("
            " id serial PRIMARY KEY, chave varchar NOT NULL UNIQUE, valor varchar NOT NULL)"))
    rodar_migracao(engine, "013_cobranca.sql")
    rodar_migracao(engine, "014_cobranca_anexos.sql")


@pytest.fixture(autouse=True)
def limpa(engine):
    limpar_conciliacao(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE tiny.cobranca_eventos, tiny.cobranca_ciclos,"
                          " tiny.cobranca_empresas RESTART IDENTITY CASCADE"))
    yield
    # casamento que sobra aponta para o id 1, 2... e quitaria os títulos do próximo módulo
    limpar_conciliacao(engine)


@pytest.fixture
def db(engine):
    with Session(engine) as sessao:
        yield sessao


def _pagina(db):
    from app.core.inadimplencia import pagina_de_empresas

    return pagina_de_empresas(db, HOJE, busca=None, status=None, faixa=None, incluir_atraso=False,
                              ordenar_por="valor", direcao="desc", limite=15, offset=0)


def _resumo(db):
    from app.core.inadimplencia import resumo

    return resumo(db, HOJE)


def _t(db, tid):
    from app.core.inadimplencia import SQL_BASE, params_base

    return db.execute(text(SQL_BASE + "SELECT * FROM t WHERE id = :id"),
                      {**params_base(HOJE), "id": tid}).mappings().one()


def _safra(db):
    from app.core.inadimplencia import SQL_BASE, SQL_SAFRA, params_base

    return db.execute(text(SQL_BASE + SQL_SAFRA), params_base(HOJE)).mappings().one()


def test_forte_fresco_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    assert _pagina(db).total == 0
    r = _resumo(db)
    assert r.inadimplente == 0 and r.total_a_receber == 0
    linha = _t(db, tid)
    assert linha["pago_no_banco"] and linha["pago_banco_em"] == HOJE - timedelta(days=35)


def test_provavel_nao_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), forca="provavel", criterio="R3")
    assert _pagina(db).total == 1
    assert _resumo(db).inadimplente == 500
    linha = _t(db, tid)
    assert not linha["pago_no_banco"]
    assert linha["possivel_pagamento_em"] == HOJE - timedelta(days=35)


@pytest.mark.parametrize("ha_dias, quita", [(4, False), (3, True)])
def test_rodada_velha_nao_quita(db, contas, engine, ha_dias, quita):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    # 3 dias menos uma hora ainda vale; 4 dias, não
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), rodada_ha_dias=ha_dias)
    if quita:
        with engine.begin() as c:
            c.execute(text("UPDATE operacao.conciliacao_rodadas"
                           " SET iniciada_em = iniciada_em + interval '1 hour'"))
    assert (_pagina(db).total == 0) is quita


def test_parcial_com_casamento_forte_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500, saldo=200, situacao="parcial")
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    assert _resumo(db).total_vencido == 0


def test_casamento_sem_movimento_nao_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), com_movimento=False)
    assert _resumo(db).inadimplente == 500


def test_tiny_pago_ignora_banco(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500, pago_dias_depois=5)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    linha = _t(db, tid)
    assert linha["pago_banco_em"] is None and not linha["pago_no_banco"]
    assert linha["liquidacao"] == HOJE - timedelta(days=35)


@pytest.mark.parametrize("dias_depois, conta", [(10, False), (40, True)])
def test_safra_usa_data_do_banco(db, contas, engine, dias_depois, conta):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=200, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=200 - dias_depois))
    assert (float(_safra(db)["safra_inadimplente"]) == 500) is conta
