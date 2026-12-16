"""Inadimplência x conciliação: título pago no banco (casamento forte e fresco) conta como quitado.

Spec: docs/superpowers/specs/2026-12-08-cobranca-pela-conciliacao-design.md
Dados fictícios — repo público.
"""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.semente_conciliacao import conciliacao_pronta, limpar_conciliacao, pagar_no_banco  # noqa: F401
from tests.semente_contas import contas, tabela_contas  # noqa: F401
from tests.test_inadimplencia_migracao import rodar_migracao
from tests.test_pluggy_sincronizacao import _aplicar, migration_018  # noqa: F401

HOJE = date.today()
DOC = "22.222.222/0001-22"


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine, conciliacao_pronta):  # noqa: F811
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS tiny.configuracoes ("
            " id serial PRIMARY KEY, chave varchar NOT NULL UNIQUE, valor varchar NOT NULL)"))
    rodar_migracao(engine, "013_cobranca.sql")
    rodar_migracao(engine, "014_cobranca_anexos.sql")
    # `fora_da_baixa_automatica` lê a elegibilidade da baixa (`operacao.baixas_tiny`, 024)
    with engine.begin() as conn:
        conn.execute(text(
            "DO $$ BEGIN"
            " IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dbt')"
            " THEN CREATE ROLE dbt; END IF;"
            " END $$"))
        conn.execute(text("DROP TABLE IF EXISTS operacao.baixas_tiny,"
                          " operacao.pedidos_atualizacao CASCADE"))
    for nome in ("012_pedidos_de_atualizacao.sql", "022_pedidos_por_tipo.sql",
                 "024_baixas_tiny.sql"):
        _aplicar(engine, nome)


@pytest.fixture(autouse=True)
def limpa(engine):
    limpar_conciliacao(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE operacao.baixas_tiny RESTART IDENTITY"))
        conn.execute(text("TRUNCATE tiny.cobranca_eventos, tiny.cobranca_ciclos,"
                          " tiny.cobranca_empresas RESTART IDENTITY CASCADE"))
    yield
    # casamento que sobra aponta para o id 1, 2... e quitaria os títulos do próximo módulo
    limpar_conciliacao(engine)


@pytest.fixture
def db(engine):
    with Session(engine) as sessao:
        yield sessao
        sessao.rollback()


def _pagina(db):
    from app.core.inadimplencia import pagina_de_empresas

    return pagina_de_empresas(db, HOJE, busca=None, status=None, faixa=None, incluir_atraso=False,
                              ordenar_por="valor", direcao="desc", limite=15, offset=0)


def _resumo(db):
    from app.core.inadimplencia import resumo

    return resumo(db, HOJE)


def _t(db, tid):
    from app.core.inadimplencia import SQL_BASE, params_base

    return db.execute(text(SQL_BASE + "SELECT * FROM t WHERE id = :id"),
                      {**params_base(HOJE), "id": tid}).mappings().one()


def _safra(db):
    from app.core.inadimplencia import SQL_BASE, SQL_SAFRA, params_base

    return db.execute(text(SQL_BASE + SQL_SAFRA), params_base(HOJE)).mappings().one()


def test_forte_fresco_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    assert _pagina(db).total == 0
    r = _resumo(db)
    assert r.inadimplente == 0 and r.total_a_receber == 0
    linha = _t(db, tid)
    assert linha["pago_no_banco"] and linha["pago_banco_em"] == HOJE - timedelta(days=35)


def test_provavel_nao_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), forca="provavel", criterio="R3")
    assert _pagina(db).total == 1
    assert _resumo(db).inadimplente == 500
    linha = _t(db, tid)
    assert not linha["pago_no_banco"]
    assert linha["possivel_pagamento_em"] == HOJE - timedelta(days=35)


