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
