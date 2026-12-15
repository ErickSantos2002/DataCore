"""Elegibilidade da baixa automática no Tiny. Dados fictícios — repo público."""
import json
from datetime import date

import pytest
from sqlalchemy import text

from app.core.config import settings
from tests.conftest import RAIZ
from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_conciliar_bancos import DOC, extrato, rodar  # noqa: F401
from tests.test_pluggy_sincronizacao import _aplicar, base_limpa, migration_018  # noqa: F401

CHAVE = "Santander|BANK||12345"


@pytest.fixture(scope="module", autouse=True)
def migrations_extras(engine, migration_019):  # noqa: F811
    """A 023 (view `contas_bancarias`) e, de verdade, a 012, a 022 e a 024."""
    with engine.begin() as conn:
        conn.execute(text(
            "DO $$ BEGIN"
            " IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dbt')"
            " THEN CREATE ROLE dbt; END IF;"
            " END $$"))
        conn.execute(text("DROP TABLE IF EXISTS operacao.baixas_tiny,"
                          " operacao.pedidos_atualizacao CASCADE"))
    _aplicar(engine, "023_contas_bancarias.sql")
    for nome in ("012_pedidos_de_atualizacao.sql", "022_pedidos_por_tipo.sql",
                 "024_baixas_tiny.sql"):
        _aplicar(engine, nome)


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
def db():
    from app.models.database import SessionLocal
    with SessionLocal() as sessao:
        yield sessao


@pytest.fixture
def conta(engine, extrato):  # noqa: F811
    """Item Santander com conta BANK de número conhecido (chave `CHAVE`)."""
    item = extrato.item("Santander")
    cid = extrato.conta(item)
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.pluggy_contas SET numero = '12345' WHERE conta_id = :c"),
                  {"c": cid})
    return extrato, item, cid


def casar(conta, titulos, valor=1500, dia=date(2026, 12, 1), situacao="aberto"):  # noqa: F811
    extrato_, item, cid = conta
    t = extrato_.lanc(cid, item, dia, valor)
    tit = titulos.receber(valor, dia, situacao=situacao)
    return t, tit


def test_forte_aberto_entra_com_conta_destino(conta, titulos, db, mapa, engine):  # noqa: F811
    from app.core import baixa_tiny
    t, tit = casar(conta, titulos)
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET nro_documento = '123/01',"
                       " historico = 'Ref. a NF nº 1' WHERE id = :i"), {"i": tit})
    rodar()
    [e] = baixa_tiny.elegiveis(db)
    assert (e.titulo_id, e.transacao_id, e.criterio) == (tit, t, "R1")
    with engine.connect() as c:
        id_tiny = c.execute(text("SELECT id_tiny FROM tiny.contas_receber WHERE id = :i"),
                            {"i": tit}).scalar_one()
    assert e.id_tiny == str(id_tiny) and e.id_tiny != str(tit)
    assert (e.nome, e.documento, e.numero) == ("Empresa Teste", DOC, "123/01")
    assert (e.valor, e.vencimento, e.historico) == (1500, date(2026, 12, 1), "Ref. a NF nº 1")
    assert e.data_movimento == date(2026, 12, 1)
    assert (e.banco, e.conta_chave, e.conta_destino) == ("Santander", CHAVE, "Santander Empresa")


def test_provavel_fica_fora(conta, titulos, db, mapa, engine):  # noqa: F811
    from app.core import baixa_tiny
    casar(conta, titulos)
    rodar()
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.conciliacao_casamentos SET forca = 'provavel'"))
    assert baixa_tiny.elegiveis(db) == []


def test_parcial_fica_fora(conta, titulos, db, mapa):  # noqa: F811
    from app.core import baixa_tiny
    casar(conta, titulos, situacao="parcial")
    rodar()
    assert baixa_tiny.elegiveis(db) == []


def test_pago_fica_fora(conta, titulos, db, mapa):  # noqa: F811
    from app.core import baixa_tiny
    casar(conta, titulos, situacao="pago")
    rodar()
    assert baixa_tiny.elegiveis(db) == []


