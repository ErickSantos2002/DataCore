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


class Chamadas(list):
    """Chamadas feitas ao dublê; `extrato` guarda as páginas de /v2/transactions por caminho."""

    def __init__(self):
        super().__init__()
        self.extrato = {}


@pytest.fixture
def pluggy_falsa(monkeypatch):
    monkeypatch.setattr(settings, "PLUGGY_CLIENT_ID", "id-falso")
    monkeypatch.setattr(settings, "PLUGGY_CLIENT_SECRET", "secret-falso")
    monkeypatch.setattr(pluggy, "_api_key", None)
    chamadas = Chamadas()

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
        if caminho.startswith("/v2/transactions"):
            return Resposta(200, chamadas.extrato.get(caminho, {"results": [], "next": None}))
        if caminho == "/investments":
            return Resposta(200, {"results": [{"id": "i1", "type": "FIXED_INCOME"}]})
        if caminho == "/loans":
            return Resposta(200, {"results": [{"id": "e1", "contractNumber": "0001"}]})
        return Resposta(404, {"message": "não existe"})

    monkeypatch.setattr(pluggy.requests, "request", falsa)
    return chamadas


def test_extrato_segue_o_next(pluggy_falsa):
    pluggy_falsa.extrato = {
        "/v2/transactions": {"results": [{"id": "t1"}], "next": "?accountId=c1&after=X"},
        "/v2/transactions?accountId=c1&after=X": {"results": [{"id": "t2"}], "next": None},
    }
    r = pluggy.listar_transacoes("c1")
    assert [t["id"] for t in r] == ["t1", "t2"]
    transacoes = [c for c in pluggy_falsa if c[1].startswith("/v2/transactions")]
    assert transacoes[0][1] == "/v2/transactions"
    assert transacoes[0][2]["params"] == {"accountId": "c1"}
    assert transacoes[1][1] == "/v2/transactions?accountId=c1&after=X"
    assert "params" not in transacoes[1][2]
    for _, _, kwargs in transacoes:
        assert "pageSize" not in kwargs.get("params", {})
        assert "cursor" not in kwargs.get("params", {})


def test_extrato_sem_fim_vira_erro(pluggy_falsa):
    pluggy_falsa.extrato = {
        "/v2/transactions": {"results": [], "next": "?accountId=c1&after=X"},
        "/v2/transactions?accountId=c1&after=X": {"results": [], "next": "?accountId=c1&after=X"},
    }
    with pytest.raises(pluggy.ErroPluggy, match="paginação do extrato não terminou"):
        pluggy.listar_transacoes("c1")


def test_investimentos_e_emprestimos(pluggy_falsa):
    assert pluggy.listar_investimentos(ITEM) == [{"id": "i1", "type": "FIXED_INCOME"}]
    assert pluggy.listar_emprestimos(ITEM) == [{"id": "e1", "contractNumber": "0001"}]
    assert pluggy_falsa[-1][2]["params"] == {"itemId": ITEM}
    assert pluggy_falsa[-2][2]["params"] == {"itemId": ITEM}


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
    """Aplica a 017 e a 018 de verdade: o dono das tabelas é copiado de `execucoes_job`."""
    from tests.conftest import RAIZ

    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS operacao"))
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS operacao.execucoes_job (id bigserial PRIMARY KEY,"
            " job text, fim timestamptz, resultado text)"))
        # as views da 020 e da 023 dependem de pluggy_itens/contas: sai antes, volta no fim
        conn.execute(text("DROP VIEW IF EXISTS operacao.contas_bancarias"))
        conn.execute(text("DROP VIEW IF EXISTS operacao.itens_escolhidos"))
        conn.execute(text(
            "DROP TABLE IF EXISTS operacao.pluggy_emprestimos, operacao.pluggy_investimentos,"
            " operacao.pluggy_transacoes, operacao.pluggy_saldos_diarios,"
            " operacao.pluggy_contas, operacao.pluggy_itens,"
            " operacao.pluggy_eventos"))
    for arquivo in ("017_open_finance_pluggy.sql", "018_base_bancaria.sql",
                    "020_caixa_saldo_disponivel.sql", "023_contas_bancarias.sql"):
        sql = (RAIZ / "migrations" / arquivo).read_text()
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
            "TRUNCATE operacao.pluggy_contas, operacao.pluggy_itens, operacao.pluggy_eventos CASCADE"))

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
        (None, "UPDATED", None, None)]  # sem conta corrente, o banco não é derivado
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


def test_falha_na_sincronizacao_grava_erro_no_item(client, webhook, pluggy_falsa, monkeypatch, engine):
    _semear_itens(engine)
    monkeypatch.setattr(pluggy.requests, "request", lambda *a, **k: Resposta(500, {"message": "fora"}))
    client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    (erro,) = webhook("SELECT erro FROM operacao.pluggy_itens WHERE item_id = '%s'" % ITEM)[0]
    assert erro and erro.startswith("ErroPluggy")


def test_sincronizacao_boa_limpa_o_erro_do_item(client, webhook, pluggy_falsa, engine):
    _semear_itens(engine)
    with engine.begin() as conn:
        conn.execute(text("UPDATE operacao.pluggy_itens SET erro = 'antigo' WHERE item_id = :i"), {"i": ITEM})
    client.post("/pluggy/webhook", json=aviso("item/updated"), headers=SEGREDO)
    assert webhook("SELECT erro FROM operacao.pluggy_itens WHERE item_id = '%s'" % ITEM) == [(None,)]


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


ITEM_B = "1c8b3d2f-5a4e-4f9b-8d3c-2b3c4d5e6f70"
ITEM_REMOVIDO = "2d9c4e30-6b5f-4aac-9e4d-3c4d5e6f7081"


def _semear_itens(engine):
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO operacao.pluggy_itens (item_id, banco, status, removido_em) VALUES"
            " (:a, 'Itaú', 'UPDATED', NULL), (:b, NULL, 'LOGIN_ERROR', NULL),"
            " (:c, 'Santander', 'UPDATED', now())"), {"a": ITEM, "b": ITEM_B, "c": ITEM_REMOVIDO})
        conn.execute(text(
            "INSERT INTO operacao.pluggy_contas (conta_id, item_id, nome, tipo) VALUES"
            " ('c1', :a, 'Conta', 'BANK'), ('c2', :a, 'Cartão', 'CREDIT')"), {"a": ITEM})


def test_lista_itens_so_admin(client, comum, webhook):
    assert client.get("/pluggy/itens", headers=comum.headers).status_code == 403
    assert client.get("/pluggy/itens").status_code == 401


def test_lista_itens_ignora_removidos(client, admin, webhook, engine):
    _semear_itens(engine)
    r = client.get("/pluggy/itens", headers=admin.headers)
    assert r.status_code == 200, r.text
    por_id = {i["item_id"]: i for i in r.json()}
    assert set(por_id) == {ITEM, ITEM_B}
    assert por_id[ITEM]["banco"] == "Itaú"
    assert por_id[ITEM]["contas"] == 2
    assert por_id[ITEM_B]["banco"] is None
    assert por_id[ITEM_B]["contas"] == 0
    assert por_id[ITEM_B]["status"] == "LOGIN_ERROR"
