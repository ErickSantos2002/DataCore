"""API /financeiro/caixa: projeção semanal e alertas de saída. Dados fictícios — repo público.

As tabelas gold são criadas só com as colunas que a API lê.
"""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text

from tests.test_financeiro_bancos import banco, diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401
from tests.test_token_agente import chave_configurada, flag, token  # noqa: F401

URL = "/financeiro/caixa"
TABELAS = "gold.caixa_saldo_inicial, gold.caixa_semanal, gold.saidas_fora_do_padrao"


@pytest.fixture
def gold(engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
        c.execute(text(
            "CREATE TABLE gold.caixa_saldo_inicial (saldo_inicial numeric, saldo_lido_em timestamptz,"
            " saldo_motivo text, bancos_somados text, piso_sugerido numeric, semanas_de_extrato integer)"))
        c.execute(text(
            "CREATE TABLE gold.caixa_semanal (semana integer, inicio_semana date, fim_semana date,"
            " entrada_total numeric, saida_total numeric, fluxo_acumulado numeric,"
            " fluxo_acumulado_conservador numeric, saldo_projetado numeric,"
            " saldo_projetado_conservador numeric, confianca text, semana_abaixo_do_piso integer)"))
        c.execute(text(
            "CREATE TABLE gold.saidas_fora_do_padrao (alerta_id text, tipo text, gravidade text,"
            " data date, valor numeric, contraparte_nome text, banco text, natureza text,"
            " explicacao text, tem_conta_no_tiny boolean)"))
    yield
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))


def _saldo(engine, saldo=287000, motivo=None):
    with engine.begin() as c:
        c.execute(text(
            "INSERT INTO gold.caixa_saldo_inicial VALUES (:s, now(), :m, 'Santander', 593000, 26)"),
            {"s": saldo, "m": motivo})


def _semanas(engine, n=3, abaixo=0, saldo=True):
    with engine.begin() as c:
        for i in (3, 1, 2)[:n]:  # fora de ordem de propósito
            c.execute(text(
                "INSERT INTO gold.caixa_semanal VALUES (:i, :a, :b, 100000, 120000, :f, :fc, :sp, :spc,"
                " 'media', :ab)"),
                {"i": i, "a": date(2026, 12, 7 + 7 * (i - 1)), "b": date(2026, 12, 13 + 7 * (i - 1)),
                 "f": -20000 * i, "fc": -30000 * i, "sp": 287000 - 20000 * i if saldo else None,
                 "spc": 287000 - 30000 * i if saldo else None, "ab": abaixo})


def test_projecao_devolve_saldo_semanas_e_minimo(client, diretoria, gold, engine):
    _saldo(engine)
    _semanas(engine, abaixo=0)
    r = client.get(f"{URL}/projecao", headers=diretoria)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["semana_abaixo_do_piso"] == 0
    assert [s["semana"] for s in j["semanas"]] == [1, 2, 3]
    assert j["saldo"]["piso_sugerido"] == 593000
    assert j["saldo"]["saldo_inicial"] == 287000


def test_projecao_saldo_nulo(client, diretoria, gold, engine):
    motivo = "Santander sem leitura há mais de 3 dias"
    _saldo(engine, saldo=None, motivo=motivo)
    _semanas(engine, saldo=False)
    j = client.get(f"{URL}/projecao", headers=diretoria).json()
    assert j["saldo"]["saldo_inicial"] is None
    assert j["saldo"]["saldo_motivo"] == motivo
    assert all(s["saldo_projetado"] is None for s in j["semanas"])
    assert all(s["fluxo_acumulado"] is not None for s in j["semanas"])


def test_bancos_com_leitura(client, diretoria, gold, banco, engine):  # noqa: F811
    feito = datetime(2026, 12, 8, 15, 30, tzinfo=timezone.utc)
    for nome, removido in (("Itaú", False), ("Santander", False), ("Bradesco", True)):
        banco.conta(banco.item(nome, removido=removido, atualizado=feito), banco=nome)
    banco.conta(banco.item("Bradesco novo", atualizado=feito), banco="Bradesco novo")
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.pluggy_itens SET atualizado_na_pluggy = NULL"
                       " WHERE banco = 'Bradesco novo'"))
    j = client.get(f"{URL}/projecao", headers=diretoria).json()
    assert [b["banco"] for b in j["bancos"]] == ["Bradesco novo", "Itaú", "Santander"]
    assert j["bancos"][0]["atualizado_em"] is None
    assert j["bancos"][1]["atualizado_em"].startswith("2026-12-08T15:30")


def test_dbt_em(client, diretoria, gold, engine):
    with engine.begin() as c:
        for col, tipo in (("job", "text"), ("fim", "timestamptz"), ("resultado", "text")):
            c.execute(text(f"ALTER TABLE operacao.execucoes_job ADD COLUMN IF NOT EXISTS {col} {tipo}"))
        c.execute(text("DELETE FROM operacao.execucoes_job"))
        c.execute(text(
            "INSERT INTO operacao.execucoes_job (job, fim, resultado) VALUES"
            " ('dbt_build', '2026-12-08 10:00+00', 'sucesso'),"
            " ('dbt_build', '2026-12-09 10:00+00', 'falha')"))
    try:
        for rota in ("projecao", "alertas"):
            j = client.get(f"{URL}/{rota}", headers=diretoria).json()
            assert j["dbt_em"].startswith("2026-12-08T10:00")
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM operacao.execucoes_job"))


def test_alertas_ordem(client, diretoria, gold, engine):
    with engine.begin() as c:
        for i, (g, d) in enumerate((("media", date(2026, 11, 30)), ("alta", date(2026, 11, 7)),
                                    ("alta", date(2026, 11, 30)))):
            c.execute(text(
                "INSERT INTO gold.saidas_fora_do_padrao VALUES (:i, 'duplicidade', :g, :d, 1500,"
                " 'FORNECEDOR FICTICIO', 'Santander', 'fornecedor', 'explicação', null)"),
                {"i": f"a{i}", "g": g, "d": d})
    j = client.get(f"{URL}/alertas", headers=diretoria).json()
    assert [(a["gravidade"], a["data"]) for a in j["alertas"]] == [
        ("alta", "2026-11-30"), ("alta", "2026-11-07"), ("media", "2026-11-30")]


def test_sem_gold(client, diretoria, engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
    p = client.get(f"{URL}/projecao", headers=diretoria)
    assert p.status_code == 200
    assert p.json()["saldo"] is None and p.json()["semanas"] == []
    a = client.get(f"{URL}/alertas", headers=diretoria)
    assert a.status_code == 200 and a.json()["alertas"] == []


def test_acesso(client, criar_usuario, login, gold, flag, chave_configurada):  # noqa: F811
    criar_usuario("dono", papel="admin")  # id 1
    criar_usuario("fulano", papel="admin", email="fulano@healthsafetytech.com")  # id 2, fora
    h = login("fulano")
    for rota in ("projecao", "alertas"):
        assert client.get(f"{URL}/{rota}", headers=h).status_code == 403
        assert client.get(f"{URL}/{rota}", headers=token(sub="fulano@healthsafetytech.com")).status_code == 403
        assert client.get(f"{URL}/{rota}", headers=login("dono")).status_code == 200
    criar_usuario("terceiro", papel="comum", email="terceiro@healthsafetytech.com")  # id 3, diretoria
    for rota in ("projecao", "alertas"):
        assert client.get(f"{URL}/{rota}", headers=token(sub="terceiro@healthsafetytech.com")).status_code == 200