@pytest.mark.parametrize("ha_dias, quita", [(4, False), (3, True)])
def test_rodada_velha_nao_quita(db, contas, engine, ha_dias, quita):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    # 3 dias menos uma hora ainda vale; 4 dias, não
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), rodada_ha_dias=ha_dias)
    if quita:
        with engine.begin() as c:
            c.execute(text("UPDATE operacao.conciliacao_rodadas"
                           " SET iniciada_em = iniciada_em + interval '1 hour'"))
    assert (_pagina(db).total == 0) is quita


def test_parcial_com_casamento_forte_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500, saldo=200, situacao="parcial")
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    assert _resumo(db).total_vencido == 0


def test_casamento_sem_movimento_nao_quita(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), com_movimento=False)
    assert _resumo(db).inadimplente == 500


def test_tiny_pago_ignora_banco(db, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500, pago_dias_depois=5)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    linha = _t(db, tid)
    assert linha["pago_banco_em"] is None and not linha["pago_no_banco"]
    assert linha["liquidacao"] == HOJE - timedelta(days=35)


@pytest.mark.parametrize("dias_depois, conta", [(10, False), (40, True)])
def test_safra_usa_data_do_banco(db, contas, engine, dias_depois, conta):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=200, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=200 - dias_depois))
    assert (float(_safra(db)["safra_inadimplente"]) == 500) is conta


# ─────────────────────────────────────────────── ciclo de cobrança e modal (Task 2)

def _anotacoes(db):
    return [a for (a,) in db.execute(text(
        "SELECT anotacao FROM tiny.cobranca_eventos ORDER BY id")).all()]


def _ciclos(db):
    return db.execute(text("SELECT status, encerrado_em IS NOT NULL FROM tiny.cobranca_ciclos"
                           " ORDER BY id")).all()


def test_ciclo_fecha_com_anotacao_do_banco(db, contas, engine):
    from app.services.cobranca import sincronizar

    tid = contas(doc=DOC, venceu_ha=40, valor=500)
    sincronizar(db, HOJE)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=2))
    assert sincronizar(db, HOJE)["pagos"] == 1
    assert _ciclos(db) == [("pago", True)]
    assert _anotacoes(db)[-1] == "Pago no banco (falta baixa no Tiny)."


def test_ciclo_fecha_pelo_tiny_mantem_anotacao_antiga(db, contas, engine):
    from app.services.cobranca import sincronizar

    contas(doc=DOC, venceu_ha=40, valor=500)
    sincronizar(db, HOJE)
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET situacao = 'pago', saldo = 0,"
                       " liquidacao = CURRENT_DATE"))
    sincronizar(db, HOJE)
    assert _anotacoes(db)[-1] == "Sem títulos vencidos no Tiny."


def test_ciclo_fechado_pelo_tiny_nao_diz_banco(db, contas, engine):
    from app.services.cobranca import sincronizar

    a = contas(doc=DOC, venceu_ha=40, valor=500)
    # pago no banco, mas ainda a vencer: não pesava no ciclo
    b = contas(doc=DOC, venceu_ha=-10, valor=300)
    # pago no banco, mas de outra empresa
    c = contas(doc="33.333.333/0001-33", venceu_ha=40, valor=200)
    sincronizar(db, HOJE)
    with engine.begin() as conn:
        conn.execute(text("UPDATE tiny.contas_receber SET situacao = 'pago', saldo = 0,"
                          " liquidacao = CURRENT_DATE WHERE id = :id"), {"id": a})
    pagar_no_banco(engine, b, HOJE - timedelta(days=2))
    pagar_no_banco(engine, c, HOJE - timedelta(days=2))
    sincronizar(db, HOJE)
    ciclos = db.execute(text("SELECT e.anotacao FROM tiny.cobranca_eventos e"
                             " JOIN tiny.cobranca_ciclos c ON c.id = e.ciclo_id"
                             " WHERE c.empresa = '22222222000122' AND c.encerrado_em IS NOT NULL"
                             " ORDER BY e.id DESC LIMIT 1")).scalar_one()
    assert ciclos == "Sem títulos vencidos no Tiny."