def test_ja_baixado_fica_fora(conta, titulos, db, mapa, engine):  # noqa: F811
    from app.core import baixa_tiny
    _, tit = casar(conta, titulos)
    rodar()
    assert len(baixa_tiny.elegiveis(db)) == 1
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.baixas_tiny (titulo_id, id_tiny, valor, resultado)"
                       " VALUES (:i, '1', 1500, 'baixado')"), {"i": tit})
    assert baixa_tiny.elegiveis(db) == []


def test_tentativa_com_erro_nao_tira_da_lista(conta, titulos, db, mapa, engine):  # noqa: F811
    from app.core import baixa_tiny
    _, tit = casar(conta, titulos)
    rodar()
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.baixas_tiny (titulo_id, id_tiny, valor, resultado)"
                       " VALUES (:i, '1', 1500, 'erro')"), {"i": tit})
    assert len(baixa_tiny.elegiveis(db)) == 1


def test_conta_sem_mapa_vem_sem_destino(conta, titulos, db, monkeypatch):  # noqa: F811
    from app.core import baixa_tiny
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA", json.dumps({"outra|chave": "X"}))
    casar(conta, titulos)
    rodar()
    [e] = baixa_tiny.elegiveis(db)
    assert e.conta_destino is None and e.conta_chave == CHAVE


def test_filtra_por_ids(conta, titulos, db, mapa):  # noqa: F811
    from app.core import baixa_tiny
    extrato_, item, cid = conta
    extrato_.lanc(cid, item, date(2026, 12, 1), 1500)
    extrato_.lanc(cid, item, date(2026, 12, 2), 700)
    a = titulos.receber(1500, date(2026, 12, 1))
    b = titulos.receber(700, date(2026, 12, 2))
    rodar()
    todos = baixa_tiny.elegiveis(db)
    assert [e.titulo_id for e in todos] == [a, b]  # valor desc
    assert [e.titulo_id for e in baixa_tiny.elegiveis(db, [b])] == [b]
    assert baixa_tiny.elegiveis(db, []) == []


def test_mapa_invalido_vira_vazio(monkeypatch):
    from app.core import baixa_tiny
    for valor in (None, "", "isto não é json", "[1, 2]"):
        monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA", valor)
        assert baixa_tiny.mapa_de_contas() == {}
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA", '{"a|b": "Conta A"}')
    assert baixa_tiny.mapa_de_contas() == {"a|b": "Conta A"}


def test_texto_do_modelo_nao_vale_como_conta(monkeypatch):
    """15/12/2026: a variável foi colada no EasyPanel com o modelo sem preencher, e os 73
    títulos apareceram prontos para baixar com conta "NOME DA CONTA NO TINY"."""
    from app.core import baixa_tiny
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA",
                        '{"a|b": "NOME DA CONTA NO TINY", "c|d": "  nome da conta no tiny ",'
                        ' "e|f": "Conta E", "g|h": "   "}')
    assert baixa_tiny.mapa_de_contas() == {"e|f": "Conta E"}


def test_valor_do_titulo_mudou_depois_da_rodada_fica_fora(conta, titulos, db, mapa, engine):  # noqa: F811
    from app.core import baixa_tiny
    _, tit = casar(conta, titulos)
    rodar()
    assert len(baixa_tiny.elegiveis(db)) == 1
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET valor = 1600 WHERE id = :i"), {"i": tit})
    assert baixa_tiny.elegiveis(db) == []


def test_rodada_velha_fica_fora(conta, titulos, db, mapa, engine):  # noqa: F811
    from app.core import baixa_tiny
    casar(conta, titulos)
    rodar()
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.conciliacao_rodadas"
                       " SET iniciada_em = now() - interval '4 days'"))
    assert baixa_tiny.elegiveis(db) == []


def test_socio_fica_fora(conta, titulos, db, mapa, monkeypatch):  # noqa: F811
    from app.core import baixa_tiny
    casar(conta, titulos)
    rodar()
    monkeypatch.setattr(settings, "SOCIOS_DOCUMENTOS", DOC)
    assert baixa_tiny.elegiveis(db) == []


def test_movimento_fora_do_universo_fica_fora(conta, titulos, db, mapa, engine):  # noqa: F811
    from app.core import baixa_tiny
    t, _ = casar(conta, titulos)
    rodar()
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.pluggy_transacoes SET classe = 'interno'"
                       " WHERE transacao_id = :t"), {"t": t})
    assert baixa_tiny.elegiveis(db) == []
