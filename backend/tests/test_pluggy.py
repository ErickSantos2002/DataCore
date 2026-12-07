"""Rotas /pluggy: a Pluggy é trocada por um dublê, nada sai para a rede."""

import pytest

from app.core.config import settings
from app.services import pluggy

ITEM = "0b7a2c1e-4f3d-4e8a-9c2b-1a2b3c4d5e6f"


class Resposta:
    def __init__(self, status, corpo):
        self.status_code = status
        self.ok = 200 <= status < 300
        self._corpo = corpo
        self.text = str(corpo)

    def json(self):
        return self._corpo


@pytest.fixture
def pluggy_falsa(monkeypatch):
    monkeypatch.setattr(settings, "PLUGGY_CLIENT_ID", "id-falso")
    monkeypatch.setattr(settings, "PLUGGY_CLIENT_SECRET", "secret-falso")
    monkeypatch.setattr(pluggy, "_api_key", None)
    chamadas = []

    def falsa(metodo, url, timeout, **kwargs):
        caminho = url.removeprefix(pluggy.BASE_URL)
        chamadas.append((metodo, caminho, kwargs))
        if caminho == "/auth":
            return Resposta(200, {"apiKey": "chave"})
        if caminho == "/connect_token":
            return Resposta(200, {"accessToken": "token-30min"})
        if caminho == f"/items/{ITEM}":
            return Resposta(200, {"id": ITEM, "status": "UPDATED", "connector": {"name": "Pluggy Bank"}})
        if caminho == "/accounts":
            return Resposta(200, {"results": [{
                "id": "c1", "name": "Conta", "marketingName": "Conta Corrente PJ",
                "type": "BANK", "subtype": "CHECKING_ACCOUNT", "number": "0001/12345-0",
                "balance": 1234.56, "currencyCode": "BRL",
            }]})
        return Resposta(404, {"message": "não existe"})

    monkeypatch.setattr(pluggy.requests, "request", falsa)
    return chamadas


def test_connect_token_leva_o_id_do_usuario(client, admin, pluggy_falsa):
    r = client.post("/pluggy/connect-token", headers=admin.headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"accessToken": "token-30min"}
    _, _, kwargs = pluggy_falsa[-1]
    assert kwargs["json"] == {"options": {"clientUserId": str(admin.id)}}
    assert kwargs["headers"] == {"X-API-KEY": "chave"}


def test_api_key_e_reaproveitada(client, admin, pluggy_falsa):
    client.post("/pluggy/connect-token", headers=admin.headers)
    client.post("/pluggy/connect-token", headers=admin.headers)
    assert [c[1] for c in pluggy_falsa].count("/auth") == 1


def test_contas_do_item(client, admin, pluggy_falsa):
    r = client.get(f"/pluggy/itens/{ITEM}/contas", headers=admin.headers)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "item_id": ITEM, "banco": "Pluggy Bank", "status": "UPDATED",
        "contas": [{
            "id": "c1", "nome": "Conta Corrente PJ", "tipo": "BANK",
            "subtipo": "CHECKING_ACCOUNT", "numero": "0001/12345-0",
            "saldo": 1234.56, "moeda": "BRL",
        }],
    }


def test_item_que_nao_e_uuid_nem_chega_na_pluggy(client, admin, pluggy_falsa):
    r = client.get("/pluggy/itens/..%2Fconnectors/contas", headers=admin.headers)
    assert r.status_code in (404, 422)
    assert pluggy_falsa == []


def test_so_admin(client, comum, pluggy_falsa):
    assert client.post("/pluggy/connect-token", headers=comum.headers).status_code == 403
    assert client.get(f"/pluggy/itens/{ITEM}/contas", headers=comum.headers).status_code == 403
    assert pluggy_falsa == []


def test_sem_token_e_401(client, pluggy_falsa):
    assert client.post("/pluggy/connect-token").status_code == 401


def test_sem_credenciais_e_503(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "PLUGGY_CLIENT_ID", "")
    r = client.post("/pluggy/connect-token", headers=admin.headers)
    assert r.status_code == 503


def test_erro_da_pluggy_vira_502(client, admin, pluggy_falsa, monkeypatch):
    monkeypatch.setattr(pluggy.requests, "request", lambda *a, **k: Resposta(500, {"message": "fora"}))
    r = client.post("/pluggy/connect-token", headers=admin.headers)
    assert r.status_code == 502


# ─────────────────────────────────────────────────────────────────────────────
# O webhook
# ─────────────────────────────────────────────────────────────────────────────

from sqlalchemy import text  # noqa: E402

SEGREDO = {"X-Webhook-Secret": "segredo-de-teste"}