def test_quebra_diz_tiny_nem_banco(db, contas):
    from app.services.cobranca import NovoEvento, Promessa, registrar_evento, sincronizar

    contas(doc=DOC, venceu_ha=40, valor=500)
    sincronizar(db, HOJE)
    registrar_evento(db, HOJE, "22222222000122", NovoEvento(
        ocorrido_em=datetime.now(timezone.utc), canal="telefone", status_novo="promessa",
        promessa=Promessa(data=HOJE)), "erick")
    sincronizar(db, HOJE + timedelta(days=1))
    assert _anotacoes(db)[-1] == (
        f"Promessa para {HOJE:%d/%m/%Y} venceu sem pagamento no Tiny nem no banco.")


def test_titulo_perde_casamento_reabre(db, contas, engine):
    from app.services.cobranca import sincronizar

    tid = contas(doc=DOC, venceu_ha=40, valor=500)
    sincronizar(db, HOJE)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=2))
    sincronizar(db, HOJE)
    db.commit()  # o TRUNCATE espera os locks de leitura da sessão
    limpar_conciliacao(engine)
    assert sincronizar(db, HOJE)["abertos"] == 1
    assert _ciclos(db) == [("pago", True), ("sem_contato", False)]


def test_empresa_mista(db, contas, engine):
    from app.core.inadimplencia import titulos_da_empresa, valores_da_empresa

    a = contas(doc=DOC, venceu_ha=50, valor=500)
    b = contas(doc=DOC, venceu_ha=40, valor=300)
    pagar_no_banco(engine, a, HOJE - timedelta(days=45))
    assert float(valores_da_empresa(db, HOJE, "22222222000122")["valor_inadimplente"]) == 300
    titulos = {t.id: t for t in titulos_da_empresa(db, HOJE, "22222222000122")}
    assert set(titulos) == {a, b}
    assert titulos[a].pago_no_banco_em == HOJE - timedelta(days=45)
    assert titulos[b].pago_no_banco_em is None


def test_titulo_provavel_vem_com_aviso(db, contas, engine):
    from app.core.inadimplencia import titulos_da_empresa

    tid = contas(doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=3), forca="provavel", criterio="R3")
    [t] = titulos_da_empresa(db, HOJE, "22222222000122")
    assert t.possivel_pagamento_em == HOJE - timedelta(days=3)
    assert t.pago_no_banco_em is None


# ─────────────────────────────────────────────── rota do card (Task 3)

URL = "/inadimplencia/pagos-no-banco"
GESTAO = ("criterio", "contraparte", "descricao", "valor_movimento")


@pytest.fixture
def diretoria(criar_usuario, login):
    criar_usuario("dono", papel="admin")  # id 1
    return login("dono")


@pytest.fixture
def financeiro_operacional(diretoria, criar_usuario, login):
    """Financeiro fora da diretoria: id 2 (DIRETORIA_IDS = 1, 3, 4)."""
    criar_usuario("ana", papel="financeiro")
    return login("ana")


def test_pagos_no_banco_financeiro_nao_recebe_campos_da_gestao(client, financeiro_operacional,
                                                                contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), banco="Santander")
    r = client.get(URL, headers=financeiro_operacional)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["quantidade"] == 1 and j["valor"] == 500
    [t] = j["titulos"]
    assert t["id"] == tid and t["cliente"] == "Beta" and t["banco"] == "Santander"
    assert t["pago_em"] == str(HOJE - timedelta(days=35))
    assert all(t[c] is None for c in GESTAO)
    assert (j["conciliacao"]["atualizada"], j["conciliacao"]["rodada_em"]) == (True, None)


