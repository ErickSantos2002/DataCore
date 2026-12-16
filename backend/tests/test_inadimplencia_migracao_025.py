"""Migração 025: os ciclos abertos pela raiz do CNPJ são encerrados como `migrado`.

Roda o mesmo SQL que vai para a VPS, duas vezes, para provar que é idempotente.
"""
import pytest
from sqlalchemy import text

from tests.test_inadimplencia_migracao import rodar_migracao


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine):
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS tiny.configuracoes ("
            " id serial PRIMARY KEY, chave varchar NOT NULL UNIQUE, valor varchar NOT NULL)"))
    rodar_migracao(engine, "013_cobranca.sql")
    rodar_migracao(engine, "014_cobranca_anexos.sql")


@pytest.fixture(autouse=True)
def limpa(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE tiny.cobranca_eventos, tiny.cobranca_ciclos, tiny.cobranca_empresas"
                          " RESTART IDENTITY CASCADE"))


def _abrir(engine, empresa, status, encerrado=False):
    with engine.begin() as conn:
        return conn.execute(text(
            "INSERT INTO tiny.cobranca_ciclos (empresa, status, aberto_por, encerrado_em)"
            " VALUES (:e, :s, 'teste', CASE WHEN :enc THEN now() - interval '1 day' END) RETURNING id"
        ), {"e": empresa, "s": status, "enc": encerrado}).scalar_one()


def test_migration_025_encerra_ciclos_de_raiz(engine):
    from app.services.cobranca import SISTEMA

    raiz = _abrir(engine, "11222333", "respondeu")
    cnpj = _abrir(engine, "11222333000181", "em_contato")
    rodar_migracao(engine, "025_cobranca_por_cnpj.sql")
    rodar_migracao(engine, "025_cobranca_por_cnpj.sql")  # de novo: nada muda
    with engine.connect() as conn:
        ciclos = {i: (s, f) for i, s, f in conn.execute(text(
            "SELECT id, status, encerrado_em IS NOT NULL FROM tiny.cobranca_ciclos"))}
        eventos = conn.execute(text(
            "SELECT ciclo_id, tipo, registrado_por, status_anterior, status_novo, anotacao"
            " FROM tiny.cobranca_eventos")).all()
    assert ciclos[raiz] == ("migrado", True)
    assert ciclos[cnpj] == ("em_contato", False)
    assert eventos == [(raiz, "sistema", SISTEMA, "respondeu", "migrado",
                        "Cobrança passou a ser por CNPJ; o histórico segue visível em cada filial.")]


def test_migration_025_nao_mexe_em_ciclo_de_raiz_ja_encerrado(engine):
    velho = _abrir(engine, "11222333", "pago", encerrado=True)
    rodar_migracao(engine, "025_cobranca_por_cnpj.sql")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT status FROM tiny.cobranca_ciclos WHERE id = :i"),
                            {"i": velho}).scalar() == "pago"
        assert conn.execute(text("SELECT count(*) FROM tiny.cobranca_eventos")).scalar() == 0
