"""API /financeiro/custos: custo bancário, cartões, dívida e investimentos. Dados fictícios — repo público.

As tabelas gold são criadas só com as colunas que a API lê.
"""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text

from tests.test_financeiro_bancos import banco, diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401
from tests.test_token_agente import chave_configurada, flag, token  # noqa: F401

URL = "/financeiro/custos"
TABELAS = ("gold.custo_bancario_mensal, gold.cartao_posicao, gold.cartao_gastos_mensal,"
           " gold.divida_posicao, gold.investimentos_posicao, gold.investimentos_diario")
ROTAS = ("bancario", "cartoes", "divida", "investimentos")
DDL_DIVIDA = ("divida_id text, origem text, credor text, descricao text, saldo numeric,"
              " parcela_valor numeric, parcelas_restantes integer, proximo_vencimento date,"
              " ultimo_vencimento date, estimado boolean, sobrepoe_tiny boolean,"
              " lido_em timestamptz, referencia date")
DDL_INVEST = ("investimento_id text, banco text, tipo text, subtipo text, nome text, emissor text,"
              " saldo numeric, taxa numeric, tipo_taxa text, vencimento date, data_posicao date,"
              " lido_em timestamptz")


@pytest.fixture
def gold(engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
        c.execute(text(
            "CREATE TABLE gold.custo_bancario_mensal (mes date, banco text, tipo_custo text,"
            " movimentos bigint, valor numeric)"))
        c.execute(text(
            "CREATE TABLE gold.cartao_posicao (conta_id text, banco text, nome text, limite numeric,"
            " disponivel numeric, usado numeric, pct_usado numeric, vencimento_fatura date,"
            " lido_em timestamptz)"))
        c.execute(text(
            "CREATE TABLE gold.cartao_gastos_mensal (mes date, conta_id text, banco text, cartao text,"
            " categoria_pluggy text, compras bigint, valor numeric, maior_estabelecimento text)"))
        c.execute(text(f"CREATE TABLE gold.divida_posicao ({DDL_DIVIDA})"))
        c.execute(text(f"CREATE TABLE gold.investimentos_posicao ({DDL_INVEST})"))
        c.execute(text(
            "CREATE TABLE gold.investimentos_diario (investimento_id text, data_posicao date,"
            " saldo numeric)"))
    yield
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))


def _sql(engine, sql, linhas):
    with engine.begin() as c:
        for l in linhas:
            c.execute(text(sql), l)


def _dbt(engine):
    with engine.begin() as c:
        for col, tipo in (("job", "text"), ("fim", "timestamptz"), ("resultado", "text")):
            c.execute(text(f"ALTER TABLE operacao.execucoes_job ADD COLUMN IF NOT EXISTS {col} {tipo}"))
        c.execute(text("DELETE FROM operacao.execucoes_job"))
        c.execute(text("INSERT INTO operacao.execucoes_job (job, fim, resultado) VALUES"
                       " ('dbt_build', '2026-12-08 10:00+00', 'sucesso')"))


