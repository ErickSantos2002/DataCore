"""API /financeiro/bancos: posição, saldo diário e extrato. Dados fictícios — repo público."""
from datetime import date, datetime, timedelta, timezone
from itertools import count
from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

_n = count(1)


@pytest.fixture
def diretoria(criar_usuario, login):
    criar_usuario("dono", papel="admin")  # id 1
    return login("dono")


@pytest.fixture
def banco(engine, base_limpa):  # noqa: F811
    """Fábrica de dados: item, conta, investimento, saldo diário, transação."""
    class F:
        def item(self, nome="Santander", removido=False, atualizado=None, status="UPDATED", erro=None):
            iid = str(uuid4())
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_itens (item_id, banco, status, erro, removido_em,"
                    " atualizado_na_pluggy) VALUES (:i, :b, :s, :e, :r, :a)"),
                    {"i": iid, "b": nome, "s": status, "e": erro,
                     "r": datetime.now(timezone.utc) if removido else None,
                     "a": atualizado or datetime(2026, 12, 1, tzinfo=timezone.utc)})
            return iid

        def conta(self, item, tipo="BANK", saldo=0, aplic=None, banco="Santander", **extra):
            cid = f"c{next(_n)}"
            cols = {"conta_id": cid, "item_id": item, "nome": "Conta", "tipo": tipo,
                    "saldo": saldo, "banco": banco, "aplicacao_automatica": aplic, **extra}
            with engine.begin() as c:
                c.execute(text(f"INSERT INTO operacao.pluggy_contas ({', '.join(cols)})"
                               f" VALUES ({', '.join(':' + k for k in cols)})"), cols)
            return cid

        def invest(self, item, saldo, nome="CDB Teste"):
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_investimentos (investimento_id, item_id, tipo, nome,"
                    " saldo, payload) VALUES (:i, :it, 'FIXED_INCOME', :n, :s, '{}')"),
                    {"i": f"i{next(_n)}", "it": item, "n": nome, "s": saldo})

        def dia(self, conta, dia, saldo, aplic=None, lido_em=None):
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_saldos_diarios (conta_id, dia, saldo, aplicacao_automatica,"
                    " lido_em) VALUES (:c, :d, :s, :a, COALESCE(:l, now()))"),
                    {"c": conta, "d": dia, "s": saldo, "a": aplic, "l": lido_em})

        def lanc(self, conta, item, data, valor_caixa, descricao="Pgto", contraparte="Alfa Ltda",
                 classe="externo"):
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_transacoes (transacao_id, conta_id, item_id, data, valor,"
                    " valor_caixa, descricao, contraparte_nome, classe, status, payload)"
                    " VALUES (:t, :c, :i, :d, :v, :v, :de, :cp, :cl, 'POSTED', '{}')"),
                    {"t": f"t{next(_n)}", "c": conta, "i": item, "d": data, "v": valor_caixa,
                     "de": descricao, "cp": contraparte, "cl": classe})
    return F()


