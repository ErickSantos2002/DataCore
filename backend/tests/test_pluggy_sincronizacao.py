"""Base bancária da Pluggy: migration 018 e, nas próximas tasks, sincronização e job."""
import pytest
from sqlalchemy import inspect, text

TABELAS_018 = ("pluggy_emprestimos, operacao.pluggy_investimentos,"
               " operacao.pluggy_transacoes, operacao.pluggy_saldos_diarios")
TODAS = (TABELAS_018 + ", operacao.pluggy_contas, operacao.pluggy_itens,"
         " operacao.pluggy_eventos")


def _aplicar(engine, arquivo):
    from tests.conftest import RAIZ

    sql = (RAIZ / "migrations" / arquivo).read_text()
    raw = engine.raw_connection()
    try:
        raw.cursor().execute(sql)
        raw.commit()
    finally:
        raw.close()


@pytest.fixture(scope="module")
def migration_018(engine):
    """Aplica a 017 e a 018 de verdade, do zero."""
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS operacao"))
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS operacao.execucoes_job (id bigserial PRIMARY KEY)"))
        conn.execute(text(f"DROP TABLE IF EXISTS operacao.{TODAS} CASCADE"))
    _aplicar(engine, "017_open_finance_pluggy.sql")
    _aplicar(engine, "018_base_bancaria.sql")


@pytest.fixture
def base_limpa(engine, migration_018):
    """Esvazia as tabelas da Pluggy antes de cada teste que grava."""
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE operacao.{TODAS} CASCADE"))


def colunas(engine, tabela):
    return {c["name"] for c in inspect(engine).get_columns(tabela, schema="operacao")}


def test_018_cria_tabelas_e_colunas(engine, migration_018):
    assert {"atualizado_na_pluggy", "proxima_sincronizacao",
            "consentimento_expira"} <= colunas(engine, "pluggy_itens")
    assert {"banco", "aplicacao_automatica", "cheque_especial_limite",
            "cheque_especial_usado", "cartao_limite", "cartao_disponivel",
            "cartao_pagamento_minimo", "cartao_vencimento"} <= colunas(engine, "pluggy_contas")
    assert colunas(engine, "pluggy_saldos_diarios") == {
        "conta_id", "dia", "saldo", "aplicacao_automatica", "lido_em"}
    assert colunas(engine, "pluggy_transacoes") == {
        "transacao_id", "conta_id", "item_id", "data", "valor", "valor_caixa", "tipo",
        "descricao", "descricao_bruta", "categoria", "tipo_operacao", "metodo", "status",
        "contraparte_documento", "contraparte_tipo_documento", "contraparte_nome",
        "classe", "fatura_id", "payload", "lido_em"}
    assert colunas(engine, "pluggy_investimentos") == {
        "investimento_id", "item_id", "tipo", "subtipo", "nome", "emissor", "saldo",
        "taxa", "tipo_taxa", "vencimento", "data_posicao", "payload", "lido_em"}
    assert colunas(engine, "pluggy_emprestimos") == {
        "emprestimo_id", "item_id", "produto", "valor_contratado", "saldo_devedor",
        "parcelas_total", "parcelas_pagas", "vencimento_final", "payload", "lido_em"}
    indices = {i["name"] for i in inspect(engine).get_indexes(
        "pluggy_transacoes", schema="operacao")}
    assert {"pluggy_transacoes_conta_data_idx", "pluggy_transacoes_contraparte_idx"} <= indices


def test_018_e_idempotente(engine, migration_018):
    _aplicar(engine, "018_base_bancaria.sql")
    _aplicar(engine, "018_base_bancaria.sql")
