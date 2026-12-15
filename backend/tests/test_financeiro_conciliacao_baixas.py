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
    """`baixa(resultado, dia, ...)` grava uma tentativa de um título novo; devolve o id."""
    def gravar(resultado, dia, detalhe=None, valor=1500, criado_em=None):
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
    assert item["precisa_acao"] is True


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


def test_nao_baixados_primeiro_depois_data_desc(client, financeiro, baixa):
    antigo_ok = baixa("baixado", date(2026, 11, 20))
    novo_ok = baixa("baixado", date(2026, 12, 5))
    pago = baixa("ja_pago_no_tiny", date(2026, 12, 3))
    erro = baixa("erro", date(2026, 11, 10), detalhe="timeout")
    diverg = baixa("divergente", date(2026, 12, 2))
    ids = [i["id"] for i in listar(client, financeiro)["itens"]]
    assert ids == [diverg, erro, novo_ok, pago, antigo_ok]


def test_sem_data_da_baixa_usa_o_dia_da_tentativa(client, financeiro, baixa):
    quando = datetime(2026, 12, 4, 15, tzinfo=timezone.utc)
    sem_data = baixa("erro", None, detalhe="sem data", criado_em=quando)
    com_data = baixa("erro", date(2026, 12, 1))
    corpo = listar(client, financeiro)
    assert [i["id"] for i in corpo["itens"]] == [sem_data, com_data]
    assert corpo["itens"][0]["data_baixa"] is None
    assert corpo["itens"][0]["tentado_em"].startswith("2026-12-04")
    assert [i["id"] for i in listar(client, financeiro, de="2026-12-03")["itens"]] == [sem_data]


def test_filtros_de_resultado_e_periodo(client, financeiro, baixa):
    ok = baixa("baixado", date(2026, 12, 5))
    pago = baixa("ja_pago_no_tiny", date(2026, 12, 3))
    erro = baixa("erro", date(2026, 11, 10))
    diverg = baixa("divergente", date(2026, 12, 2))

    def ids(**p):
        return [i["id"] for i in listar(client, financeiro, **p)["itens"]]

    assert ids(resultado="baixado") == [ok]
    assert ids(resultado="ja_pago_no_tiny") == [pago]
    assert ids(resultado="a_resolver") == [diverg, erro]
    assert ids(de="2026-12-01") == [diverg, ok, pago]
    assert ids(ate="2026-12-02") == [diverg, erro]
    assert ids(de="2026-12-01", ate="2026-12-03", resultado="a_resolver") == [diverg]
    # a contagem do que precisa de ação ignora o filtro de resultado, respeita o período
    assert listar(client, financeiro, resultado="baixado")["a_resolver"] == 2
    assert listar(client, financeiro, de="2026-12-01")["a_resolver"] == 1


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