def test_sem_gold_devolve_vazio_com_dbt_em(client, diretoria, engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
    _dbt(engine)
    try:
        for rota, chaves in (("bancario", ["linhas"]), ("cartoes", ["cartoes", "gastos"]),
                             ("divida", ["dividas"]), ("investimentos", ["posicoes", "diario"])):
            r = client.get(f"{URL}/{rota}", headers=diretoria)
            assert r.status_code == 200, r.text
            j = r.json()
            for k in chaves:
                assert j[k] == []
            assert j["dbt_em"].startswith("2026-12-08T10:00")
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM operacao.execucoes_job"))


def test_bancario_ordem_e_campos(client, diretoria, gold, engine):
    _sql(engine, "INSERT INTO gold.custo_bancario_mensal VALUES (:m, :b, :t, :n, :v)", [
        {"m": date(2026, 10, 1), "b": "Banco A", "t": "tarifa_conta", "n": 3, "v": 45.5},
        {"m": date(2026, 11, 1), "b": "Banco B", "t": "iof", "n": 2, "v": 10},
        {"m": date(2026, 11, 1), "b": "Banco A", "t": "juros", "n": 1, "v": 99.9}])
    j = client.get(f"{URL}/bancario", headers=diretoria).json()
    assert [(l["mes"], l["banco"], l["tipo_custo"]) for l in j["linhas"]] == [
        ("2026-11-01", "Banco A", "juros"), ("2026-11-01", "Banco B", "iof"),
        ("2026-10-01", "Banco A", "tarifa_conta")]
    assert j["linhas"][2] == {"mes": "2026-10-01", "banco": "Banco A", "tipo_custo": "tarifa_conta",
                              "movimentos": 3, "valor": 45.5}
    assert "dbt_em" in j


def test_cartoes_e_gastos(client, diretoria, gold, engine):
    _sql(engine, "INSERT INTO gold.cartao_posicao VALUES ('c2', 'Banco B', 'Cartão B', 1000, 400, 600,"
                 " 60.0, '2026-12-20', now())", [{}])
    _sql(engine, "INSERT INTO gold.cartao_posicao VALUES ('c1', 'Banco A', 'Cartão A', null, null, null,"
                 " null, null, null)", [{}])
    _sql(engine, "INSERT INTO gold.cartao_gastos_mensal VALUES (:m, :c, 'Banco A', 'Cartão A', :cat,"
                 " 4, :v, :e)", [
        {"m": date(2026, 10, 1), "c": "c1", "cat": "Travel", "v": 100, "e": "LOJA FICTICIA"},
        {"m": date(2026, 11, 1), "c": "c1", "cat": "Food", "v": 50.25, "e": None}])
    j = client.get(f"{URL}/cartoes", headers=diretoria).json()
    assert [c["conta_id"] for c in j["cartoes"]] == ["c1", "c2"]  # por banco e nome
    assert j["cartoes"][0]["limite"] is None and j["cartoes"][0]["lido_em"] is None
    assert j["cartoes"][1]["pct_usado"] == 60.0 and j["cartoes"][1]["vencimento_fatura"] == "2026-12-20"
    assert [g["mes"] for g in j["gastos"]] == ["2026-11-01", "2026-10-01"]
    assert j["gastos"][0]["maior_estabelecimento"] is None
    assert j["gastos"][1]["categoria_pluggy"] == "Travel" and j["gastos"][1]["valor"] == 100.0


def test_divida_ordem_e_campos(client, diretoria, gold, engine):
    _sql(engine, "INSERT INTO gold.divida_posicao VALUES (:i, :o, :c, 'desc', :s, null, null, null,"
                 " :u, :e, null, now(), '2026-12-01')", [
        {"i": "d1", "o": "tiny_parcelamento", "c": "Credor X", "s": 100, "u": date(2027, 1, 1), "e": False},
        {"i": "d2", "o": "extrato_giro", "c": "Banco A", "s": 500, "u": date(2027, 6, 1), "e": True},
        {"i": "d3", "o": "extrato_giro", "c": "Banco B", "s": 900, "u": None, "e": True},
        {"i": "d4", "o": "pluggy", "c": "Banco C", "s": 50, "u": None, "e": False}])
    j = client.get(f"{URL}/divida", headers=diretoria).json()
    assert [d["divida_id"] for d in j["dividas"]] == ["d3", "d2", "d4", "d1"]
    d = j["dividas"][1]
    assert d["estimado"] is True and d["sobrepoe_tiny"] is None and d["parcela_valor"] is None
    assert d["ultimo_vencimento"] == "2027-06-01" and d["referencia"] == "2026-12-01"


def test_investimentos_posicoes_e_diario(client, diretoria, gold, engine):
    _sql(engine, "INSERT INTO gold.investimentos_posicao VALUES (:i, 'Banco A', 'FIXED_INCOME', 'CDB',"
                 " :n, null, :s, 100, 'CDI', null, '2026-12-09', now())", [
        {"i": "i1", "n": "CDB pequeno", "s": 10}, {"i": "i2", "n": "CDB grande", "s": 1000}])
    _sql(engine, "INSERT INTO gold.investimentos_diario VALUES (:i, :d, :s)", [
        {"i": "i1", "d": date(2026, 12, 9), "s": 10}, {"i": "i1", "d": date(2026, 12, 8), "s": 9.5},
        {"i": "i2", "d": date(2026, 12, 8), "s": 990}])
    j = client.get(f"{URL}/investimentos", headers=diretoria).json()
    assert [p["investimento_id"] for p in j["posicoes"]] == ["i2", "i1"]
    assert j["posicoes"][0]["emissor"] is None and j["posicoes"][0]["tipo_taxa"] == "CDI"
    assert j["posicoes"][0]["data_posicao"] == "2026-12-09"
    assert [(d["investimento_id"], d["data_posicao"]) for d in j["diario"]] == [
        ("i1", "2026-12-08"), ("i2", "2026-12-08"), ("i1", "2026-12-09")]
    assert j["diario"][0]["saldo"] == 9.5


def test_acesso(client, criar_usuario, login, gold, flag, chave_configurada):  # noqa: F811
    criar_usuario("dono", papel="admin")  # id 1
    criar_usuario("fulano", papel="admin", email="fulano@healthsafetytech.com")  # id 2, fora
    criar_usuario("terceiro", papel="comum", email="terceiro@healthsafetytech.com")  # id 3, diretoria
    for rota in ROTAS:
        assert client.get(f"{URL}/{rota}", headers=login("fulano")).status_code == 403
        assert client.get(f"{URL}/{rota}", headers=token(sub="fulano@healthsafetytech.com")).status_code == 403
        assert client.get(f"{URL}/{rota}", headers=login("dono")).status_code == 200
        assert client.get(f"{URL}/{rota}", headers=token(sub="terceiro@healthsafetytech.com")).status_code == 200


def test_rotas_nas_capacidades(client, criar_usuario, engine, flag, chave_configurada):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("SELECT setval('auth.usuarios_id_seq', 4, false)"))  # próximo id = 4, diretoria
    criar_usuario("dono", papel="comum", email="dono@healthsafetytech.com")
    rotas = client.get("/agente/capacidades", headers=token(sub="dono@healthsafetytech.com")).json()["rotas"]
    for rota in ROTAS:
        assert ["GET", f"{URL}/{rota}"] in rotas
