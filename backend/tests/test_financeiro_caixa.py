"""API /financeiro/caixa: projeção, alertas, semana e mês pelo banco, realizado. Dados fictícios — repo público.

As tabelas gold são criadas só com as colunas que a API lê.
"""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text

from tests.test_financeiro_bancos import banco, diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401
from tests.test_token_agente import chave_configurada, flag, token  # noqa: F401

URL = "/financeiro/caixa"
TABELAS = ("gold.caixa_saldo_inicial, gold.caixa_semanal, gold.saidas_fora_do_padrao,"
           " gold.semana_pelo_banco, gold.caixa_x_competencia_mensal, gold.caixa_mensal_realizado,"
           " gold.caixa_semanal_backtest")
# colunas e tipos do gold real (parte 2: o modelo Pydantic declara todas)
DDL_SEMANA = "semana date, semana_fim date, semana_completa boolean, movimentos bigint, entradas_total numeric, saidas_total numeric, variacao_extrato numeric, entradas_clientes numeric, saidas_operacionais numeric, impostos numeric, tarifas_bancarias numeric, importacao numeric, amortizacao_de_divida numeric, dividendos numeric, investimento numeric, aporte_socio numeric, rendimento numeric, estorno numeric, aplicacao_financeira_liquida numeric, sem_classificacao_entrada numeric, sem_classificacao_saida numeric, outras numeric, fora_dos_baldes numeric, pct_saida_classificada_pelo_tiny numeric, saldo_fim numeric, saldo_dia date, pago_sem_tiny bigint, pago_sem_tiny_valor numeric, recebido_ainda_sem_baixa bigint, recebido_ainda_sem_baixa_valor numeric, alertas_novos bigint, alertas_altos bigint"
DDL_MES = "mes date, mes_completo boolean, entradas_clientes numeric, receita_bruta_papel numeric, diferenca_receita numeric, saidas_operacionais numeric, despesa_operacional_papel numeric, diferenca_despesa numeric, impostos numeric, impostos_papel numeric, diferenca_impostos numeric, tarifas_bancarias numeric, despesa_financeira_papel numeric, resultado_caixa numeric, resultado_papel_sem_cmv numeric, diferenca_resultado numeric, resultado_papel numeric, importacao numeric, importacao_papel numeric, cmv_papel numeric, amortizacao_de_divida numeric, amortizacao_de_divida_papel numeric, dividendos numeric, dividendos_papel numeric, investimento numeric, investimento_papel numeric, aporte_socio numeric, rendimento numeric, estorno numeric, aplicacao_financeira_liquida numeric, sem_classificacao_entrada numeric, sem_classificacao_saida numeric, outras numeric, fora_dos_baldes numeric, variacao_saldo numeric, papel_provisorio boolean, pct_saida_classificada_pelo_tiny numeric, pct_saida_por_palpite numeric, pct_saida_sem_classificacao numeric"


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
        c.execute(text(f"CREATE TABLE gold.semana_pelo_banco ({DDL_SEMANA})"))
        c.execute(text(f"CREATE TABLE gold.caixa_x_competencia_mensal ({DDL_MES})"))
        c.execute(text(
            "CREATE TABLE gold.caixa_mensal_realizado (mes date, lado text, linha_dre text,"
            " natureza_dre text, origem text, movimentos bigint, valor numeric, mes_completo boolean)"))
        c.execute(text(
            "CREATE TABLE gold.caixa_semanal_backtest (data_referencia date, semana integer,"
            " erro_entrada numeric, entrada_realizada numeric, entrada_realizada_completa boolean,"
            " erro_saida_sem_importacao numeric, saida_realizada_sem_importacao numeric,"
            " saida_realizada_completa boolean)"))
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


def test_sem_gold_parte_2(client, diretoria, engine, migration_018):  # noqa: F811
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
    for rota, chave in (("semana", "semanas"), ("mes", "meses"), ("realizado?ano=2026", "linhas")):
        r = client.get(f"{URL}/{rota}", headers=diretoria)
        assert r.status_code == 200, r.text
        assert r.json()[chave] == []


def test_semana_ordem_e_campos(client, diretoria, gold, engine):
    with engine.begin() as c:
        for d in (date(2026, 11, 30), date(2026, 12, 7), date(2026, 11, 23)):  # fora de ordem
            c.execute(text(
                "INSERT INTO gold.semana_pelo_banco (semana, semana_fim, semana_completa, movimentos,"
                " pago_sem_tiny_valor, saldo_fim) VALUES (:d, :f, :c, 12, 1500.5, null)"),
                {"d": d, "f": d.replace(day=d.day + 6) if d.day < 24 else date(2026, 12, 6),
                 "c": d != date(2026, 12, 7)})
    r = client.get(f"{URL}/semana", headers=diretoria)
    assert r.status_code == 200, r.text
    j = r.json()
    assert [x["semana"] for x in j["semanas"]] == ["2026-12-07", "2026-11-30", "2026-11-23"]
    assert j["semanas"][0]["semana_completa"] is False and j["semanas"][1]["semana_completa"] is True
    assert j["semanas"][0]["pago_sem_tiny_valor"] == 1500.5
    assert j["semanas"][0]["saldo_fim"] is None and j["semanas"][0]["movimentos"] == 12
    assert len(j["semanas"][0]) == 32


