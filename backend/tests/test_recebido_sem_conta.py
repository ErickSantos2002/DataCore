"""GET /contas_receber/recebido-sem-conta: entradas de cliente no banco sem conta a receber no Tiny.

Mesma fonte do "Lançar no Tiny" (`gold.banco_sem_tiny`), recortada no lado `receber` e na
natureza `cliente`. Dados fictícios — repo público.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from tests.test_lancar_no_tiny import (  # noqa: F401
    RODADA, db, gold_banco_sem_tiny, mov, pessoas,
)
from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

URL = "/contas_receber/recebido-sem-conta"


def _lista(db, prioridades=("alta", "media")):
    from app.core.recebido_sem_conta import recebido_sem_conta

    return recebido_sem_conta(db, prioridades=list(prioridades))


def _ids(entradas):
    return [e.transacao_id for e in entradas]


def test_so_receber_cliente_desde_outubro(db, mov):
    entra = mov(lado="receber", natureza="cliente")
    mov(lado="receber", natureza="cobranca_boleto")
    mov(lado="pagar", natureza="cliente")
    mov(lado="receber", natureza="cliente", data=date(2026, 9, 30))
    r = _lista(db)
    assert _ids(r.receber) == [entra]
    assert r.talvez_lancadas == []


def test_padrao_alta_e_media(db, mov):
    alta = mov(lado="receber", natureza="cliente", prioridade="alta", valor=12000)
    media = mov(lado="receber", natureza="cliente", prioridade="media")
    mov(lado="receber", natureza="cliente", prioridade="baixa", valor=50)
    assert set(_ids(_lista(db).receber)) == {alta, media}


def test_inclui_baixa_quando_pedido(db, mov):
    mov(lado="receber", natureza="cliente", prioridade="alta", valor=12000)
    baixa = mov(lado="receber", natureza="cliente", prioridade="baixa", valor=50)
    assert _ids(_lista(db, prioridades=["baixa"]).receber) == [baixa]
    assert len(_lista(db, prioridades=["alta", "media", "baixa"]).receber) == 2


def test_provavel_vai_para_talvez_lancadas_com_cliente(db, mov, titulos, engine):  # noqa: F811
    tit = titulos.receber(1499.99, date(2026, 11, 12))
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET cliente_nome = 'CLIENTE FICTICIO' WHERE id = :i"),
                  {"i": tit})
    talvez = mov(lado="receber", natureza="cliente", titulo=tit)
    sem = mov(lado="receber", natureza="cliente")
    r = _lista(db)
    assert _ids(r.receber) == [sem]
    [e] = r.talvez_lancadas
    assert e.transacao_id == talvez
    assert e.titulo_provavel.model_dump() == {
        "id": tit, "valor": 1499.99, "vencimento": date(2026, 11, 12), "cliente": "CLIENTE FICTICIO"}
    assert r.receber[0].titulo_provavel is None


def test_totais_so_de_receber_uma_linha_por_prioridade_pedida(db, mov, titulos):  # noqa: F811
    mov(lado="receber", natureza="cliente", prioridade="alta", valor=12000)
    mov(lado="receber", natureza="cliente", prioridade="alta", valor=20000)
    mov(lado="receber", natureza="cliente", prioridade="media", valor=1500)
    mov(lado="receber", natureza="cliente", prioridade="media", valor=2000,
        titulo=titulos.receber(2000, date(2026, 11, 10)))
    mov(lado="pagar", prioridade="alta", valor=99999)
    r = _lista(db)
    assert [t.model_dump() for t in r.totais] == [
        {"prioridade": "alta", "quantidade": 2, "valor": 32000},
        {"prioridade": "media", "quantidade": 1, "valor": 1500},
    ]
    r = _lista(db, prioridades=["baixa", "alta"])
    assert [t.model_dump() for t in r.totais] == [
        {"prioridade": "alta", "quantidade": 2, "valor": 32000},
        {"prioridade": "baixa", "quantidade": 0, "valor": 0},
    ]


def test_rodada_e_a_do_gold(db, mov, engine):
    mov(lado="pagar", rodada=RODADA)
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.conciliacao_rodadas (iniciada_em, qualidade)"
                       " VALUES (:r, '{}')"), {"r": RODADA + timedelta(hours=8)})
    r = _lista(db)
    assert r.receber == [] and r.conciliacao_rodada_em == RODADA


def test_rota_financeiro_passa_vendas_leva_403(client, pessoas, mov):
    t = mov(lado="receber", natureza="cliente", prioridade="alta", valor=12000,
            contraparte="CLIENTE FICTICIO")
    r = client.get(URL, headers=pessoas["financeiro"])
    assert r.status_code == 200, r.text
    j = r.json()
    assert set(j) == {"receber", "talvez_lancadas", "totais", "conciliacao_rodada_em", "bancos_parados"}
    [e] = j["receber"]
    assert e["transacao_id"] == t and e["valor"] == 12000 and e["natureza"] == "cliente"
    assert client.get(URL, headers=pessoas["vendas"]).status_code == 403


def test_rota_prioridade_invalida_422(client, pessoas, mov):
    h = pessoas["financeiro"]
    r = client.get(URL, headers=h, params={"prioridade": "urgente"})
    assert r.status_code == 422
    assert "`prioridade` deve ser uma de: alta, media, baixa." in r.text
    assert client.get(URL, headers=h, params={"prioridade": ["baixa"]}).status_code == 200
