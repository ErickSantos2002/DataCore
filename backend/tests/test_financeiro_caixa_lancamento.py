"""API /financeiro/caixa/lancamento: atraso de lançamento no Tiny (aba Caixa). Dados fictícios — repo público.

Lê `gold.banco_sem_tiny_mensal` com o corte da lista "Lançar no Tiny" (lado pagar, naturezas
da lista, mês ≥ 10/2026); o gráfico leva os 6 meses mais novos com as mesmas naturezas.
"""
from datetime import date

import pytest
from sqlalchemy import text

from tests.test_financeiro_bancos import diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401
from tests.test_token_agente import chave_configurada, flag, token  # noqa: F401

URL = "/financeiro/caixa/lancamento"
DDL = ("mes date, lado text, natureza text, movimentos bigint, valor_total numeric,"
       " movimentos_sem_tiny bigint, valor_sem_tiny numeric, valor_lancado_depois numeric,"
       " mediana_dias_ate_lancar double precision, pct_sem_tiny numeric")


@pytest.fixture
def gold(engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        c.execute(text("DROP TABLE IF EXISTS gold.banco_sem_tiny_mensal"))
        c.execute(text(f"CREATE TABLE gold.banco_sem_tiny_mensal ({DDL})"))
    yield
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS gold.banco_sem_tiny_mensal"))


def _linha(engine, mes, natureza, total, sem, lado="pagar", mediana=None, mov=4, mov_sem=2):
    pct = round(100 * sem / total, 1) if total else None
    with engine.begin() as c:
        c.execute(text(
            "INSERT INTO gold.banco_sem_tiny_mensal VALUES (:m, :l, :n, :mv, :t, :ms, :s, 0, :md, :p)"),
            {"m": mes, "l": lado, "n": natureza, "mv": mov, "t": total, "ms": mov_sem, "s": sem,
             "md": mediana, "p": pct})


def test_corte_da_lista(client, diretoria, gold, engine):
    _linha(engine, date(2026, 11, 1), "fornecedor", 1000, 250, mediana=12.5)
    _linha(engine, date(2026, 11, 1), "imposto", 500, 0)
    _linha(engine, date(2026, 10, 1), "fornecedor", 800, 400, mediana=30)
    # fora do corte: natureza que não vira conta, lado receber, mês antes de outubro
    _linha(engine, date(2026, 11, 1), "divida", 9000, 9000)
    _linha(engine, date(2026, 11, 1), "tarifa", 70, 70)
    _linha(engine, date(2026, 11, 1), "cliente", 5000, 5000, lado="receber")
    _linha(engine, date(2026, 9, 1), "fornecedor", 700, 350)
    r = client.get(URL, headers=diretoria)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["inicio"] == "2026-10-01"
    assert [(l["mes"], l["natureza"]) for l in j["linhas"]] == [
        ("2026-11-01", "fornecedor"), ("2026-11-01", "imposto"), ("2026-10-01", "fornecedor")]
    nov = j["linhas"][0]
    assert nov["valor_sem_tiny"] == 250 and nov["valor_total"] == 1000
    assert nov["pct_sem_tiny"] == 25.0 and nov["mediana_dias_ate_lancar"] == 12.5
    assert nov["movimentos_sem_tiny"] == 2
    assert j["linhas"][1]["mediana_dias_ate_lancar"] is None


def test_grafico_seis_meses_com_as_naturezas_da_lista(client, diretoria, gold, engine):
    for m in range(6, 13):  # 7 meses: jun a dez
        _linha(engine, date(2026, m, 1), "fornecedor", 1000, 100 * (m - 5))
        _linha(engine, date(2026, m, 1), "divida", 5000, 5000)  # fora: não pesa no %
    _linha(engine, date(2026, 12, 1), "outros", 1000, 0)
    j = client.get(URL, headers=diretoria).json()
    meses = j["meses"]
    assert [m["mes"] for m in meses] == [
        "2026-07-01", "2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01", "2026-12-01"]
    assert meses[0]["pct_sem_tiny"] == 20.0 and meses[0]["na_lista"] is False
    dez = meses[-1]
    assert dez["valor_total"] == 2000 and dez["valor_sem_tiny"] == 700
    assert dez["pct_sem_tiny"] == 35.0 and dez["na_lista"] is True


def test_mes_sem_valor_nao_divide_por_zero(client, diretoria, gold, engine):
    _linha(engine, date(2026, 11, 1), "fornecedor", 0, 0)
    j = client.get(URL, headers=diretoria).json()
    assert j["meses"][0]["pct_sem_tiny"] is None


def test_sem_gold(client, diretoria, engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS gold.banco_sem_tiny_mensal"))
    r = client.get(URL, headers=diretoria)
    assert r.status_code == 200, r.text
    assert r.json()["linhas"] == [] and r.json()["meses"] == []


def test_acesso(client, criar_usuario, login, gold, flag, chave_configurada):  # noqa: F811
    criar_usuario("dono", papel="admin")  # id 1
    criar_usuario("fulano", papel="financeiro", email="fulano@healthsafetytech.com")  # id 2, fora
    criar_usuario("terceiro", papel="comum", email="terceiro@healthsafetytech.com")  # id 3, diretoria
    criar_usuario("quarto", papel="comum", email="quarto@healthsafetytech.com")  # id 4, diretoria
    criar_usuario("sexto", papel="comum", email="sexto@healthsafetytech.com")  # id 5, fora
    assert client.get(URL, headers=login("fulano")).status_code == 403
    assert client.get(URL, headers=token(sub="fulano@healthsafetytech.com")).status_code == 403
    assert client.get(URL, headers=login("sexto")).status_code == 403
    assert client.get(URL, headers=login("dono")).status_code == 200
    assert client.get(URL, headers=token(sub="terceiro@healthsafetytech.com")).status_code == 200