def posicao(client, h):
    r = client.get("/financeiro/bancos", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def por_nome(dados):
    return {b["banco"]: b for b in dados["bancos"]}


def test_posicao_soma_santander_e_itau_pela_regra(client, diretoria, banco):
    s = banco.item("Santander")
    banco.conta(s, saldo=100, aplic=50, banco="Santander")
    banco.conta(s, tipo="CREDIT", saldo=30, banco="Santander")
    banco.invest(s, 1000)
    i = banco.item("Itaú")
    banco.conta(i, saldo=200, aplic=200, banco="Itaú")
    d = posicao(client, diretoria)
    t = d["totais"]
    assert (t["disponivel"], t["investido"], t["faturas"], t["posicao_liquida"]) == (350, 1000, 30, 1320)
    b = por_nome(d)
    assert b["Bradesco"]["conectado"] is False and b["Bradesco"]["disponivel"] is None
    assert b["Santander"]["conectado"] is True
    assert (b["Santander"]["disponivel"], b["Santander"]["total"]) == (150, 1120)
    assert b["Itaú"]["disponivel"] == 200
    assert b["Santander"]["aplicacao_entra_no_disponivel"] is True
    assert b["Itaú"]["aplicacao_entra_no_disponivel"] is False
    assert b["Bradesco"]["aplicacao_entra_no_disponivel"] is False
    assert [x["banco"] for x in d["bancos"][:3]] == ["Santander", "Itaú", "Bradesco"]


def test_bradesco_soma_corrente_e_poupanca_sem_a_aplicacao(client, diretoria, banco):
    # A "aplicação automática" da corrente do Bradesco é o total das contas (corrente +
    # poupança), como o Meu Pluggy mostra: somá-la contaria o dinheiro duas vezes.
    b = banco.item("Bradesco")
    banco.conta(b, saldo=30, aplic=35, banco="Bradesco")
    banco.conta(b, saldo=5, aplic=5, banco="Bradesco")
    d = posicao(client, diretoria)
    assert por_nome(d)["Bradesco"]["disponivel"] == 35
    assert d["totais"]["disponivel"] == 35
    assert d["totais"]["bancos_fora_do_total"] == []


def test_banco_sem_regra_fica_fora_do_total(client, diretoria, banco):
    s = banco.item("Santander")
    banco.conta(s, saldo=100, aplic=0, banco="Santander")
    x = banco.item("999")
    banco.conta(x, saldo=5000, banco="999")
    d = posicao(client, diretoria)
    assert por_nome(d)["999"]["total"] is None
    assert d["totais"]["bancos_fora_do_total"] == ["999"]
    assert d["totais"]["disponivel"] == 100


def test_banco_reconectado_conta_uma_vez(client, diretoria, banco):
    velho = banco.item("Santander", atualizado=datetime(2026, 11, 1, tzinfo=timezone.utc))
    banco.conta(velho, saldo=999, aplic=0, banco="Santander")
    novo = banco.item("Santander", atualizado=datetime(2026, 12, 2, tzinfo=timezone.utc))
    banco.conta(novo, saldo=10, aplic=0, banco="Santander")
    removido = banco.item("Santander", removido=True, atualizado=datetime(2026, 12, 5, tzinfo=timezone.utc))
    banco.conta(removido, saldo=777, aplic=0, banco="Santander")
    d = posicao(client, diretoria)
    assert d["totais"]["disponivel"] == 10
    assert d["atualizado_em"].startswith("2026-12-02")  # único conectado: o item escolhido


def test_investimento_zerado_nao_aparece(client, diretoria, banco):
    s = banco.item("Santander")
    banco.conta(s, saldo=1, aplic=0, banco="Santander")
    banco.invest(s, 0, nome="Zerado")
    banco.invest(s, 50, nome="Vivo")
    d = posicao(client, diretoria)
    assert [i["nome"] for i in d["investimentos"]] == ["Vivo"]
    assert d["investimentos"][0]["banco"] == "Santander"


def test_saldo_diario_por_banco_e_total(client, diretoria, banco):
    s = banco.item("Santander")
    cs = banco.conta(s, saldo=0, banco="Santander")
    cc = banco.conta(s, tipo="CREDIT", saldo=30, banco="Santander")
    i = banco.item("Itaú")
    ci = banco.conta(i, saldo=0, banco="Itaú")
    x = banco.item("999")
    cx = banco.conta(x, saldo=0, banco="999")
    hoje = date.today()
    ontem = hoje - timedelta(days=1)
    banco.dia(cs, hoje, 100, 50)
    banco.dia(cc, hoje, 30)      # cartão não entra
    banco.dia(ci, hoje, 200, 200)
    banco.dia(cx, hoje, 9999)
    banco.dia(cs, ontem, 10, 5)  # Itaú sem linha ontem
    r = client.get("/financeiro/bancos/saldo-diario", headers=diretoria, params={"dias": 30})
    assert r.status_code == 200, r.text
    dados = r.json()
    assert [x["dia"] for x in dados] == [ontem.isoformat(), hoje.isoformat()]
    assert dados[1]["bancos"]["Santander"] == 150 and dados[1]["bancos"]["Itaú"] == 200
    assert dados[1]["total"] == 350
    # Itaú (com regra) sem linha ontem: total incompleto vai nulo
    assert dados[0]["bancos"] == {"Santander": 15} and dados[0]["total"] is None
    assert "999" not in dados[1]["bancos"]
    assert client.get("/financeiro/bancos/saldo-diario", headers=diretoria,
                      params={"dias": 401}).status_code == 422


def test_extrato_filtra_e_pagina(client, diretoria, banco):
    s = banco.item("Santander")
    c = banco.conta(s, saldo=0, banco="Santander")
    for k in range(60):
        banco.lanc(c, s, date(2026, 10, 1) + timedelta(days=k % 30),
                   -10 if k % 2 else 10, contraparte="Beta SA" if k == 0 else "Alfa Ltda")
    ext = lambda **p: client.get("/financeiro/bancos/extrato", headers=diretoria, params=p).json()  # noqa: E731
    p1, p2 = ext(), ext(pagina=2)
    assert (p1["total"], p1["pagina"], p1["por_pagina"], len(p1["itens"])) == (60, 1, 50, 50)
    assert len(p2["itens"]) == 10
    datas = [x["data"] for x in p1["itens"]]
    assert datas == sorted(datas, reverse=True)
    assert {"data", "banco", "tipo_conta", "descricao", "contraparte_nome", "contraparte_documento",
            "categoria", "classe", "valor_caixa", "status"} == set(p1["itens"][0])
    assert p1["itens"][0]["banco"] == "Santander" and p1["itens"][0]["tipo_conta"] == "BANK"
    saidas = ext(sentido="saida")
    assert saidas["total"] == 30 and all(x["valor_caixa"] < 0 for x in saidas["itens"])
    assert ext(sentido="entrada")["total"] == 30
    assert ext(busca="beta")["total"] == 1
    assert ext(banco="Itaú")["total"] == 0
    assert ext(de="2026-10-29")["total"] == 4
    assert ext(ate="2026-10-01")["total"] == 2
    assert ext(classe="interno")["total"] == 0


def test_quem_nao_e_diretoria_leva_403(client, criar_usuario, login, banco):
    criar_usuario("dono", papel="admin")           # id 1
    criar_usuario("fulano", papel="comum")
    h = login("fulano")
    for rota in ("", "/saldo-diario", "/extrato"):
        assert client.get("/financeiro/bancos" + rota, headers=h).status_code == 403


def test_extrato_ignora_item_antigo_de_banco_reconectado(client, diretoria, banco):
    velho = banco.item("Santander", atualizado=datetime(2026, 11, 1, tzinfo=timezone.utc))
    novo = banco.item("Santander", atualizado=datetime(2026, 12, 2, tzinfo=timezone.utc))
    cv = banco.conta(velho, banco="Santander")
    cn = banco.conta(novo, banco="Santander")
    banco.lanc(cv, velho, date(2026, 10, 5), 11, descricao="Antigo")
    banco.lanc(cn, novo, date(2026, 10, 5), 22, descricao="Novo")
    r = client.get("/financeiro/bancos/extrato", headers=diretoria).json()
    assert r["total"] == 1 and [x["descricao"] for x in r["itens"]] == ["Novo"]


def test_banco_com_regra_sem_saldo_lido_fica_fora_do_total(client, diretoria, banco):
    s = banco.item("Santander")
    banco.conta(s, saldo=None, aplic=0, banco="Santander")
    i = banco.item("Itaú")
    banco.conta(i, tipo="CREDIT", saldo=40, banco="Itaú")  # sem conta corrente
    d = posicao(client, diretoria)
    b = por_nome(d)
    assert b["Santander"]["disponivel"] is None and b["Santander"]["total"] is None
    assert b["Itaú"]["disponivel"] is None and b["Itaú"]["total"] is None
    assert sorted(d["totais"]["bancos_fora_do_total"]) == ["Itaú", "Santander"]
    assert d["totais"]["posicao_liquida"] == 0


def test_zero_real_nao_vira_nulo(client, diretoria, banco):
    s = banco.item("Santander")
    banco.conta(s, saldo=1, aplic=0, banco="Santander", cheque_especial_limite=0,
                cheque_especial_usado=0)
    banco.conta(s, tipo="CREDIT", saldo=0, banco="Santander", cartao_limite=0)
    b = por_nome(posicao(client, diretoria))["Santander"]
    assert (b["cheque_especial_limite"], b["cheque_especial_usado"], b["cartao_limite"]) == (0, 0, 0)


def test_item_novo_sem_conta_nao_substitui_o_que_tem_contas(client, diretoria, banco):
    bom = banco.item("Santander", atualizado=datetime(2026, 11, 1, tzinfo=timezone.utc))
    banco.conta(bom, saldo=10, aplic=0, banco="Santander")
    banco.item("Santander", atualizado=datetime(2026, 12, 5, tzinfo=timezone.utc))  # sem conta
    d = posicao(client, diretoria)
    assert d["totais"]["disponivel"] == 10
    assert por_nome(d)["Santander"]["conectado"] is True


def test_desatualizado_por_status_por_idade_e_em_dia(client, diretoria, banco):
    agora = datetime.now(timezone.utc)
    s = banco.item("Santander", atualizado=agora - timedelta(hours=40))
    banco.conta(s, saldo=1, aplic=0, banco="Santander")
    i = banco.item("Itaú", atualizado=agora - timedelta(hours=1), status="LOGIN_ERROR")
    banco.conta(i, saldo=1, banco="Itaú")
    b = banco.item("Bradesco", atualizado=agora - timedelta(hours=2))
    banco.conta(b, saldo=1, banco="Bradesco")
    d = posicao(client, diretoria)
    n = por_nome(d)
    assert n["Santander"]["desatualizado"] is True
    assert n["Itaú"]["desatualizado"] is True
    assert n["Bradesco"]["desatualizado"] is False
    # o topo mostra a data do mais velho, não a do mais novo
    assert datetime.fromisoformat(d["atualizado_em"]) == agora - timedelta(hours=40)


def test_banco_sem_atualizacao_registrada_e_desatualizado(client, diretoria, banco, engine):
    s = banco.item("Santander")
    banco.conta(s, saldo=1, aplic=0, banco="Santander")
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.pluggy_itens SET atualizado_na_pluggy = NULL"))
    assert por_nome(posicao(client, diretoria))["Santander"]["desatualizado"] is True


def test_sem_conta_de_cartao_fatura_e_nula_e_total_igual(client, diretoria, banco):
    s = banco.item("Santander")
    banco.conta(s, saldo=100, aplic=0, banco="Santander")
    d = posicao(client, diretoria)
    assert por_nome(d)["Santander"]["cartao_fatura"] is None
    assert d["totais"]["faturas"] == 0 and d["totais"]["posicao_liquida"] == 100


def test_saldo_diario_com_saldo_nulo_zera_o_total_do_dia(client, diretoria, banco):
    s = banco.item("Santander")
    cs = banco.conta(s, saldo=0, banco="Santander")
    i = banco.item("Itaú")
    ci = banco.conta(i, saldo=0, banco="Itaú")
    hoje = date.today()
    ontem = hoje - timedelta(days=1)
    banco.dia(cs, ontem, 100, 0); banco.dia(ci, ontem, 50)
    banco.dia(cs, hoje, 100, 0); banco.dia(ci, hoje, None)
    r = client.get("/financeiro/bancos/saldo-diario", headers=diretoria).json()
    por_dia = {x["dia"]: x for x in r}
    assert por_dia[ontem.isoformat()]["total"] == 150
    assert por_dia[hoje.isoformat()]["total"] is None
    assert "Itaú" not in por_dia[hoje.isoformat()]["bancos"]


def test_saldo_diario_foto_da_conta_vigente_vence_a_do_item_velho(client, diretoria, banco):
    # Item velho NÃO removido segue sincronizando e grava foto do mesmo dia com lido_em
    # mais recente: a da conta vigente (item escolhido) é que vale.
    velho = banco.item("Santander", atualizado=datetime(2026, 11, 1, tzinfo=timezone.utc))
    cv = banco.conta(velho, saldo=0, banco="Santander", numero="1234")
    novo = banco.item("Santander", atualizado=datetime(2026, 12, 2, tzinfo=timezone.utc))
    cn = banco.conta(novo, saldo=0, banco="Santander", numero="1234")
    hoje = date.today()
    banco.dia(cn, hoje, 10, 0, lido_em=datetime(2026, 12, 8, 10, tzinfo=timezone.utc))
    banco.dia(cv, hoje, 999, 0, lido_em=datetime(2026, 12, 8, 20, tzinfo=timezone.utc))
    r = client.get("/financeiro/bancos/saldo-diario", headers=diretoria).json()
    assert r[-1]["bancos"] == {"Santander": 10} and r[-1]["total"] == 10


def test_saldo_diario_banco_so_vale_com_foto_de_toda_conta_vigente(client, diretoria, banco):
    b = banco.item("Bradesco")
    cc = banco.conta(b, saldo=0, banco="Bradesco", numero="111", subtipo="CHECKING_ACCOUNT")
    cp = banco.conta(b, saldo=0, banco="Bradesco", numero="222", subtipo="SAVINGS_ACCOUNT")
    hoje = date.today()
    ontem = hoje - timedelta(days=1)
    banco.dia(cc, ontem, 30, 0); banco.dia(cp, ontem, 5, 0)
    banco.dia(cc, hoje, 30, 0)  # poupança sem foto hoje
    r = client.get("/financeiro/bancos/saldo-diario", headers=diretoria).json()
    por_dia = {x["dia"]: x for x in r}
    assert por_dia[ontem.isoformat()]["total"] == 35
    assert por_dia[hoje.isoformat()]["bancos"] == {} and por_dia[hoje.isoformat()]["total"] is None
