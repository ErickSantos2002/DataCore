"""API /financeiro/balancete e /financeiro/resultado, lidos do gold (spec 2.2 e 4). Dados fictícios — repo público.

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
URL_RESULTADO = "/financeiro/resultado"
TABELAS = "gold.fato_contas_pagar, gold.dre_mensal, gold.margem_por_linha_mensal, gold.dim_tempo"
COLUNAS_DO_DRE = (
    "receita_bruta impostos_sobre_venda receita_liquida cmv lucro_bruto cmv_de_outro_ano"
    " despesa_grupo_1_equipe despesa_grupo_2_sede despesa_grupo_3_servicos_de_apoio despesa_grupo_4_gerais"
    " despesa_grupo_5_diretoria despesa_grupo_6_materiais despesa_grupo_9_cartoes despesa_grupo_10_outros"
    " despesa_sem_categoria despesa_operacional resultado_operacional despesa_financeira"
    " impostos_sobre_lucro resultado amortizacao_de_divida resultado_apos_divida importacao dividendos"
    " investimento valor_reclassificado_nao_confirmado"
).split()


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
            " receita_servicos numeric, "
            + ", ".join(f"{c} numeric NOT NULL DEFAULT 0" for c in COLUNAS_DO_DRE)
            + ", cobertura_cmv_pct numeric DEFAULT 100, mes_lancado boolean NOT NULL DEFAULT true,"
            " tem_fatura_cartao boolean NOT NULL DEFAULT true)"))
        c.execute(text(
            "CREATE TABLE gold.margem_por_linha_mensal (mes date, tipo text, linha text, receita numeric,"
            " cmv numeric, receita_com_custo numeric, quantidade numeric, notas bigint)"))
        c.execute(text("CREATE TABLE gold.dim_tempo (data date, dia_util boolean)"))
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


def test_ajustes_sao_exclusivos_por_prioridade(client, diretoria, gold, engine):
    # muda de grupo e de mês: conta só em outro_grupo
    _conta(engine, date(2026, 4, 15), date(2026, 6, 1), "5", 40, balancete="6")
    # desconsiderada que também muda de mês (e de grupo): só em desconsiderada
    _conta(engine, date(2026, 4, 15), date(2026, 6, 1), "5", 25, balancete="6", natureza="desconsiderada")
    _conta(engine, date(2026, 4, 15), date(2026, 6, 1), "5", 7, natureza="desconsiderada")
    j = get(client, diretoria)
    aj = {a["tipo"]: a for a in j["ajustes"]}
    assert (aj["desconsiderada"]["contas"], aj["desconsiderada"]["valor"]) == (2, 32)
    assert (aj["outro_grupo"]["contas"], aj["outro_grupo"]["valor"]) == (1, 40)
    assert (aj["mes_da_apuracao"]["contas"], aj["mes_da_apuracao"]["valor"]) == (0, 0)


def test_parcelado_ignora_desconsiderada(client, diretoria, gold, engine):
    _conta(engine, date(2026, 11, 5), date(2027, 2, 1), "3", 400, parcela=True)
    _conta(engine, date(2026, 11, 5), date(2027, 2, 1), "3", 90, parcela=True, natureza="desconsiderada")
    assert get(client, diretoria)["parcelado_para_depois"] == 400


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


# --- /financeiro/resultado (spec 4): o DRE mês a mês e a margem por linha ---

@pytest.fixture
def tiny_pagar(engine):
    """`tiny.contas_pagar` mínima para a pergunta da folha do mês anterior."""
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS tiny"))
        criada = c.execute(text("SELECT to_regclass('tiny.contas_pagar') IS NULL")).scalar()
        if criada:
            c.execute(text("CREATE TABLE tiny.contas_pagar (categoria text, data_emissao date,"
                           " excluida_na_origem_em timestamptz)"))
    yield
    with engine.begin() as c:
        if criada:
            c.execute(text("DROP TABLE tiny.contas_pagar"))
        else:
            c.execute(text("DELETE FROM tiny.contas_pagar WHERE categoria LIKE '1.3%'"))


def _folha(engine, emissao, excluida=False):
    with engine.begin() as c:
        c.execute(text("INSERT INTO tiny.contas_pagar VALUES ('1.3.01', :e, :x)"),
                  {"e": emissao, "x": "2026-01-01 00:00+00" if excluida else None})


def _dias_uteis(engine):
    """Dez/2026: dia 25 (feriado) e fim de semana não valem; o dia de fechamento do fixture é 28/12."""
    with engine.begin() as c:
        c.execute(text("INSERT INTO gold.dim_tempo VALUES ('2026-12-24', false), ('2026-12-25', false),"
                       " ('2026-12-28', true), ('2026-12-29', true)"))


def _mes(engine, ano, mes, **cols):
    nomes = ["ano", "mes_numero"] + list(cols)
    with engine.begin() as c:
        c.execute(text(f"INSERT INTO gold.dre_mensal ({', '.join(nomes)})"
                       f" VALUES ({', '.join(':' + n for n in nomes)})"),
                  {"ano": ano, "mes_numero": mes, **cols})


def _linha(engine, mes, tipo, linha, receita, cmv=0, com_custo=0, qtd=1, notas=1):
    with engine.begin() as c:
        c.execute(text("INSERT INTO gold.margem_por_linha_mensal VALUES (:m, :t, :l, :r, :c, :rc, :q, :n)"),
                  {"m": mes, "t": tipo, "l": linha, "r": receita, "c": cmv, "rc": com_custo, "q": qtd,
                   "n": notas})


def get_res(client, h, ano=2026):
    r = client.get(URL_RESULTADO, params={"ano": ano}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def hoje(monkeypatch):
    """16/12/2026: novembro é o mês anterior, dezembro o corrente."""
    monkeypatch.setattr(resultado, "hoje_sp", lambda: date(2026, 12, 16))


M = date(2026, 12, 1)


@pytest.mark.parametrize("mes, lancado, hoje_, fechamento, folha, esperado", [
    (date(2027, 1, 1), True, date(2026, 12, 16), None, True, "futuro"),       # depois do corrente
    (date(2026, 6, 1), False, date(2026, 12, 16), None, True, "futuro"),      # não lançado
    (M, True, date(2026, 12, 16), date(2026, 12, 28), True, "em_curso"),
    (date(2026, 11, 1), True, date(2026, 12, 16), date(2026, 12, 28), True, "provisorio"),  # por data
    (date(2026, 11, 1), True, date(2026, 12, 29), date(2026, 12, 28), False, "provisorio"),  # sem folha
    (date(2026, 11, 1), True, date(2026, 12, 28), date(2026, 12, 28), True, "fechado"),
    (date(2026, 10, 1), True, date(2026, 12, 16), date(2026, 12, 28), False, "medido"),
    (date(2026, 11, 1), True, date(2026, 12, 16), None, True, "fechado"),     # sem dim_tempo: só a folha
])
def test_estado_do_mes(mes, lancado, hoje_, fechamento, folha, esperado):
    assert resultado.estado_do_mes(mes, lancado, hoje_, fechamento, folha) == esperado


def test_resultado_margens_e_ressalvas(client, diretoria, gold, tiny_pagar, hoje, engine):
    _mes(engine, 2026, 10, receita_liquida=1000, lucro_bruto=400, resultado=100, cobertura_cmv_pct=90,
         tem_fatura_cartao=False, cmv_de_outro_ano=5, despesa_sem_categoria=7,
         valor_reclassificado_nao_confirmado=3)
    m = get_res(client, diretoria)["meses"][9]
    assert m["estado"] == "medido" and m["mes"] == "2026-10-01" and m["mes_numero"] == 10
    assert m["margem_bruta_pct"] == 40.0 and m["margem_pct"] == 10.0
    assert m["ressalvas"] == [
        "só 90% da receita de produto tem custo cadastrado: o resultado sai acima do real",
        "custo da mercadoria de outro ano: lucro aproximado",
        "sem fatura de cartão no Tiny: despesa subestimada",
        "há conta sem categoria no Tiny",
        "há reclassificação ainda não confirmada pelo Financeiro",
    ]


def test_mes_sem_ressalva_nem_margem_com_receita_zero(client, diretoria, gold, tiny_pagar, hoje, engine):
    _mes(engine, 2026, 9, receita_liquida=0, lucro_bruto=0, resultado=0)
    m = get_res(client, diretoria)["meses"][8]
    assert m["estado"] == "medido" and m["ressalvas"] == []
    assert m["margem_bruta_pct"] is None and m["margem_pct"] is None


def test_mes_futuro_fora_do_total_e_sem_margem(client, diretoria, gold, tiny_pagar, hoje, engine):
    _mes(engine, 2026, 10, receita_bruta=500, receita_liquida=400, resultado=40)
    _mes(engine, 2026, 12, receita_bruta=1, receita_liquida=1)  # o mês corrente entra no total
    _mes(engine, 2026, 11, receita_bruta=9000, receita_liquida=9000, resultado=900, tem_fatura_cartao=False,
         mes_lancado=False)  # não lançado: futuro
    j = get_res(client, diretoria)
    nov = j["meses"][10]
    assert nov["estado"] == "futuro" and nov["margem_pct"] is None and nov["margem_bruta_pct"] is None
    assert nov["ressalvas"] == []
    assert j["total_do_ano"]["receita_bruta"] == 501 and j["total_do_ano"]["resultado"] == 40


def test_total_do_ano_marca_mes_em_curso(client, diretoria, gold, tiny_pagar, hoje, engine):
    _mes(engine, 2026, 1, receita_bruta=1000, receita_liquida=800, lucro_bruto=400, resultado=80, dividendos=5)
    _mes(engine, 2026, 11, receita_bruta=0)  # lançado, sem folha: provisório
    _mes(engine, 2026, 12, receita_bruta=200, receita_liquida=200, lucro_bruto=100, resultado=20, dividendos=1)
    j = get_res(client, diretoria)
    t = j["total_do_ano"]
    assert t["inclui_mes_em_curso"] is True and t["inclui_provisorio"] is True  # nov sem folha: provisório
    assert t["receita_bruta"] == 1200 and t["dividendos"] == 6
    assert t["margem_bruta_pct"] == 50.0 and t["margem_pct"] == 10.0  # 500/1000 e 100/1000
    assert j["meses"][11]["estado"] == "em_curso"


def test_total_do_ano_sem_em_curso_nem_provisorio(client, diretoria, gold, tiny_pagar, hoje, engine):
    _mes(engine, 2025, 3, receita_bruta=10, receita_liquida=10)
    t = get_res(client, diretoria, ano=2025)["total_do_ano"]
    assert t["inclui_mes_em_curso"] is False and t["inclui_provisorio"] is False


def test_provisorio_por_data_e_fechado_por_folha(client, diretoria, gold, tiny_pagar, hoje, monkeypatch, engine):
    _dias_uteis(engine)  # fechamento em 28/12; hoje é 16/12
    _mes(engine, 2026, 11, receita_liquida=10)
    _folha(engine, date(2026, 11, 5))
    assert get_res(client, diretoria)["meses"][10]["estado"] == "provisorio"  # por data
    monkeypatch.setattr(resultado, "hoje_sp", lambda: date(2026, 12, 29))
    assert get_res(client, diretoria)["meses"][10]["estado"] == "fechado"


def test_folha_excluida_na_origem_nao_vale(client, diretoria, gold, tiny_pagar, hoje, monkeypatch, engine):
    monkeypatch.setattr(resultado, "hoje_sp", lambda: date(2026, 12, 29))
    _dias_uteis(engine)
    _mes(engine, 2026, 11, receita_liquida=10)
    _folha(engine, date(2026, 11, 5), excluida=True)
    assert get_res(client, diretoria)["meses"][10]["estado"] == "provisorio"


def test_margem_por_linha_soma_o_ano_e_servico_sem_margem(client, diretoria, gold, tiny_pagar, hoje, engine):
    _linha(engine, "2026-01-01", "produto", "aparelho", 600, cmv=300, com_custo=500, qtd=2, notas=3)
    _linha(engine, "2026-02-01", "produto", "aparelho", 400, cmv=100, com_custo=400, qtd=1, notas=1)
    _linha(engine, "2026-01-01", "produto", "consumivel", 200, cmv=50, com_custo=100, qtd=10, notas=2)
    _linha(engine, "2026-02-01", "servico", "calibracao", 800, qtd=5, notas=4)
    _mes(engine, 2026, 1)
    _mes(engine, 2026, 2)
    _mes(engine, 2026, 3, mes_lancado=False)
    _linha(engine, "2026-03-01", "produto", "aparelho", 77777)  # mês que o DRE não lançou
    _linha(engine, "2027-01-01", "produto", "aparelho", 99999)  # depois de hoje
    _linha(engine, "2025-12-01", "produto", "aparelho", 99999)  # outro ano
    j = get_res(client, diretoria)
    assert [(l["tipo"], l["linha"]) for l in j["margem"]] == [
        ("produto", "aparelho"), ("servico", "calibracao"), ("produto", "consumivel")]
    ap, cal, con = j["margem"]
    assert ap["receita"] == 1000 and ap["participacao_pct"] == 50.0 and ap["cmv"] == 400
    assert ap["lucro_bruto_com_custo"] == 500 and ap["margem_bruta_pct"] == 55.6  # 500/900
    assert ap["cobertura_custo_pct"] == 90.0 and ap["quantidade"] == 3 and ap["notas"] == 4
    assert con["margem_bruta_pct"] == 50.0 and con["cobertura_custo_pct"] == 50.0
    assert cal["participacao_pct"] == 40.0 and cal["receita"] == 800 and cal["notas"] == 4
    for campo in ("cmv", "lucro_bruto_com_custo", "margem_bruta_pct", "cobertura_custo_pct"):
        assert cal[campo] is None


def test_resultado_sem_gold_vazio_com_dbt_em(client, diretoria, engine, migration_018, hoje):  # noqa: F811
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {TABELAS}"))
    _dbt(engine)
    try:
        j = get_res(client, diretoria)
        assert len(j["meses"]) == 12 and j["margem"] == []
        assert {m["estado"] for m in j["meses"]} == {"futuro"}
        assert j["total_do_ano"]["receita_bruta"] == 0 and j["total_do_ano"]["margem_pct"] is None
        assert j["dbt_em"].startswith("2026-12-08T10:00")
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM operacao.execucoes_job"))


def test_resultado_ano_sem_nada_devolve_12_meses_zerados(client, diretoria, gold, tiny_pagar, hoje):
    j = get_res(client, diretoria, ano=2022)
    assert len(j["meses"]) == 12 and [m["mes_numero"] for m in j["meses"]] == list(range(1, 13))
    assert j["meses"][0]["mes"] == "2022-01-01" and j["margem"] == []
    assert all(m["receita_bruta"] == 0 and m["ressalvas"] == [] for m in j["meses"])


def test_resultado_financeiro_leva_403(client, criar_usuario, login, gold, flag, chave_configurada):  # noqa: F811
    criar_usuario("dono", papel="admin")  # id 1
    criar_usuario("fulano", papel="admin", email="fulano@healthsafetytech.com")  # id 2, fora
    assert client.get(URL_RESULTADO, headers=login("fulano")).status_code == 403
    assert client.get(URL_RESULTADO, headers=token(sub="fulano@healthsafetytech.com")).status_code == 403
    assert client.get(URL_RESULTADO, headers=login("dono")).status_code == 200


def test_resultado_ano_padrao(client, diretoria, gold, tiny_pagar, monkeypatch):
    monkeypatch.setattr(resultado, "hoje_sp", lambda: date(2031, 5, 5))
    assert client.get(URL_RESULTADO, headers=diretoria).json()["ano"] == 2031


def test_resultado_ano_invalido_422(client, diretoria, gold):
    assert client.get(URL_RESULTADO, params={"ano": 1999}, headers=diretoria).status_code == 422
