"""Histórico da baixa automática (`GET /financeiro/conciliacao/baixas`). Dados fictícios."""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text

from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_baixa_tiny_elegiveis import migrations_extras  # noqa: F401
from tests.test_financeiro_bancos import diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

URL = "/financeiro/conciliacao/baixas"
DA_DIRETORIA = {"criterio", "transacao_id", "pedido_por"}


@pytest.fixture(autouse=True)
def limpo(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE operacao.baixas_tiny, operacao.pedidos_atualizacao "
                          "RESTART IDENTITY CASCADE"))


@pytest.fixture
def financeiro(criar_usuario, login, diretoria):  # noqa: F811 — diretoria fica com o id 1
    criar_usuario("ana", papel="financeiro")
    return login("ana")


@pytest.fixture
def baixa(engine, titulos):  # noqa: F811
    """`baixa(resultado, dia, ...)` grava uma tentativa e devolve o id. Sem `titulo`, de um
    título novo. `dia` é o pagamento no banco (`data_baixa`); sem `criado_em`, a tentativa
    fica no mesmo dia, ao meio-dia de São Paulo."""
    def gravar(resultado, dia, detalhe=None, valor=1500, criado_em=None, titulo=None):
        if criado_em is None and dia is not None:
            criado_em = datetime(dia.year, dia.month, dia.day, 15, tzinfo=timezone.utc)
        tit = titulo
        if tit is None:
            tit = titulos.receber(valor, dia or date(2026, 12, 1))
        with engine.begin() as c:
            c.execute(text("UPDATE tiny.contas_receber SET nro_documento = :n WHERE id = :i"),
                      {"n": f"NF-{tit}", "i": tit})
            return c.execute(text(
                "INSERT INTO operacao.baixas_tiny (titulo_id, id_tiny, transacao_id, criterio,"
                " valor, data_baixa, conta_destino, resultado, detalhe, pedido_por, criado_em)"
                " VALUES (:t, 'x', 'tr-1', 'R1', :v, :d, 'Santander Empresa', :r, :de, 'dono',"
                "         COALESCE(:c, now()))"
                " RETURNING id"),
                {"t": tit, "v": valor, "d": dia, "r": resultado, "de": detalhe,
                 "c": criado_em}).scalar_one()
    return gravar


def listar(client, h, **p):
    r = client.get(URL, headers=h, params=p)
    assert r.status_code == 200, r.text
    return r.json()


def test_financeiro_recebe_sem_os_campos_da_diretoria(client, financeiro, baixa):
    baixa("divergente", date(2026, 12, 1), detalhe="valor mudou no Tiny")
    corpo = listar(client, financeiro)
    assert corpo["total"] == 1 and corpo["pagina"] == 1
    [item] = corpo["itens"]
    assert not DA_DIRETORIA & set(item)
    assert item["cliente"] == "Empresa Teste"
    assert item["numero"].startswith("NF-")
    assert item["valor"] == 1500.0
    assert item["data_baixa"] == "2026-12-01"
    assert item["conta_destino"] == "Santander Empresa"
    assert item["resultado"] == "divergente"
    assert item["detalhe"] == "valor mudou no Tiny"
    assert item["tentado_em"].startswith("2026-12-01")
    # divergente é a revalidação do job funcionando: não pede ação no Tiny
    assert item["precisa_acao"] is False


def test_diretoria_recebe_tudo(client, diretoria, baixa):  # noqa: F811
    baixa("baixado", date(2026, 12, 1))
    [item] = listar(client, diretoria)["itens"]
    assert item["criterio"] == "R1" and item["transacao_id"] == "tr-1"
    assert item["pedido_por"] == "dono"
    assert item["precisa_acao"] is False


def test_papel_comum_leva_403(client, criar_usuario, login, migrations_extras):  # noqa: F811
    criar_usuario("joao", papel="comum")
    assert client.get(URL, headers=login("joao")).status_code == 403


def test_admin_fora_da_diretoria_ve_o_corte(client, criar_usuario, login, diretoria, baixa):  # noqa: F811
    criar_usuario("fulano", papel="admin")  # id 2: fora da diretoria
    baixa("baixado", date(2026, 12, 1))
    [item] = listar(client, login("fulano"))["itens"]
    assert not DA_DIRETORIA & set(item)


