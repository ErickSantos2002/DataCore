"""Confiabilidade da conciliação e da baixa (`GET /financeiro/conciliacao/qualidade`).

Entrega 7 do plano de 15/12/2026: a qualidade de cada rodada e o resultado das baixas por
semana. Só diretoria. Dados fictícios — repo público.
"""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_baixa_tiny_elegiveis import migrations_extras  # noqa: F401
from tests.test_financeiro_bancos import diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401
from tests.test_token_agente import chave_configurada, flag, token  # noqa: F401

URL = "/financeiro/conciliacao/qualidade"


def _lado(casados, movimentos, valor, valor_casado):
    return {"casados": casados, "movimentos": movimentos, "valor": valor,
            "valor_casado": valor_casado, "por_criterio": {"R1": {"qtd": casados, "valor": valor_casado}}}


@pytest.fixture(autouse=True)
def limpo(engine, migrations_extras):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("TRUNCATE operacao.baixas_tiny, operacao.pedidos_atualizacao,"
                       " operacao.conciliacao_rodadas, operacao.conciliacao_casamentos"
                       " RESTART IDENTITY CASCADE"))
    yield
    with engine.begin() as c:
        c.execute(text("TRUNCATE operacao.baixas_tiny, operacao.conciliacao_rodadas,"
                       " operacao.conciliacao_casamentos RESTART IDENTITY CASCADE"))


def _rodada(engine, quando, qualidade):
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.conciliacao_rodadas (iniciada_em, qualidade)"
                       " VALUES (:q, CAST(:j AS jsonb))"), {"q": quando, "j": json.dumps(qualidade)})


_titulo = iter(range(1, 10_000))


def _baixa(engine, resultado, criado_em):
    """Um título por tentativa: o índice único só deixa uma `baixado` por título."""
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.baixas_tiny (titulo_id, id_tiny, valor, resultado, criado_em)"
                       " VALUES (:t, 'x', 100, :r, :c)"),
                  {"t": next(_titulo), "r": resultado, "c": criado_em})


@pytest.fixture
def financeiro(criar_usuario, login, diretoria):  # noqa: F811 — diretoria fica com o id 1
    criar_usuario("ana", papel="financeiro")
    return login("ana")


def test_serie_das_rodadas_em_ordem_e_dentro_da_janela(client, diretoria, engine):  # noqa: F811
    agora = datetime.now(timezone.utc)
    _rodada(engine, agora - timedelta(days=1),
            {"receber": _lado(90, 100, 1000.0, 800.0), "pagar": _lado(40, 50, 500.0, 300.0)})
    _rodada(engine, agora - timedelta(days=8), {"receber": _lado(80, 100, 1000.0, 700.0)})
    _rodada(engine, agora - timedelta(weeks=13), {"receber": _lado(1, 1, 1.0, 1.0)})  # fora
    r = client.get(URL, headers=diretoria)
    assert r.status_code == 200, r.text
    rodadas = r.json()["rodadas"]
    assert len(rodadas) == 2
    velha, nova = rodadas
    assert velha["receber"] == {"casados": 80, "movimentos": 100, "valor": 1000.0, "valor_casado": 700.0}
    assert velha["pagar"] is None
    assert nova["pagar"] == {"casados": 40, "movimentos": 50, "valor": 500.0, "valor_casado": 300.0}
    assert len(client.get(URL, headers=diretoria, params={"semanas": 14}).json()["rodadas"]) == 3


def test_baixas_por_semana_de_sao_paulo(client, diretoria, engine):  # noqa: F811
    hoje = date.today()
    segunda = hoje - timedelta(days=hoje.weekday())
    meio_dia = datetime(segunda.year, segunda.month, segunda.day, 15, tzinfo=timezone.utc)
    _baixa(engine, "baixado", meio_dia)
    _baixa(engine, "baixado", meio_dia)
    _baixa(engine, "erro", meio_dia)
    # 02:00 UTC de segunda ainda é domingo em São Paulo: semana anterior
    _baixa(engine, "divergente", datetime(segunda.year, segunda.month, segunda.day, 2, tzinfo=timezone.utc))
    semanas = client.get(URL, headers=diretoria).json()["baixas"]
    assert semanas == [
        {"semana": str(segunda - timedelta(days=7)), "baixado": 0, "ja_pago_no_tiny": 0,
         "divergente": 1, "erro": 0},
        {"semana": str(segunda), "baixado": 2, "ja_pago_no_tiny": 0, "divergente": 0, "erro": 1},
    ]


def test_vazio(client, diretoria):  # noqa: F811
    assert client.get(URL, headers=diretoria).json() == {"rodadas": [], "baixas": []}


@pytest.mark.parametrize("semanas", [0, 53])
def test_semanas_fora_do_limite(client, diretoria, semanas):  # noqa: F811
    assert client.get(URL, headers=diretoria, params={"semanas": semanas}).status_code == 422


def test_so_diretoria(client, financeiro, criar_usuario, login, flag, chave_configurada):  # noqa: F811
    # ana (id 2) é do financeiro, fora da diretoria: 403 no login e no agente
    assert client.get(URL, headers=financeiro).status_code == 403
    criar_usuario("fulano", papel="comum", email="fulano@healthsafetytech.com")  # id 3: diretoria por id
    assert client.get(URL, headers=token(sub="fulano@healthsafetytech.com")).status_code == 200
