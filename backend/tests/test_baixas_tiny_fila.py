"""Fila com parâmetros e registro `operacao.baixas_tiny` (migration 024)."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.conftest import RAIZ


@pytest.fixture(scope="module", autouse=True)
def schema_operacao(engine):
    """Aplica as migrations 012, 022 e 024 de verdade."""
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS operacao CASCADE"))
        conn.execute(text("CREATE SCHEMA operacao"))
        conn.execute(text("CREATE TABLE operacao.execucoes_job (id bigserial PRIMARY KEY,"
            " job text, fim timestamptz, resultado text)"))
        conn.execute(text(
            "DO $$ BEGIN"
            " IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dbt')"
            " THEN CREATE ROLE dbt; END IF;"
            " END $$"
        ))
    raw = engine.raw_connection()
    try:
        for nome in ("012_pedidos_de_atualizacao.sql", "022_pedidos_por_tipo.sql",
                     "024_baixas_tiny.sql"):
            raw.cursor().execute((RAIZ / "migrations" / nome).read_text())
            raw.commit()
    finally:
        raw.close()


@pytest.fixture(autouse=True)
def limpo(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE operacao.baixas_tiny, operacao.pedidos_atualizacao "
                          "RESTART IDENTITY CASCADE"))


@pytest.fixture
def db():
    from app.models.database import SessionLocal
    sessao = SessionLocal()
    try:
        yield sessao
    finally:
        sessao.close()


def test_baixar_receber_e_tipo_valido(db):
    from app.services import pedidos_atualizacao as fila
    pedido = fila.pedir(db, "chefe", "baixar_receber", {"titulos": [1, 2]})
    assert pedido["tipo"] == "baixar_receber"
    assert pedido["parametros"] == {"titulos": [1, 2]}


def test_parametros_le_do_pedido(db):
    from app.services import pedidos_atualizacao as fila
    pedido = fila.pedir(db, "chefe", "baixar_receber", {"titulos": [7]})
    assert fila.parametros(db, pedido["id"]) == {"titulos": [7]}
    assert fila.parametros(db, 999) is None
    sem = fila.pedir(db, "chefe", "completa")
    assert sem["parametros"] is None
    assert fila.parametros(db, sem["id"]) is None


def test_um_aberto_por_tipo_vale_para_baixar_receber(db):
    from app.services import pedidos_atualizacao as fila
    fila.pedir(db, "chefe", "baixar_receber", {"titulos": [1]})
    with pytest.raises(fila.PedidoEmAndamento):
        fila.pedir(db, "chefe", "baixar_receber", {"titulos": [2]})


def test_cli_pegar_baixar_receber(db, capsys):
    from app.jobs.pedido_atualizacao import main
    from app.services import pedidos_atualizacao as fila
    pedido = fila.pedir(db, "chefe", "baixar_receber", {"titulos": [1]})
    assert main(["pegar", "--tipo", "baixar_receber"]) == 0
    assert capsys.readouterr().out.strip() == str(pedido["id"])


_INSERT = ("INSERT INTO operacao.baixas_tiny (titulo_id, id_tiny, valor, resultado)"
           " VALUES (:t, 'x', 10, :r)")


def test_indice_impede_duas_baixas_do_mesmo_titulo(engine):
    with engine.begin() as conn:
        conn.execute(text(_INSERT), {"t": 5, "r": "baixado"})
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(text(_INSERT), {"t": 5, "r": "baixado"})
    # tentativa que falhou não trava a próxima
    with engine.begin() as conn:
        conn.execute(text(_INSERT), {"t": 5, "r": "erro"})
        conn.execute(text(_INSERT), {"t": 6, "r": "erro"})
        conn.execute(text(_INSERT), {"t": 6, "r": "erro"})
