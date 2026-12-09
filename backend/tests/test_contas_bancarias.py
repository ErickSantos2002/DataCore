"""View operacao.contas_bancarias: chave estável da conta e saldo diário pela reconexão.

Dados fictícios — repo público."""
from datetime import date, datetime, timedelta, timezone
from itertools import count
from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

_n = count(1)
AGORA = datetime.now(timezone.utc)


@pytest.fixture
def diretoria(criar_usuario, login):
    criar_usuario("dono", papel="admin")
    return login("dono")


@pytest.fixture
def base(engine, base_limpa):  # noqa: F811
    class F:
        def item(self, banco="Itaú", removido=False, atualizado=None):
            iid = str(uuid4())
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_itens (item_id, banco, status, removido_em,"
                    " atualizado_na_pluggy) VALUES (:i, :b, 'UPDATED', :r, :a)"),
                    {"i": iid, "b": banco, "r": AGORA if removido else None,
                     "a": atualizado or AGORA})
            return iid

        def conta(self, item, tipo="BANK", numero="12345-6", lido_em=None, banco="Itaú",
                  subtipo=None):
            cid = f"cb{next(_n)}"
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_contas (conta_id, item_id, nome, tipo, subtipo, numero,"
                    " saldo, banco, lido_em) VALUES (:c, :i, 'Conta', :t, :st, :n, 0, :b, :l)"),
                    {"c": cid, "i": item, "t": tipo, "st": subtipo, "n": numero, "b": banco,
                     "l": lido_em or AGORA})
            return cid

        def foto(self, conta, dia, saldo, lido_em=None):
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_saldos_diarios (conta_id, dia, saldo, lido_em)"
                    " VALUES (:c, :d, :s, :l)"),
                    {"c": conta, "d": dia, "s": saldo, "l": lido_em or AGORA})

        def view(self):
            with engine.connect() as c:
                return {r.conta_id: r for r in c.execute(text(
                    "SELECT * FROM operacao.contas_bancarias"))}
    return F()


def test_chave_e_vigente(base):
    i = base.item()
    nova = base.conta(i, numero="111")
    velha = base.conta(i, numero="222", lido_em=AGORA - timedelta(days=2))
    v = base.view()
    assert v[nova].chave == "Itaú|BANK||111"
    assert v[nova].escolhida and v[velha].escolhida
    assert v[nova].vigente and not v[velha].vigente


def test_conta_sem_numero_tem_chave_propria(base):
    i = base.item()
    c = base.conta(i, numero=None)
    assert base.view()[c].chave == f"Itaú|BANK||{c}"


def test_cartao_nao_junta_com_conta(base):
    i = base.item()
    banco = base.conta(i, tipo="BANK", numero="999")
    cartao = base.conta(i, tipo="CREDIT", numero="999")
    v = base.view()
    assert v[banco].chave != v[cartao].chave


def test_item_removido_nao_e_escolhido(base):
    velho = base.item(removido=True, atualizado=AGORA - timedelta(days=5))
    antiga = base.conta(velho, numero="777")
    novo = base.item()
    atual = base.conta(novo, numero="777")
    v = base.view()
    assert not v[antiga].escolhida and not v[antiga].vigente
    assert v[atual].escolhida and v[atual].vigente
    assert v[antiga].chave == v[atual].chave


def test_saldo_diario_atravessa_reconexao(client, diretoria, base):
    hoje = date.today()
    d = lambda n: hoje - timedelta(days=n)
    velho = base.item(removido=True, atualizado=AGORA - timedelta(days=5))
    antiga = base.conta(velho, numero="777", lido_em=AGORA - timedelta(days=1))
    for n, s in ((3, 100), (2, 110), (1, 120)):
        base.foto(antiga, d(n), s, lido_em=AGORA - timedelta(days=n))
    novo = base.item()
    atual = base.conta(novo, numero="777")
    base.foto(atual, d(1), 125, lido_em=AGORA)
    base.foto(atual, d(0), 130, lido_em=AGORA)
    r = client.get("/financeiro/bancos/saldo-diario", headers=diretoria, params={"dias": 30})
    assert r.status_code == 200, r.text
    dados = r.json()
    assert [x["dia"] for x in dados] == [d(3).isoformat(), d(2).isoformat(),
                                         d(1).isoformat(), d(0).isoformat()]
    assert [x["bancos"]["Itaú"] for x in dados] == [100, 110, 125, 130]
    assert all(x["total"] is not None for x in dados)


def test_corrente_e_poupanca_do_mesmo_numero_somam(client, diretoria, base):
    hoje = date.today()
    i = base.item("Bradesco")
    cc = base.conta(i, numero="81-1", banco="Bradesco", subtipo="CHECKING_ACCOUNT")
    cp = base.conta(i, numero="81-1", banco="Bradesco", subtipo="SAVINGS_ACCOUNT")
    v = base.view()
    assert v[cc].chave != v[cp].chave
    base.foto(cc, hoje, 100)
    base.foto(cp, hoje, 40)
    dados = client.get("/financeiro/bancos/saldo-diario", headers=diretoria).json()
    assert dados[-1]["bancos"]["Bradesco"] == 140


def test_cartao_com_foto_nao_entra_no_saldo(client, diretoria, base):
    hoje = date.today()
    i = base.item()
    cb = base.conta(i, numero="111")
    cartao = base.conta(i, tipo="CREDIT", numero="111")
    base.foto(cb, hoje, 100)
    base.foto(cartao, hoje, 30)
    dados = client.get("/financeiro/bancos/saldo-diario", headers=diretoria).json()
    assert dados[-1]["bancos"]["Itaú"] == 100


def test_chave_so_de_item_antigo_fica_fora(client, diretoria, base):
    hoje = date.today()
    velho = base.item(removido=True, atualizado=AGORA - timedelta(days=5))
    antiga = base.conta(velho, numero="555")
    base.foto(antiga, hoje - timedelta(days=2), 999)
    novo = base.item()
    atual = base.conta(novo, numero="777")
    base.foto(atual, hoje, 130)
    dados = client.get("/financeiro/bancos/saldo-diario", headers=diretoria).json()
    assert [x["dia"] for x in dados] == [hoje.isoformat()]
    assert dados[0]["bancos"]["Itaú"] == 130