@pytest.fixture(scope="module")
def migration_017(engine):
    """Aplica a 017 de verdade: o dono das tabelas é copiado de `execucoes_job`."""
    from tests.conftest import RAIZ

    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS operacao"))
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS operacao.execucoes_job (id bigserial PRIMARY KEY)"))
        conn.execute(text(
            "DROP TABLE IF EXISTS operacao.pluggy_emprestimos, operacao.pluggy_investimentos,"
            " operacao.pluggy_transacoes, operacao.pluggy_saldos_diarios,"
            " operacao.pluggy_contas, operacao.pluggy_itens,"
            " operacao.pluggy_eventos"))
    sql = (RAIZ / "migrations" / "017_open_finance_pluggy.sql").read_text()
    raw = engine.raw_connection()
    try:
        raw.cursor().execute(sql)
        raw.commit()
    finally:
        raw.close()


@pytest.fixture
def webhook(engine, migration_017, monkeypatch):
    monkeypatch.setattr(settings, "PLUGGY_WEBHOOK_SECRET", "segredo-de-teste")
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE operacao.pluggy_contas, operacao.pluggy_itens, operacao.pluggy_eventos"))

    def consultar(sql):
        with engine.connect() as conn:
            return conn.execute(text(sql)).all()

    return consultar


def aviso(evento, event_id="ev-1", **extra):
    return {"event": evento, "eventId": event_id, "itemId": ITEM, "triggeredBy": "SYNC", **extra}


def test_item_atualizado_grava_item_e_saldo(client, webhook, pluggy_falsa):
    r = client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    assert r.status_code == 200, r.text
    assert webhook("SELECT banco, status, erro, removido_em FROM operacao.pluggy_itens") == [
        ("Pluggy Bank", "UPDATED", None, None)]
    contas = webhook("SELECT conta_id, nome, saldo FROM operacao.pluggy_contas")
    assert [(c.conta_id, c.nome, float(c.saldo)) for c in contas] == [
        ("c1", "Conta Corrente PJ", 1234.56)]
    assert webhook("SELECT evento, erro, processado_em IS NOT NULL FROM operacao.pluggy_eventos") == [
        ("item/updated", None, True)]


def test_reenvio_nao_processa_de_novo(client, webhook, pluggy_falsa):
    client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    antes = len(pluggy_falsa)
    r = client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    assert r.status_code == 200
    assert len(pluggy_falsa) == antes
    assert webhook("SELECT count(*) FROM operacao.pluggy_eventos") == [(1,)]


def test_item_com_erro_guarda_a_mensagem(client, webhook, pluggy_falsa):
    erro = {"code": "INVALID_CREDENTIALS", "message": "senha errada"}
    client.post("/pluggy/webhook", json=aviso("item/error", error=erro), headers=SEGREDO)
    assert webhook("SELECT erro FROM operacao.pluggy_itens") == [
        ("INVALID_CREDENTIALS: senha errada",)]
    assert webhook("SELECT count(*) FROM operacao.pluggy_contas") == [(0,)]


def test_item_removido_marca_removido_em(client, webhook, pluggy_falsa):
    client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    client.post("/pluggy/webhook", json=aviso("item/deleted", "ev-2"), headers=SEGREDO)
    assert webhook("SELECT removido_em IS NOT NULL FROM operacao.pluggy_itens") == [(True,)]


def test_evento_desconhecido_so_fica_registrado(client, webhook, pluggy_falsa):
    r = client.post("/pluggy/webhook", json=aviso("connector/status_updated"), headers=SEGREDO)
    assert r.status_code == 200
    assert pluggy_falsa == []
    assert webhook("SELECT evento FROM operacao.pluggy_eventos") == [("connector/status_updated",)]


def test_falha_na_pluggy_fica_escrita_no_evento(client, webhook, pluggy_falsa, monkeypatch):
    monkeypatch.setattr(pluggy.requests, "request", lambda *a, **k: Resposta(500, {"message": "fora"}))
    r = client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    assert r.status_code == 200
    (erro,) = webhook("SELECT erro FROM operacao.pluggy_eventos")[0]
    assert erro.startswith("ErroPluggy")
    assert webhook("SELECT count(*) FROM operacao.pluggy_itens") == [(0,)]


def test_sem_segredo_ou_segredo_errado_e_401(client, webhook, pluggy_falsa):
    assert client.post("/pluggy/webhook", json=aviso("item/updated")).status_code == 401
    r = client.post("/pluggy/webhook", json=aviso("item/updated"),
                    headers={"X-Webhook-Secret": "chute"})
    assert r.status_code == 401
    assert webhook("SELECT count(*) FROM operacao.pluggy_eventos") == [(0,)]


def test_segredo_nao_configurado_recusa_tudo(client, webhook, monkeypatch):
    monkeypatch.setattr(settings, "PLUGGY_WEBHOOK_SECRET", "")
    r = client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    assert r.status_code == 503


def test_segredo_tambem_vale_na_url(client, webhook, pluggy_falsa):
    # O painel da Pluggy só aceita a URL: o segredo vai como parâmetro.
    r = client.post("/pluggy/webhook?segredo=segredo-de-teste", json=aviso("item/updated"))
    assert r.status_code == 200, r.text
    assert client.post("/pluggy/webhook?segredo=chute", json=aviso("item/updated", "ev-2")).status_code == 401
