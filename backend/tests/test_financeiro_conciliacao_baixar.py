"""Rotas da baixa automática no Tiny (prévia, pedido e acompanhamento). Dados fictícios."""
import json
from datetime import date

import pytest
from sqlalchemy import text

from app.core.config import settings
from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_baixa_tiny_elegiveis import (  # noqa: F401
    CHAVE, casar, conta, migrations_extras,
)
from tests.test_conciliar_bancos import DOC, extrato, rodar  # noqa: F401
from tests.test_financeiro_bancos import diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

URL = "/financeiro/conciliacao/baixar-no-tiny"


@pytest.fixture(autouse=True)
def limpo(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE operacao.baixas_tiny, operacao.pedidos_atualizacao "
                          "RESTART IDENTITY CASCADE"))


@pytest.fixture
def mapa(monkeypatch):
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA",
                        json.dumps({CHAVE: "Santander Empresa"}))


@pytest.fixture
def um(conta, titulos, mapa):  # noqa: F811
    """Um título elegível já casado pela rodada; devolve o id."""
    _t, tit = casar(conta, titulos)
    rodar()
    return tit


def test_previa_separa_sem_conta(client, diretoria, um, monkeypatch):  # noqa: F811
    r = client.get(URL, headers=diretoria)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert [i["titulo_id"] for i in corpo["itens"]] == [um]
    assert corpo["itens"][0]["conta_destino"] == "Santander Empresa"
    assert corpo["itens"][0]["criterio"] == "R1"
    assert corpo["total"] == {"quantidade": 1, "valor": 1500.0}
    assert corpo["sem_conta"] == []
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA", "{}")
    corpo = client.get(URL, headers=diretoria).json()
    assert corpo["itens"] == [] and corpo["total"] == {"quantidade": 0, "valor": 0.0}
    assert [i["titulo_id"] for i in corpo["sem_conta"]] == [um]
    assert corpo["sem_conta"][0]["conta_destino"] is None


def test_post_grava_pedido_com_ids(client, diretoria, um, engine):  # noqa: F811
    r = client.post(URL, headers=diretoria, json={"titulos": [um]})
    assert r.status_code == 202, r.text
    assert r.json()["tipo"] == "baixar_receber"
    assert r.json()["parametros"] == {"titulos": [um]}
    with engine.begin() as c:
        linha = c.execute(text("SELECT tipo, pedido_por, parametros FROM "
                               "operacao.pedidos_atualizacao")).one()
    assert linha[0] == "baixar_receber" and linha[1] == "dono"
    assert linha[2] == {"titulos": [um]}


def test_post_id_fora_409(client, diretoria, um, engine):  # noqa: F811
    r = client.post(URL, headers=diretoria, json={"titulos": [um, 999999]})
    assert r.status_code == 409
    assert r.json()["detail"]["fora"] == [999999]
    with engine.begin() as c:
        assert c.execute(text("SELECT count(*) FROM operacao.pedidos_atualizacao")).scalar() == 0


@pytest.mark.parametrize("corpo", [{"titulos": []}, {"titulos": [1, 1]},
                                   {"titulos": list(range(1, 152))}, {}])
def test_post_corpo_invalido_422(client, diretoria, corpo):  # noqa: F811
    assert client.post(URL, headers=diretoria, json=corpo).status_code == 422


def test_post_com_pedido_aberto_409(client, diretoria, um):  # noqa: F811
    assert client.post(URL, headers=diretoria, json={"titulos": [um]}).status_code == 202
    r = client.post(URL, headers=diretoria, json={"titulos": [um]})
    assert r.status_code == 409
    d = r.json()["detail"]
    assert d["pedido"]["tipo"] == "baixar_receber"
    assert d["pedido"]["parametros"] == {"titulos": [um]}
    assert "mensagem" in d


def test_get_pedido_nulo_sem_pedido(client, diretoria):  # noqa: F811
    r = client.get(f"{URL}/pedido", headers=diretoria)
    assert r.status_code == 200 and r.json() is None


def test_get_pedido_com_resumo_e_problemas(client, diretoria, um, engine):  # noqa: F811
    client.post(URL, headers=diretoria, json={"titulos": [um]})
    aberto = client.get(f"{URL}/pedido", headers=diretoria).json()
    assert aberto["pedido"]["parametros"] == {"titulos": [um]}
    assert aberto["resumo"] is None and aberto["problemas"] == []

    with engine.begin() as c:
        pid = c.execute(text("SELECT id FROM operacao.pedidos_atualizacao")).scalar()
        c.execute(text("UPDATE operacao.pedidos_atualizacao SET resultado = 'sucesso',"
                       " concluido_em = now() WHERE id = :p"), {"p": pid})
        for resultado, detalhe in (("baixado", None), ("divergente", "valor mudou"),
                                   ("erro", "timeout")):
            c.execute(text(
                "INSERT INTO operacao.baixas_tiny (pedido_id, titulo_id, id_tiny, transacao_id,"
                " criterio, valor, data_baixa, conta_destino, resultado, detalhe, pedido_por)"
                " VALUES (:p, :t, 'x', 'tr', 'R1', 1500, :d, 'Conta', :r, :de, 'dono')"),
                {"p": pid, "t": um if resultado == "baixado" else (900 if resultado == "erro" else 901),
                 "d": date(2026, 12, 1), "r": resultado, "de": detalhe})
    corpo = client.get(f"{URL}/pedido", headers=diretoria).json()
    assert corpo["resumo"] == {"baixado": 1, "ja_pago_no_tiny": 0, "divergente": 1, "erro": 1}
    assert sorted(p["resultado"] for p in corpo["problemas"]) == ["divergente", "erro"]
    prob = next(p for p in corpo["problemas"] if p["resultado"] == "erro")
    assert prob["detalhe"] == "timeout" and prob["titulo_id"] == 900 and prob["valor"] == 1500.0
    assert {"nome", "numero"} <= prob.keys()


@pytest.mark.parametrize("papel", ["financeiro", "admin"])
def test_so_diretoria(client, criar_usuario, login, diretoria, um, papel):  # noqa: F811
    # o router abriu ao financeiro (página /conciliacao); a baixa continua só da diretoria
    criar_usuario("ana", papel=papel)  # id 2: fora da diretoria
    h = login("ana")
    assert client.get(URL, headers=h).status_code == 403
    assert client.post(URL, headers=h, json={"titulos": [um]}).status_code == 403
    assert client.get(f"{URL}/pedido", headers=h).status_code == 403


def test_fora_do_agente():
    from app.core import security
    assert not [r for r in security.ROTAS_DO_AGENTE if "baixar-no-tiny" in str(r)]
