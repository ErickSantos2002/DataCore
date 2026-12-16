"""API /financeiro/balancete: o Balancete lido do gold (spec 2.2). Dados fictícios — repo público.

As tabelas gold são criadas só com as colunas que a API lê.
"""
from datetime import date

import pytest
from sqlalchemy import text

from app.core import resultado
from tests.test_financeiro_bancos import diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401
from tests.test_token_agente import chave_configurada, flag, token  # noqa: F401

URL = "/financeiro/balancete"
TABELAS = "gold.fato_contas_pagar, gold.dre_mensal"


@pytest.fixture
def gold(engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
        c.execute(text(
            "CREATE TABLE gold.fato_contas_pagar (data_emissao date, mes_dre date, grupo_dre text,"
            " grupo_balancete text, natureza text, cancelada boolean, parcela_de_parcelamento boolean,"
            " valor numeric)"))
        c.execute(text(
            "CREATE TABLE gold.dre_mensal (ano integer, mes_numero integer, receita_vendas numeric,"
            " receita_servicos numeric)"))
    yield
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))


def _conta(engine, emissao, mes_dre, grupo, valor, balancete=None, natureza="normal", cancelada=False,
           parcela=False):
    with engine.begin() as c:
        c.execute(text("INSERT INTO gold.fato_contas_pagar VALUES (:e, :m, :g, :b, :n, :c, :p, :v)"),
                  {"e": emissao, "m": mes_dre, "g": grupo, "b": balancete or grupo, "n": natureza,
                   "c": cancelada, "p": parcela, "v": valor})


def _dbt(engine):
    with engine.begin() as c:
        for col, tipo in (("job", "text"), ("fim", "timestamptz"), ("resultado", "text")):
            c.execute(text(f"ALTER TABLE operacao.execucoes_job ADD COLUMN IF NOT EXISTS {col} {tipo}"))
        c.execute(text("DELETE FROM operacao.execucoes_job"))
        c.execute(text("INSERT INTO operacao.execucoes_job (job, fim, resultado) VALUES"
                       " ('dbt_build', '2026-12-08 10:00+00', 'sucesso')"))


def get(client, h, ano=2026):
    r = client.get(URL, params={"ano": ano}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_balancete_entradas_vem_do_dre(client, diretoria, gold, engine):
    with engine.begin() as c:
        c.execute(text("INSERT INTO gold.dre_mensal VALUES (2026, 3, 1000, 300), (2025, 3, 5, 5)"))
    j = get(client, diretoria)
    assert j["ano"] == 2026
    assert len(j["vendas"]) == 12 and len(j["servicos"]) == 12
    assert j["vendas"][2] == 1000 and j["servicos"][2] == 300
    assert sum(j["vendas"]) == 1000


def test_saidas_por_grupo_dre_e_mes_dre(client, diretoria, gold, engine):
    _conta(engine, date(2026, 1, 10), date(2026, 3, 1), "1", 250, balancete="8")
    j = get(client, diretoria)
    assert [g["grupo"] for g in j["saidas"]] == ["1"]
    assert j["saidas"][0]["valores"][2] == 250 and len(j["saidas"][0]["valores"]) == 12


def test_cancelada_e_desconsiderada_ficam_fora(client, diretoria, gold, engine):
    _conta(engine, date(2026, 2, 1), date(2026, 2, 1), "1", 100, cancelada=True)
    _conta(engine, date(2026, 2, 1), date(2026, 2, 1), "1", 70, natureza="desconsiderada")
    j = get(client, diretoria)
    assert j["saidas"] == []
    aj = {a["tipo"]: a for a in j["ajustes"]}
    assert aj["desconsiderada"]["contas"] == 1 and aj["desconsiderada"]["valor"] == 70


def test_ordem_numerica_e_sem_por_ultimo(client, diretoria, gold, engine):
    for g in ("sem", "10", "2"):
        _conta(engine, date(2026, 5, 1), date(2026, 5, 1), g, 10)
    assert [g["grupo"] for g in get(client, diretoria)["saidas"]] == ["2", "10", "sem"]


def test_parcelado_para_depois(client, diretoria, gold, engine):
    _conta(engine, date(2026, 11, 5), date(2027, 2, 1), "3", 400, parcela=True)
    _conta(engine, date(2026, 11, 5), date(2026, 12, 1), "3", 50, parcela=True)
    j = get(client, diretoria)
    assert j["parcelado_para_depois"] == 400
    assert [g["grupo"] for g in j["saidas"]] == ["3"]
    assert sum(j["saidas"][0]["valores"]) == 50


def test_ajustes_outro_grupo_e_mes_da_apuracao(client, diretoria, gold, engine):
    _conta(engine, date(2026, 4, 1), date(2026, 4, 1), "1", 30, balancete="2")  # outro grupo
    _conta(engine, date(2026, 4, 1), date(2026, 4, 1), "5", 20, balancete="6")  # outro grupo
    _conta(engine, date(2026, 4, 15), date(2026, 6, 1), "5", 90)  # mês da apuração
    _conta(engine, date(2026, 4, 15), date(2026, 6, 1), "5", 11, parcela=True)  # parcela não conta
    j = get(client, diretoria)
    assert [a["tipo"] for a in j["ajustes"]] == ["desconsiderada", "outro_grupo", "mes_da_apuracao"]
    aj = {a["tipo"]: a for a in j["ajustes"]}
    assert (aj["outro_grupo"]["contas"], aj["outro_grupo"]["valor"]) == (2, 50)
    assert (aj["mes_da_apuracao"]["contas"], aj["mes_da_apuracao"]["valor"]) == (1, 90)
    assert (aj["desconsiderada"]["contas"], aj["desconsiderada"]["valor"]) == (0, 0)


def test_ano_sem_nada_devolve_zerado(client, diretoria, gold):
    j = get(client, diretoria, ano=2022)
    assert j["vendas"] == [0] * 12 and j["saidas"] == []
    assert [a["contas"] for a in j["ajustes"]] == [0, 0, 0] and j["parcelado_para_depois"] == 0


def test_sem_gold_devolve_zerado_com_dbt_em(client, diretoria, engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
    _dbt(engine)
    try:
        j = get(client, diretoria)
        assert j["vendas"] == [0] * 12 and j["servicos"] == [0] * 12 and j["saidas"] == []
        assert [a["tipo"] for a in j["ajustes"]] == ["desconsiderada", "outro_grupo", "mes_da_apuracao"]
        assert j["parcelado_para_depois"] == 0
        assert j["dbt_em"].startswith("2026-12-08T10:00")
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM operacao.execucoes_job"))


def test_ano_padrao_e_o_corrente(client, diretoria, gold, monkeypatch):
    monkeypatch.setattr(resultado, "hoje_sp", lambda: date(2031, 5, 5))
    assert client.get(URL, headers=diretoria).json()["ano"] == 2031


def test_ano_invalido_422(client, diretoria, gold):
    assert client.get(URL, params={"ano": 1999}, headers=diretoria).status_code == 422


def test_financeiro_leva_403(client, criar_usuario, login, gold, flag, chave_configurada):  # noqa: F811
    criar_usuario("dono", papel="admin")  # id 1
    criar_usuario("fulano", papel="admin", email="fulano@healthsafetytech.com")  # id 2, fora
    assert client.get(URL, headers=login("fulano")).status_code == 403
    assert client.get(URL, headers=token(sub="fulano@healthsafetytech.com")).status_code == 403
    assert client.get(URL, headers=login("dono")).status_code == 200
