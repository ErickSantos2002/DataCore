"""Uso da fila de cobrança: contatos por semana e o retrato de hoje.

Dados fictícios — repo público.
"""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.test_inadimplencia_migracao import rodar_migracao

HOJE = date(2026, 12, 16)  # quarta-feira
URL = "/inadimplencia/uso-da-cobranca"


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine):
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS tiny.configuracoes ("
            " id serial PRIMARY KEY, chave varchar NOT NULL UNIQUE, valor varchar NOT NULL)"))
        conn.execute(text("GRANT SELECT, UPDATE, INSERT ON tiny.configuracoes TO app_teste"))
    rodar_migracao(engine, "013_cobranca.sql")
    rodar_migracao(engine, "014_cobranca_anexos.sql")


@pytest.fixture(autouse=True)
def limpa(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE tiny.cobranca_eventos, tiny.cobranca_ciclos,"
                          " tiny.cobranca_empresas RESTART IDENTITY CASCADE"))


@pytest.fixture
def db(engine):
    with Session(engine) as sessao:
        yield sessao
        sessao.rollback()


@pytest.fixture
def financeiro(criar_usuario, login):
    uid = criar_usuario("ana", papel="financeiro")
    return SimpleNamespace(id=uid, headers=login("ana"))


def _ciclo(engine, empresa, *, contato_ha=None, encerrado=False):
    contato = None
    if contato_ha is not None:
        contato = datetime.combine(HOJE - timedelta(days=contato_ha), datetime.min.time(), timezone.utc)
    with engine.begin() as conn:
        return conn.execute(text(
            "INSERT INTO tiny.cobranca_ciclos (empresa, status, aberto_por, ultimo_contato_em, encerrado_em)"
            " VALUES (:e, 'sem_contato', 'teste', :c, CASE WHEN :enc THEN now() END) RETURNING id"),
            {"e": empresa, "c": contato, "enc": encerrado}).scalar_one()


def _evento(engine, ciclo_id, quando, *, tipo="contato", promessa=None):
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO tiny.cobranca_eventos (ciclo_id, ocorrido_em, registrado_por, tipo, promessa_data)"
            " VALUES (:c, :q, 'teste', :t, :p)"), {"c": ciclo_id, "q": quando, "t": tipo, "p": promessa})


def _uso(db, semanas=3):
    from app.core.inadimplencia import uso_da_cobranca

    return uso_da_cobranca(db, semanas=semanas, hoje=HOJE)


def _em(dia, hora=15):
    return datetime(dia.year, dia.month, dia.day, hora, 0, tzinfo=timezone.utc)


def test_semanas_alinhadas_na_segunda_com_parcial(db):
    uso = _uso(db)
    assert [s.semana for s in uso.semanas] == [
        date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 14)]
    assert [s.parcial for s in uso.semanas] == [False, False, False, True]


def test_semana_sem_evento_vem_zerada(db):
    for s in _uso(db).semanas:
        assert (s.contatos, s.empresas_contatadas, s.promessas) == (0, 0, 0)


def test_conta_so_contato(engine, db):
    c = _ciclo(engine, "Empresa Teste A")
    _evento(engine, c, _em(date(2026, 12, 8)), tipo="sistema")
    _evento(engine, c, _em(date(2026, 12, 8)), tipo="observacao")
    _evento(engine, c, _em(date(2026, 12, 9)), tipo="contato")
    _evento(engine, c, _em(date(2026, 12, 10)), tipo="contato", promessa=date(2026, 12, 20))
    sem = {s.semana: s for s in _uso(db).semanas}[date(2026, 12, 7)]
    assert (sem.contatos, sem.empresas_contatadas, sem.promessas) == (2, 1, 1)


def test_empresas_contatadas_distintas(engine, db):
    a = _ciclo(engine, "Empresa Teste A")
    b = _ciclo(engine, "Empresa Teste B")
    _evento(engine, a, _em(date(2026, 12, 8)))
    _evento(engine, a, _em(date(2026, 12, 9)))
    _evento(engine, b, _em(date(2026, 12, 9)))
    sem = {s.semana: s for s in _uso(db).semanas}[date(2026, 12, 7)]
    assert (sem.contatos, sem.empresas_contatadas) == (3, 2)


def test_fuso_de_sao_paulo(engine, db):
    c = _ciclo(engine, "Empresa Teste A")
    # 14/12 01:30 UTC = domingo 13/12 22:30 em São Paulo: ainda é a semana de 07/12
    _evento(engine, c, datetime(2026, 12, 14, 1, 30, tzinfo=timezone.utc))
    semanas = {s.semana: s for s in _uso(db).semanas}
    assert semanas[date(2026, 12, 7)].contatos == 1
    assert semanas[date(2026, 12, 14)].contatos == 0


def test_hoje_separa_nunca_de_sem_contato_7_dias(engine, db):
    _ciclo(engine, "Empresa Teste A")
    _ciclo(engine, "Empresa Teste B", contato_ha=10)
    _ciclo(engine, "Empresa Teste C", contato_ha=2)
    _ciclo(engine, "Empresa Teste D", contato_ha=30, encerrado=True)
    h = _uso(db).hoje
    assert (h.abertas, h.nunca_contatadas, h.sem_contato_7_dias) == (3, 1, 1)


def test_uso_da_cobranca_papel(client, comum, financeiro):
    assert client.get(URL, headers=comum.headers).status_code == 403
    r = client.get(URL, headers=financeiro.headers)
    assert r.status_code == 200
    assert len(r.json()["semanas"]) == 13
    assert client.get(URL + "?semanas=0", headers=financeiro.headers).status_code == 422


def test_uso_da_cobranca_fora_do_agente():
    from app.core.security import QUEM_PASSA_NAS_ROTAS_DO_AGENTE

    assert URL not in QUEM_PASSA_NAS_ROTAS_DO_AGENTE