def test_pagos_no_banco_diretoria_recebe_tudo(client, diretoria, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    j = client.get(URL, headers=diretoria).json()
    [t] = j["titulos"]
    assert t["criterio"] == "R1" and t["contraparte"] == "CLIENTE FICTICIO"
    assert t["descricao"] == "TED RECEBIDA" and t["valor_movimento"] == 500
    assert j["conciliacao"]["rodada_em"] is not None


def test_card_ignora_quem_ja_foi_baixado(client, diretoria, contas, engine):
    tid = contas(doc=DOC, venceu_ha=40, valor=500, pago_dias_depois=5)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    assert client.get(URL, headers=diretoria).json()["quantidade"] == 0


def test_card_inclui_a_vencer_e_ignora_provavel(client, diretoria, contas, engine):
    a = contas(doc=DOC, venceu_ha=-10, valor=500)
    b = contas(doc=DOC, venceu_ha=40, valor=300)
    pagar_no_banco(engine, a, HOJE - timedelta(days=1))
    pagar_no_banco(engine, b, HOJE - timedelta(days=2), forca="provavel", criterio="R3")
    j = client.get(URL, headers=diretoria).json()
    assert [t["id"] for t in j["titulos"]] == [a]


def test_rodada_velha_marca_desatualizada(client, diretoria, financeiro_operacional, contas, engine):
    tid = contas(doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35), rodada_ha_dias=4)
    j = client.get(URL, headers=diretoria).json()
    assert j["quantidade"] == 0 and j["conciliacao"]["atualizada"] is False
    assert j["conciliacao"]["rodada_em"] is not None
    jf = client.get(URL, headers=financeiro_operacional).json()
    assert (jf["conciliacao"]["atualizada"], jf["conciliacao"]["rodada_em"]) == (False, None)


def test_sem_rodada_nenhuma_e_desatualizada(client, diretoria):
    j = client.get(URL, headers=diretoria).json()
    assert j == {"titulos": [], "quantidade": 0, "valor": 0, "tiny_lido_em": None,
                 "conciliacao": {"atualizada": False, "rodada_em": None, "bancos_parados": []}}


def test_parcial_com_liquidacao_usa_a_data_do_banco_na_safra(db, contas, engine):
    # pago em parte dentro da carência (liquidacao no Tiny), quitado no banco 60 dias depois:
    # a data de pagamento é a do extrato, então conta como safra inadimplente
    tid = contas(doc=DOC, venceu_ha=200, valor=500, saldo=200, situacao="parcial")
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET liquidacao = vencimento + 5 WHERE id = :i"),
                  {"i": tid})
    pagar_no_banco(engine, tid, HOJE - timedelta(days=140))
    assert _t(db, tid)["liquidacao"] == HOJE - timedelta(days=140)
    assert float(_safra(db)["safra_inadimplente"]) == 500


# ─────────────────────────────────────────────── nota e CNPJ na lista de baixas

@pytest.mark.parametrize("historico, nota", [
    ("Ref. a NF nº 7751, Cliente Ficticio - Filial", "NF 7751"),
    ("Cobrança de serviço ref. RPS nº 003913", "RPS 3913"),
    ("Cobrança de serviço ref. RPS nº 004089 - Referente a NF 384", "NFS-e 384"),
    ("Referente a NF 1385.", "NF 1385"),
    ("Referente NF452\nPedido 4500000000", "NF 452"),
    ("Processo de compra 1251655 / 7 / 2017", None),
    (None, None),
])
def test_nota_do_historico(historico, nota):
    from app.core.inadimplencia import nota_do_historico

    assert nota_do_historico(historico) == nota


def test_lista_de_baixas_traz_cnpj_historico_e_nota(client, financeiro_operacional, contas, engine):
    tid = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=500)
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET historico = 'Ref. a NF nº 7751, Beta'"
                       " WHERE id = :i"), {"i": tid})
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    [t] = client.get(URL, headers=financeiro_operacional).json()["titulos"]
    assert t["documento"] == DOC
    assert t["historico"] == "Ref. a NF nº 7751, Beta"
    assert t["nota"] == "NF 7751"


