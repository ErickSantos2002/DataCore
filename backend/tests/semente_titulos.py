"""Títulos mínimos (`tiny.contas_receber` e `tiny.contas_pagar`) para a conciliação.

Só as colunas que o job lê, com os tipos de produção. Dados fictícios — repo público.
"""
from datetime import date
from itertools import count

import pytest
from sqlalchemy import text

from tests.semente_contas import DDL as DDL_RECEBER
from tests.test_pluggy_sincronizacao import _aplicar, base_limpa, migration_018  # noqa: F401

_ids = count(1)

DDL_PAGAR = """
CREATE TABLE tiny.contas_pagar (
    id bigserial PRIMARY KEY,
    id_tiny bigint UNIQUE NOT NULL,
    data_emissao date NOT NULL,
    vencimento date NOT NULL,
    valor numeric(15,2) NOT NULL,
    saldo numeric(15,2) NOT NULL,
    situacao varchar(50),
    liquidacao date,
    ocorrencia char(1) NOT NULL DEFAULT 'U',
    cliente_nome varchar(150) NOT NULL,
    cliente_cpf_cnpj varchar(18),
    nro_documento varchar(30),
    historico varchar(300),
    categoria varchar(500),
    excluida_na_origem_em timestamp
)
"""


@pytest.fixture(scope="module")
def migration_019(engine, migration_018):  # noqa: F811
    _aplicar(engine, "019_conciliacao.sql")
    _aplicar(engine, "021_conciliacao_p3_p4.sql")  # critérios P3 e P4
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS tiny.contas_receber, tiny.contas_pagar"))
        conn.execute(text(DDL_RECEBER))
        conn.execute(text(DDL_PAGAR))
    yield
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS tiny.contas_receber, tiny.contas_pagar"))


@pytest.fixture
def titulos(engine, migration_019):
    """`titulos.receber(...)` / `titulos.pagar(...)` inserem um título e devolvem o id."""
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE tiny.contas_receber, tiny.contas_pagar RESTART IDENTITY"))
        conn.execute(text(
            "TRUNCATE operacao.conciliacao_rodadas, operacao.conciliacao_casamentos"
            " RESTART IDENTITY CASCADE"))

    class F:
        def receber(self, valor, vencimento, doc="11111111000111", situacao="aberto",
                    liquidacao=None, excluida=False, emissao=None, categoria=None):
            return self._inserir("contas_receber", "data", valor, vencimento, doc, situacao,
                                 liquidacao, excluida, emissao, categoria)

        def pagar(self, valor, vencimento, doc="22222222000122", situacao="aberto",
                  liquidacao=None, excluida=False, emissao=None, categoria=None):
            return self._inserir("contas_pagar", "data_emissao", valor, vencimento, doc,
                                 situacao, liquidacao, excluida, emissao, categoria)

        def _inserir(self, tabela, col_emissao, valor, vencimento, doc, situacao,
                     liquidacao, excluida, emissao, categoria):
            with engine.begin() as conn:
                return conn.execute(text(
                    f"INSERT INTO tiny.{tabela} (id_tiny, {col_emissao}, vencimento, valor, saldo,"
                    " situacao, liquidacao, cliente_nome, cliente_cpf_cnpj, excluida_na_origem_em,"
                    " categoria)"
                    " VALUES (:i, :e, :v, :valor, :valor, :s, :l, 'Empresa Teste', :d, :x, :cat)"
                    " RETURNING id"),
                    {"i": 900000 + next(_ids), "e": emissao or vencimento, "v": vencimento,
                     "valor": valor, "s": situacao, "l": liquidacao, "d": doc,
                     "x": date.today() if excluida else None, "cat": categoria}).scalar_one()
    return F()
