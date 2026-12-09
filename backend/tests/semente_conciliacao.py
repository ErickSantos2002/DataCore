"""Casamentos da conciliação prontos para os testes da Inadimplência.

`pagar_no_banco` grava o mínimo que o `SQL_BASE` lê: item, conta e transação da Pluggy,
uma rodada e o casamento do título a receber. Dados fictícios — repo público.
"""
from datetime import date, datetime, timedelta, timezone
from itertools import count
from uuid import uuid4
from typing import Optional

import pytest
from sqlalchemy import text

from tests.test_pluggy_sincronizacao import TODAS, _aplicar, migration_018  # noqa: F401

_n = count(1)


@pytest.fixture(scope="module")
def conciliacao_pronta(engine, migration_018):  # noqa: F811
    """Tabelas da Pluggy (018) e da conciliação (019), vazias. Não mexe nos títulos."""
    _aplicar(engine, "019_conciliacao.sql")
    # `pagos-no-banco` lê `fim`/`contagens` (frescor do Tiny); a `execucoes_job` dos testes
    # costuma ser só o esqueleto com `id`, criado para copiar o dono nas migrations.
    with engine.begin() as c:
        for coluna, tipo in (("job", "text"), ("fim", "timestamptz"), ("resultado", "text"),
                             ("contagens", "jsonb NOT NULL DEFAULT '{}'::jsonb")):
            c.execute(text(f"ALTER TABLE operacao.execucoes_job ADD COLUMN IF NOT EXISTS {coluna} {tipo}"))
    limpar_conciliacao(engine)


def limpar_conciliacao(engine) -> None:
    with engine.begin() as c:
        c.execute(text("TRUNCATE operacao.conciliacao_rodadas, operacao.conciliacao_casamentos"
                       " RESTART IDENTITY CASCADE"))
        c.execute(text(f"TRUNCATE operacao.{TODAS} CASCADE"))


def _rodada(c, ha_dias: int) -> int:
    quando = datetime.now(timezone.utc) - timedelta(days=ha_dias)
    existente = c.execute(text(
        "SELECT id FROM operacao.conciliacao_rodadas"
        " WHERE abs(extract(epoch FROM iniciada_em - :q)) < 3600 ORDER BY id LIMIT 1"),
        {"q": quando}).scalar()
    if existente:
        return existente
    return c.execute(text(
        "INSERT INTO operacao.conciliacao_rodadas (iniciada_em, qualidade)"
        " VALUES (:q, '{}') RETURNING id"), {"q": quando}).scalar_one()


def pagar_no_banco(engine, titulo_id: int, data: date, *, forca: str = "forte",
                   criterio: str = "R1", rodada_ha_dias: int = 0, com_movimento: bool = True,
                   banco: str = "Santander", valor: Optional[float] = None) -> str:
    """Casa o título a receber com uma entrada no extrato em `data`. Devolve o transacao_id."""
    i = next(_n)
    item, conta, transacao = str(uuid4()), f"conta-cb-{i}", f"tr-cb-{i}"
    with engine.begin() as c:
        valor_titulo = c.execute(text("SELECT valor FROM tiny.contas_receber WHERE id = :i"),
                                 {"i": titulo_id}).scalar_one()
        valor = valor if valor is not None else float(valor_titulo)
        if com_movimento:
            c.execute(text("INSERT INTO operacao.pluggy_itens (item_id, banco, status)"
                           " VALUES (:i, :b, 'UPDATED')"), {"i": item, "b": banco})
            c.execute(text("INSERT INTO operacao.pluggy_contas (conta_id, item_id, nome, tipo, saldo)"
                           " VALUES (:c, :i, 'Conta', 'BANK', 0)"), {"c": conta, "i": item})
            c.execute(text(
                "INSERT INTO operacao.pluggy_transacoes (transacao_id, conta_id, item_id, data,"
                " valor, valor_caixa, descricao, contraparte_nome, classe, status, payload)"
                " VALUES (:t, :c, :i, :d, :v, :v, 'TED RECEBIDA', 'CLIENTE FICTICIO', 'externo',"
                " 'POSTED', '{}')"),
                {"t": transacao, "c": conta, "i": item, "d": data, "v": valor})
        rodada = _rodada(c, rodada_ha_dias)
        c.execute(text(
            "INSERT INTO operacao.conciliacao_casamentos (rodada_id, transacao_id, lado, titulo_id,"
            " forca, criterio, valor_movimento, valor_titulo)"
            " VALUES (:r, :t, 'receber', :ti, :f, :cr, :vm, :vt)"),
            {"r": rodada, "t": transacao, "ti": titulo_id, "f": forca, "cr": criterio,
             "vm": valor, "vt": valor_titulo})
    return transacao