# ─────────────────────────────────────── frescor da lista (onda 1.3)

def _execucao(engine, *, fim, reconferida, resultado="sucesso", job="extrair_contas"):
    contagens = '{"receber: reconferida": 1}' if reconferida else "{}"
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO operacao.execucoes_job (job, fim, resultado, contagens)"
            " VALUES (:j, :f, :r, CAST(:c AS jsonb))"),
            {"j": job, "f": fim, "r": resultado, "c": contagens})


@pytest.fixture
def sem_execucoes(engine):
    _execucao(engine, fim=None, reconferida=False, job="__semente__")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM operacao.execucoes_job"))


def test_tiny_lido_em_e_a_ultima_reconferencia(client, financeiro_operacional, sem_execucoes, engine):
    antiga = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
    _execucao(engine, fim=antiga, reconferida=True, resultado="falha")
    _execucao(engine, fim=datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc), reconferida=False)
    _execucao(engine, fim=datetime(2026, 12, 9, 11, 0, tzinfo=timezone.utc), reconferida=True, job="outro")
    j = client.get(URL, headers=financeiro_operacional).json()
    assert datetime.fromisoformat(j["tiny_lido_em"]) == antiga


def test_tiny_lido_em_nulo_sem_reconferencia(client, financeiro_operacional, sem_execucoes, engine):
    _execucao(engine, fim=datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc), reconferida=False)
    assert client.get(URL, headers=financeiro_operacional).json()["tiny_lido_em"] is None


def test_bancos_parados_no_estado(client, financeiro_operacional, sem_execucoes, engine):
    agora = datetime.now(timezone.utc)
    with engine.begin() as c:
        for banco, quando in [("Santander", agora - timedelta(days=5)), ("Itaú", agora - timedelta(days=1))]:
            iid = str(uuid4())
            c.execute(text(
                "INSERT INTO operacao.pluggy_itens (item_id, banco, status, atualizado_na_pluggy)"
                " VALUES (:i, :b, 'UPDATED', :a)"), {"i": iid, "b": banco, "a": quando})
            c.execute(text(
                "INSERT INTO operacao.pluggy_contas (conta_id, item_id, nome, tipo, saldo)"
                " VALUES (:c, :i, 'Conta', 'BANK', 0)"), {"c": f"c-{iid}", "i": iid})
    j = client.get(URL, headers=financeiro_operacional).json()
    assert [b["banco"] for b in j["conciliacao"]["bancos_parados"]] == ["Santander"]


# ── possível pagamento em cor própria (spec 2026-12-10-possivel-pagamento-em-cor-design.md)

def _ordenada(db, campo, direcao="desc"):
    from app.core.inadimplencia import pagina_de_empresas

    return pagina_de_empresas(db, HOJE, busca=None, status=None, faixa=None, incluir_atraso=False,
                              ordenar_por=campo, direcao=direcao, limite=15, offset=0)


def test_lista_traz_valor_do_possivel_pagamento(db, contas, engine):
    a = contas(nome="Beta", doc=DOC, venceu_ha=40, valor=300)
    contas(nome="Beta", doc=DOC, venceu_ha=40, valor=200)
    pagar_no_banco(engine, a, HOJE - timedelta(days=3), forca="provavel", criterio="R3")
    e = _pagina(db).itens[0]
    assert (e.valor_devido, e.valor_possivel_pagamento) == (500, 300)


def test_sem_possivel_pagamento_vem_zero(db, contas):
    contas(nome="Beta", doc=DOC, venceu_ha=40, valor=300)
    assert _pagina(db).itens[0].valor_possivel_pagamento == 0