def test_mes_ordem_e_marcas(client, diretoria, gold, engine):
    with engine.begin() as c:
        for d, completo in ((date(2026, 11, 1), True), (date(2026, 12, 1), False)):
            c.execute(text(
                "INSERT INTO gold.caixa_x_competencia_mensal (mes, mes_completo, papel_provisorio,"
                " diferenca_resultado, resultado_caixa) VALUES (:d, :c, :p, -250.25, 1000)"),
                {"d": d, "c": completo, "p": not completo})
    j = client.get(f"{URL}/mes", headers=diretoria).json()
    assert [m["mes"] for m in j["meses"]] == ["2026-12-01", "2026-11-01"]
    assert j["meses"][0]["mes_completo"] is False and j["meses"][0]["papel_provisorio"] is True
    assert j["meses"][1]["diferenca_resultado"] == -250.25
    assert len(j["meses"][0]) == 39


def test_realizado_agrega_por_linha(client, diretoria, gold, engine):
    with engine.begin() as c:
        for mes, lado, linha, origem, mov, valor in (
                (date(2026, 11, 1), "saida", "Aluguel", "tiny", 2, 100),
                (date(2026, 11, 1), "saida", "Aluguel", "palpite", 1, 50.5),
                (date(2026, 11, 1), "entrada", "Vendas", "tiny", 4, 900),
                (date(2026, 10, 1), "saida", "Aluguel", "tiny", 1, 10),
                (date(2025, 11, 1), "saida", "Aluguel", "tiny", 9, 999)):
            c.execute(text(
                "INSERT INTO gold.caixa_mensal_realizado VALUES (:m, :l, :ln, 'operacional', :o, :mv, :v, true)"),
                {"m": mes, "l": lado, "ln": linha, "o": origem, "mv": mov, "v": valor})
    j = client.get(f"{URL}/realizado?ano=2026", headers=diretoria).json()
    assert j["linhas"] == [
        {"mes": "2026-10-01", "lado": "saida", "linha_dre": "Aluguel", "valor": 10.0,
         "movimentos": 1, "mes_completo": True},
        {"mes": "2026-11-01", "lado": "entrada", "linha_dre": "Vendas", "valor": 900.0,
         "movimentos": 4, "mes_completo": True},
        {"mes": "2026-11-01", "lado": "saida", "linha_dre": "Aluguel", "valor": 150.5,
         "movimentos": 3, "mes_completo": True}]


def test_realizado_ano_invalido(client, diretoria, gold):
    assert client.get(f"{URL}/realizado?ano=1999", headers=diretoria).status_code == 422
    assert client.get(f"{URL}/realizado", headers=diretoria).status_code == 422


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


ROTAS_PARTE_2 = ("semana", "mes", "realizado?ano=2026")


def test_acesso_parte_2(client, criar_usuario, login, gold, flag, chave_configurada):  # noqa: F811
    criar_usuario("dono", papel="admin")  # id 1
    criar_usuario("fulano", papel="admin", email="fulano@healthsafetytech.com")  # id 2, fora
    criar_usuario("terceiro", papel="comum", email="terceiro@healthsafetytech.com")  # id 3, diretoria
    for rota in ROTAS_PARTE_2:
        assert client.get(f"{URL}/{rota}", headers=login("fulano")).status_code == 403
        assert client.get(f"{URL}/{rota}", headers=token(sub="fulano@healthsafetytech.com")).status_code == 403
        assert client.get(f"{URL}/{rota}", headers=token(sub="terceiro@healthsafetytech.com")).status_code == 200


# ───────────────────────────── viés da projeção (entrega 8, 15/12/2026)

def _backtest(engine, origem, semanas):
    """`semanas`: (erro_entrada, entrada_realizada, entrada_completa, erro_saida, saida_realizada, saida_completa)."""
    with engine.begin() as c:
        for i, (ee, er, ec, es, sr, sc) in enumerate(semanas, start=1):
            c.execute(text("INSERT INTO gold.caixa_semanal_backtest VALUES (:o, :i, :ee, :er, :ec, :es, :sr, :sc)"),
                      {"o": origem, "i": i, "ee": ee, "er": er, "ec": ec, "es": es, "sr": sr, "sc": sc})


def test_vies_e_a_media_das_origens_como_no_teste_do_dbt(client, diretoria, gold, engine):
    # origem A: entrada +10% (somas: 20/200), saída −20% nas 6 semanas completas (−120/600);
    # a semana incompleta não conta
    _backtest(engine, date(2026, 4, 6), [(10, 100, True, -20, 100, True)] * 2
              + [(0, 0, True, -20, 100, True)] * 4 + [(999, 1, False, 999, 1, False)])
    # origem B: entrada −20%; saída com só 2 semanas completas fica fora (o teste pede ≥ 6)
    _backtest(engine, date(2026, 9, 1), [(-20, 100, True, 50, 100, True)] * 2
              + [(0, 0, False, 0, 0, False)] * 5)
    v = client.get(f"{URL}/projecao", headers=diretoria).json()["vies"]
    assert v["entrada"] == pytest.approx(-0.05)   # média de +10% e −20%
    assert v["saida"] == pytest.approx(-0.20)
    assert (v["origens_entrada"], v["origens_saida"]) == (2, 1)


def test_vies_nulo_sem_backtest(client, diretoria, gold, engine):
    assert client.get(f"{URL}/projecao", headers=diretoria).json()["vies"] is None
    with engine.begin() as c:
        c.execute(text("DROP TABLE gold.caixa_semanal_backtest"))
    r = client.get(f"{URL}/projecao", headers=diretoria)
    assert r.status_code == 200 and r.json()["vies"] is None