def test_o_que_pede_acao_primeiro_depois_tentativa_desc(client, financeiro, baixa):
    antigo_ok = baixa("baixado", date(2026, 11, 20))
    novo_ok = baixa("baixado", date(2026, 12, 5))
    pago = baixa("ja_pago_no_tiny", date(2026, 12, 3))
    erro = baixa("erro", date(2026, 11, 10), detalhe="timeout")
    diverg = baixa("divergente", date(2026, 12, 2))
    ids = [i["id"] for i in listar(client, financeiro)["itens"]]
    assert ids == [erro, novo_ok, pago, diverg, antigo_ok]


def test_ordem_e_periodo_pela_tentativa_nao_pelo_pagamento(client, financeiro, baixa):
    # pago no banco em 01/12, tentado em 04/12; o outro pago em 03/12, tentado em 03/12
    tarde = baixa("baixado", date(2026, 12, 1),
                  criado_em=datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
    cedo = baixa("baixado", date(2026, 12, 3))
    assert [i["id"] for i in listar(client, financeiro)["itens"]] == [tarde, cedo]
    assert [i["id"] for i in listar(client, financeiro, de="2026-12-04")["itens"]] == [tarde]
    assert [i["id"] for i in listar(client, financeiro, ate="2026-12-03")["itens"]] == [cedo]


def test_dia_da_tentativa_e_o_de_sao_paulo(client, financeiro, baixa):
    # 02:00 UTC de 05/12 ainda é 04/12 em São Paulo
    bid = baixa("baixado", date(2026, 12, 4),
                criado_em=datetime(2026, 12, 5, 2, tzinfo=timezone.utc))
    assert [i["id"] for i in listar(client, financeiro, ate="2026-12-04")["itens"]] == [bid]
    assert listar(client, financeiro, de="2026-12-05")["itens"] == []


def test_sem_data_da_baixa_vem_nula(client, financeiro, baixa):
    quando = datetime(2026, 12, 4, 15, tzinfo=timezone.utc)
    sem_data = baixa("erro", None, detalhe="sem data", criado_em=quando)
    [item] = listar(client, financeiro)["itens"]
    assert item["id"] == sem_data and item["data_baixa"] is None
    assert item["tentado_em"].startswith("2026-12-04")


def test_erro_depois_baixado_sai_do_a_resolver(client, financeiro, baixa, titulos):  # noqa: F811
    tit = titulos.receber(1500, date(2026, 12, 1))
    erro = baixa("erro", date(2026, 12, 1), titulo=tit,
                 criado_em=datetime(2026, 12, 2, 15, tzinfo=timezone.utc))
    ok = baixa("baixado", date(2026, 12, 1), titulo=tit,
               criado_em=datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    corpo = listar(client, financeiro)
    assert corpo["a_resolver"] == 0
    assert [(i["id"], i["precisa_acao"]) for i in corpo["itens"]] == [(ok, False), (erro, False)]
    assert listar(client, financeiro, resultado="a_resolver")["itens"] == []


def test_erro_depois_ja_pago_sai_do_a_resolver(client, financeiro, baixa, titulos):  # noqa: F811
    tit = titulos.receber(1500, date(2026, 12, 1))
    baixa("erro", date(2026, 12, 1), titulo=tit,
          criado_em=datetime(2026, 12, 2, 15, tzinfo=timezone.utc))
    baixa("ja_pago_no_tiny", date(2026, 12, 1), titulo=tit,
          criado_em=datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    assert listar(client, financeiro)["a_resolver"] == 0


def test_duas_tentativas_com_erro_do_mesmo_titulo_contam_uma(client, financeiro, baixa,
                                                              titulos):  # noqa: F811
    tit = titulos.receber(1500, date(2026, 12, 1))
    velho = baixa("erro", date(2026, 12, 1), titulo=tit,
                  criado_em=datetime(2026, 12, 2, 15, tzinfo=timezone.utc))
    novo = baixa("erro", date(2026, 12, 1), titulo=tit,
                 criado_em=datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    corpo = listar(client, financeiro)
    assert corpo["a_resolver"] == 1
    # as duas ficam no histórico; só a mais recente em destaque
    assert [(i["id"], i["precisa_acao"]) for i in corpo["itens"]] == [(novo, True), (velho, False)]
    assert [i["id"] for i in listar(client, financeiro, resultado="a_resolver")["itens"]] == [novo]


def test_erro_depois_divergente_sai_do_a_resolver(client, financeiro, baixa, titulos):  # noqa: F811
    # a tentativa mais recente diz o estado do título: o divergente não pede ação
    tit = titulos.receber(1500, date(2026, 12, 1))
    baixa("erro", date(2026, 12, 1), titulo=tit,
          criado_em=datetime(2026, 12, 2, 15, tzinfo=timezone.utc))
    baixa("divergente", None, titulo=tit, detalhe="deixou de ser elegível",
          criado_em=datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    assert listar(client, financeiro)["a_resolver"] == 0


def test_divergente_sem_destaque(client, financeiro, baixa):
    baixa("divergente", date(2026, 12, 2), detalhe="valor mudou no Tiny")
    corpo = listar(client, financeiro)
    assert corpo["a_resolver"] == 0 and corpo["itens"][0]["precisa_acao"] is False
    assert listar(client, financeiro, resultado="a_resolver")["itens"] == []


def test_filtros_de_resultado_e_periodo(client, financeiro, baixa):
    ok = baixa("baixado", date(2026, 12, 5))
    pago = baixa("ja_pago_no_tiny", date(2026, 12, 3))
    erro = baixa("erro", date(2026, 11, 10))
    diverg = baixa("divergente", date(2026, 12, 2))

    def ids(**p):
        return [i["id"] for i in listar(client, financeiro, **p)["itens"]]

    assert ids(resultado="baixado") == [ok]
    assert ids(resultado="ja_pago_no_tiny") == [pago]
    assert ids(resultado="divergente") == [diverg]
    assert ids(resultado="a_resolver") == [erro]
    assert ids(de="2026-12-01") == [ok, pago, diverg]
    assert ids(ate="2026-12-02") == [erro, diverg]
    assert ids(de="2026-12-01", ate="2026-12-03", resultado="a_resolver") == []
    # a contagem do que precisa de ação ignora o filtro de resultado, respeita o período
    assert listar(client, financeiro, resultado="baixado")["a_resolver"] == 1
    assert listar(client, financeiro, de="2026-12-01")["a_resolver"] == 0


def test_resultado_invalido_422(client, financeiro, migrations_extras):  # noqa: F811
    assert client.get(URL, headers=financeiro, params={"resultado": "x"}).status_code == 422


def test_paginacao(client, financeiro, baixa, monkeypatch):
    import importlib
    modulo = importlib.import_module("app.api.endpoints.financeiro_conciliacao")
    monkeypatch.setattr(modulo, "TAMANHO", 2)
    for dia in (1, 2, 3):
        baixa("baixado", date(2026, 12, dia))
    p1 = listar(client, financeiro)
    p2 = listar(client, financeiro, pagina=2)
    assert p1["total"] == p2["total"] == 3 and p1["tamanho"] == 2
    assert [i["data_baixa"] for i in p1["itens"] + p2["itens"]] == [
        "2026-12-03", "2026-12-02", "2026-12-01"]


def test_titulo_sumido_do_tiny_ainda_aparece(client, financeiro, baixa, engine):
    bid = baixa("erro", date(2026, 12, 1))
    with engine.begin() as c:
        c.execute(text("DELETE FROM tiny.contas_receber"))
    [item] = listar(client, financeiro)["itens"]
    assert item["id"] == bid and item["cliente"] is None and item["numero"] is None


def test_rota_no_agente_como_financeiro():
    from app.core.security import PAPEIS_FINANCEIRO, QUEM_PASSA_NAS_ROTAS_DO_AGENTE
    assert QUEM_PASSA_NAS_ROTAS_DO_AGENTE[URL] is PAPEIS_FINANCEIRO