@pytest.mark.parametrize("campo, direcao", [("valor", "desc"), ("nome", "asc"), ("maior_atraso", "desc")])
def test_empresa_toda_coberta_vai_para_o_fim(db, contas, engine, campo, direcao):
    a = contas(nome="Aaa Coberta", doc="33.333.333/0001-33", venceu_ha=90, valor=9000)
    contas(nome="Zzz Devendo", doc=DOC, venceu_ha=40, valor=100)
    pagar_no_banco(engine, a, HOJE - timedelta(days=3), forca="provavel", criterio="R3")
    assert [e.nome for e in _ordenada(db, campo, direcao).itens] == ["Zzz Devendo", "Aaa Coberta"]


def test_ordem_por_valor_usa_o_que_sobra_a_cobrar(db, contas, engine):
    a = contas(nome="Parcial", doc="33.333.333/0001-33", venceu_ha=40, valor=450)
    contas(nome="Parcial", doc="33.333.333/0001-33", venceu_ha=40, valor=50)
    contas(nome="Cheia", doc=DOC, venceu_ha=40, valor=100)
    pagar_no_banco(engine, a, HOJE - timedelta(days=3), forca="provavel", criterio="R3")
    assert [e.nome for e in _ordenada(db, "valor").itens] == ["Cheia", "Parcial"]
    assert [e.nome for e in _ordenada(db, "valor", "asc").itens] == ["Parcial", "Cheia"]


def _tres_empresas(contas, engine):
    a = contas(nome="Aaa Coberta", doc="33.333.333/0001-33", venceu_ha=90, valor=900)
    b = contas(nome="Bbb Coberta", doc="44.444.444/0001-44", venceu_ha=60, valor=700)
    contas(nome="Zzz Devendo", doc=DOC, venceu_ha=40, valor=100)
    for t in (a, b):
        pagar_no_banco(engine, t, HOJE - timedelta(days=3), forca="provavel", criterio="R3")


def _na_pagina(db, **kw):
    from app.core.inadimplencia import pagina_de_empresas

    base = dict(busca=None, status=None, faixa=None, incluir_atraso=False,
                ordenar_por="valor", direcao="desc", limite=15, offset=0)
    return pagina_de_empresas(db, HOJE, **{**base, **kw})


def test_possivel_no_fim_conta_todas_as_paginas(db, contas, engine):
    _tres_empresas(contas, engine)
    p = _na_pagina(db, limite=1)
    assert (p.total, p.possivel_no_fim, len(p.itens)) == (3, 2, 1)


def test_possivel_no_fim_ignora_cobertura_parcial(db, contas, engine):
    a = contas(nome="Parcial", doc="33.333.333/0001-33", venceu_ha=40, valor=450)
    contas(nome="Parcial", doc="33.333.333/0001-33", venceu_ha=40, valor=50)
    pagar_no_banco(engine, a, HOJE - timedelta(days=3), forca="provavel", criterio="R3")
    assert _na_pagina(db).possivel_no_fim == 0


def test_coberta_exige_possivel_positivo(db):
    # A lista nunca traz empresa com vencido 0 (HAVING), mas o predicado não pode contá-la como coberta.
    from app.core.inadimplencia import COBERTA

    linhas = db.execute(text(
        f"SELECT valor_vencido, valor_possivel, ({COBERTA}) AS coberta FROM"
        " (VALUES (0, 0), (100, 0), (100, 60), (100, 100)) AS v(valor_vencido, valor_possivel)"
        " ORDER BY valor_vencido, valor_possivel")).all()
    assert [r.coberta for r in linhas] == [False, False, False, True]


def test_possivel_no_fim_segue_a_busca(db, contas, engine):
    _tres_empresas(contas, engine)
    assert _na_pagina(db, busca="Aaa").possivel_no_fim == 1

# ─────────────────────────────── por que não foi baixado sozinho (entrega 6, 15/12/2026)

