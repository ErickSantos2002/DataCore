"""Fila de cobrança do dia: quem cobrar hoje, por quê, até 15 empresas.

Spec: docs/superpowers/specs/2026-12-08-fila-e-semana-design.md
Dados fictícios — repo público.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.semente_conciliacao import conciliacao_pronta, limpar_conciliacao, pagar_no_banco  # noqa: F401
from tests.semente_contas import contas, tabela_contas  # noqa: F401
from tests.test_inadimplencia_migracao import rodar_migracao
from tests.test_pluggy_sincronizacao import migration_018  # noqa: F401

# Uma quarta-feira fixa: o último dia útil é a terça (ontem).
QUARTA = date(2026, 12, 9)
SEGUNDA = date(2026, 12, 7)


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine, conciliacao_pronta):  # noqa: F811
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS tiny.configuracoes ("
            " id serial PRIMARY KEY, chave varchar NOT NULL UNIQUE, valor varchar NOT NULL)"))
    rodar_migracao(engine, "013_cobranca.sql")
    rodar_migracao(engine, "014_cobranca_anexos.sql")


@pytest.fixture(autouse=True)
def limpa(engine):
    limpar_conciliacao(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE tiny.cobranca_eventos, tiny.cobranca_ciclos,"
                          " tiny.cobranca_empresas RESTART IDENTITY CASCADE"))
    yield
    limpar_conciliacao(engine)


@pytest.fixture
def db(engine):
    with Session(engine) as sessao:
        yield sessao
        sessao.rollback()


def ciclo(engine, empresa, status, *, promessa=None, contato_ha=None, hoje=QUARTA):
    contato = None
    if contato_ha is not None:
        contato = datetime.combine(hoje - timedelta(days=contato_ha), datetime.min.time(), timezone.utc)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO tiny.cobranca_ciclos (empresa, status, promessa_data, aberto_por, ultimo_contato_em)"
            " VALUES (:e, :s, :p, 'teste', :c)"), {"e": empresa, "s": status, "p": promessa, "c": contato})


def _fila(db, hoje=QUARTA):
    from app.core.inadimplencia import fila_do_dia

    return fila_do_dia(db, hoje)


def _motivos(fila):
    return {i.empresa: i.motivo for i in fila.itens}


def test_ultimo_dia_util():
    from app.core.inadimplencia import ultimo_dia_util

    assert ultimo_dia_util(QUARTA) == date(2026, 12, 8)
    assert ultimo_dia_util(SEGUNDA) == date(2026, 12, 4)  # sexta


def test_virou_inadimplente_desde_o_ultimo_dia_util(db, contas):
    contas(nome="Virou", doc="11.111.111/0001-11", venceu_ha=31, valor=500, hoje=QUARTA)
    contas(nome="Ja era", doc="22.222.222/0001-22", venceu_ha=45, valor=900, hoje=QUARTA)
    contas(nome="Ainda atraso", doc="33.333.333/0001-33", venceu_ha=30, valor=700, hoje=QUARTA)
    m = _motivos(_fila(db))
    assert m["11111111000111"] == "virou_inadimplente"
    assert m["22222222000122"] == "sem_contato"
    assert "33333333000133" not in m


def test_na_segunda_pega_o_fim_de_semana(db, contas):
    # sexta tinha 30 dias; segunda tem 33: virou desde o último dia útil
    contas(nome="Fds", doc="11.111.111/0001-11", venceu_ha=33, valor=500, hoje=SEGUNDA)
    assert _motivos(_fila(db, SEGUNDA))["11111111000111"] == "virou_inadimplente"


def test_promessa_vem_antes_e_quebrada_velha_nao(db, contas, engine):
    contas(nome="Grande", doc="11.111.111/0001-11", venceu_ha=60, valor=90000, hoje=QUARTA)
    contas(nome="Promete", doc="22.222.222/0001-22", venceu_ha=60, valor=100, hoje=QUARTA)
    contas(nome="Quebrou", doc="33.333.333/0001-33", venceu_ha=60, valor=200, hoje=QUARTA)
    contas(nome="Quebrou faz tempo", doc="44.444.444/0001-44", venceu_ha=60, valor=300, hoje=QUARTA)
    ciclo(engine, "22222222000122", "promessa", promessa=QUARTA, contato_ha=3)
    ciclo(engine, "33333333000133", "quebrada", promessa=QUARTA - timedelta(days=2), contato_ha=5)
    ciclo(engine, "44444444000144", "quebrada", promessa=QUARTA - timedelta(days=20), contato_ha=25)
    f = _fila(db)
    assert [i.empresa for i in f.itens][:2] == ["22222222000122", "33333333000133"]
    m = _motivos(f)
    assert m["22222222000122"] == "promessa_hoje"
    assert m["33333333000133"] == "promessa_quebrada"
    assert m["44444444000144"] == "sem_contato"
    assert m["11111111000111"] == "sem_contato"


def test_status_que_tiram_da_fila(db, contas, engine):
    for d, status in [("1", "juridico"), ("2", "negociacao"), ("3", "promessa"), ("4", "perda")]:
        contas(nome=status, doc=f"{d * 2}.{d * 3}.{d * 3}/0001-{d * 2}", venceu_ha=60, valor=100, hoje=QUARTA)
        ciclo(engine, d * 8 + "0001" + d * 2, status,
              promessa=QUARTA + timedelta(days=5) if status == "promessa" else None, contato_ha=20)
    contas(nome="Virou no juridico", doc="55.555.555/0001-55", venceu_ha=31, valor=100, hoje=QUARTA)
    ciclo(engine, "55555555000155", "juridico", contato_ha=40)
    assert _fila(db).itens == []


def test_contato_recente_tira_do_sem_contato(db, contas, engine):
    contas(nome="Falei", doc="11.111.111/0001-11", venceu_ha=60, valor=100, hoje=QUARTA)
    ciclo(engine, "11111111000111", "em_contato", contato_ha=3)
    contas(nome="Faz tempo", doc="22.222.222/0001-22", venceu_ha=60, valor=100, hoje=QUARTA)
    ciclo(engine, "22222222000122", "respondeu", contato_ha=10)
    assert _motivos(_fila(db)) == {"22222222000122": "sem_contato"}


def test_limite_de_15_maiores_e_total(db, contas):
    for i in range(20):
        contas(nome=f"Cliente {i}", doc=f"{10 + i:02d}.000.000/0001-00", venceu_ha=60,
               valor=1000 + i, hoje=QUARTA)
    f = _fila(db)
    assert len(f.itens) == 15 and f.total_candidatos == 20
    assert f.itens[0].valor_inadimplente == 1019
    assert f.itens[0].fone and f.itens[0].email
    assert "R$" in f.itens[0].explicacao


def test_pago_no_banco_sai_da_fila(db, contas, engine):
    tid = contas(nome="Pagou", doc="11.111.111/0001-11", venceu_ha=60, valor=100, hoje=QUARTA)
    pagar_no_banco(engine, tid, QUARTA - timedelta(days=2))
    assert _fila(db).itens == []


def test_promessa_de_ontem_antes_do_sincronizar_e_quebrada(db, contas, engine):
    # o job que vira `promessa` em `quebrada` ainda não rodou hoje: não pode sumir da fila
    contas(nome="Prometeu ontem", doc="11.111.111/0001-11", venceu_ha=60, valor=100, hoje=QUARTA)
    ciclo(engine, "11111111000111", "promessa", promessa=QUARTA - timedelta(days=1), contato_ha=3)
    assert _motivos(_fila(db)) == {"11111111000111": "promessa_quebrada"}


def test_nome_vem_do_titulo_com_nome(db, engine, contas):
    contas(nome="Beta Comercio Ltda", doc="44.444.444/0001-44", venceu_ha=80, valor=100, hoje=QUARTA)
    novo = contas(nome="x", doc="44.444.444/0001-44", venceu_ha=40, valor=200, hoje=QUARTA)
    with engine.begin() as conn:
        conn.execute(text("UPDATE tiny.contas_receber SET cliente_nome = '' WHERE id = :i"), {"i": novo})
    itens = _fila(db).itens
    assert [i.nome for i in itens] == ["Beta Comercio Ltda"]


def test_contato_vem_do_aberto_mais_novo(db, engine, contas):
    # emissão = vencimento - 10 dias: o título que vence depois é o mais novo
    velho = contas(nome="Gama Ltda", doc="55.555.555/0001-55", venceu_ha=80, valor=100, hoje=QUARTA)
    novo = contas(nome="Gama Ltda", doc="55.555.555/0001-55", venceu_ha=40, valor=200, hoje=QUARTA)
    with engine.begin() as conn:
        conn.execute(text("UPDATE tiny.contas_receber SET cliente_fone = '(81) 1111-1111',"
                          " cliente_email = 'velho@exemplo.com' WHERE id = :i"), {"i": velho})
        conn.execute(text("UPDATE tiny.contas_receber SET cliente_fone = '(81) 2222-2222',"
                          " cliente_email = 'novo@exemplo.com' WHERE id = :i"), {"i": novo})
    i = _fila(db).itens[0]
    assert (i.fone, i.email) == ("(81) 2222-2222", "novo@exemplo.com")
    with engine.begin() as conn:
        conn.execute(text("UPDATE tiny.contas_receber SET cliente_fone = NULL WHERE id = :i"), {"i": novo})
    i = _fila(db).itens[0]
    assert i.fone is None and i.email == "novo@exemplo.com"


def test_fila_do_dia_traz_grupo(db, contas):
    contas(nome="Alfa - A", doc="11.222.333/0001-81", venceu_ha=60, valor=500, hoje=QUARTA)
    contas(nome="Alfa - B", doc="11.222.333/0002-62", venceu_ha=60, valor=400, hoje=QUARTA)
    contas(nome="Pessoa", doc="000.000.001-91", venceu_ha=60, valor=300, hoje=QUARTA)
    itens = {i.empresa: i for i in _fila(db).itens}
    assert set(itens) == {"11222333000181", "11222333000262", "00000000191"}
    assert itens["11222333000181"].grupo == "11222333"
    assert itens["11222333000181"].cnpjs_no_grupo == 2
    assert itens["11222333000181"].documento == "11.222.333/0001-81"
    assert itens["11222333000262"].documento == "11.222.333/0002-62"
    assert itens["00000000191"].grupo is None and itens["00000000191"].cnpjs_no_grupo == 1