def _chave_da_conta(engine, transacao):
    with engine.connect() as c:
        return c.execute(text(
            "SELECT cb.chave FROM operacao.pluggy_transacoes t"
            " JOIN operacao.contas_bancarias cb ON cb.conta_id = t.conta_id"
            " WHERE t.transacao_id = :t"), {"t": transacao}).scalar_one()


def _baixa(engine, tid, resultado):
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.baixas_tiny (titulo_id, id_tiny, valor, resultado)"
                       " VALUES (:i, '1', 500, :r)"), {"i": tid, "r": resultado})


def _motivos(client, headers):
    return {t["id"]: t["fora_da_baixa_automatica"]
            for t in client.get(URL, headers=headers).json()["titulos"]}


def test_motivo_conta_nao_configurada_e_aguardando_pedido(client, financeiro_operacional,
                                                         contas, engine, monkeypatch):
    import json
    from app.core.config import settings
    a = contas(doc=DOC, venceu_ha=40, valor=500)
    b = contas(doc=DOC, venceu_ha=30, valor=300)
    ta = pagar_no_banco(engine, a, HOJE - timedelta(days=35), banco="Santander")
    pagar_no_banco(engine, b, HOJE - timedelta(days=25), banco="Itaú")
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA",
                        json.dumps({_chave_da_conta(engine, ta): "Santander Empresa"}))
    assert _motivos(client, financeiro_operacional) == {
        a: "aguardando_pedido", b: "conta_nao_configurada"}


def test_motivo_parcial(client, financeiro_operacional, contas, engine):
    tid = contas(doc=DOC, venceu_ha=40, valor=500, saldo=200, situacao="parcial")
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    assert _motivos(client, financeiro_operacional) == {tid: "parcial"}


def test_motivo_ja_baixado_aguarda_leitura_do_tiny(client, financeiro_operacional, contas, engine):
    a = contas(doc=DOC, venceu_ha=40, valor=500)
    b = contas(doc=DOC, venceu_ha=30, valor=500)
    pagar_no_banco(engine, a, HOJE - timedelta(days=35))
    pagar_no_banco(engine, b, HOJE - timedelta(days=25))
    _baixa(engine, a, "baixado")
    _baixa(engine, b, "ja_pago_no_tiny")
    assert _motivos(client, financeiro_operacional) == {a: "ja_baixado", b: "ja_baixado"}


def test_motivo_baixa_com_erro(client, financeiro_operacional, contas, engine, monkeypatch):
    import json
    from app.core.config import settings
    tid = contas(doc=DOC, venceu_ha=40, valor=500)
    tr = pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA",
                        json.dumps({_chave_da_conta(engine, tr): "Santander Empresa"}))
    _baixa(engine, tid, "divergente")
    assert _motivos(client, financeiro_operacional) == {tid: "baixa_com_erro"}
    _baixa(engine, tid, "erro")
    assert _motivos(client, financeiro_operacional) == {tid: "baixa_com_erro"}


def test_motivo_fora_da_regra_quando_o_titulo_mudou(client, diretoria, contas, engine):
    """O valor do título mudou depois da rodada: a baixa não o pega (ver `baixa_tiny._SQL`)."""
    tid = contas(doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET valor = 600, saldo = 600 WHERE id = :i"),
                  {"i": tid})
    assert _motivos(client, diretoria) == {tid: "fora_da_regra"}


def test_motivo_ja_pago_no_tiny_vence_fora_da_regra(client, diretoria, contas, engine):
    """O Tiny já disse que está pago: "puxe as baixas", não "baixar à mão", mesmo que o
    título tenha saído da regra (valor mudou depois da rodada)."""
    tid = contas(doc=DOC, venceu_ha=40, valor=500)
    pagar_no_banco(engine, tid, HOJE - timedelta(days=35))
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET valor = 600, saldo = 600 WHERE id = :i"),
                  {"i": tid})
    _baixa(engine, tid, "ja_pago_no_tiny")
    assert _motivos(client, diretoria) == {tid: "ja_baixado"}
