"""GET /contas_pagar/lancar-no-tiny: saídas do banco sem conta no Tiny, para o Financeiro lançar.

A fonte é `gold.banco_sem_tiny` (dbt); aqui ela é criada à mão, só com as colunas que a
rota lê e com os tipos do modelo. Dados fictícios — repo público.
"""
from datetime import date, datetime, timedelta, timezone
from itertools import count
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

URL = "/contas_pagar/lancar-no-tiny"
RODADA = datetime(2026, 12, 8, 6, 0, tzinfo=timezone.utc)
_n = count(1)


@pytest.fixture(scope="module")
def gold_banco_sem_tiny(engine):
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        c.execute(text("DROP TABLE IF EXISTS gold.banco_sem_tiny"))
        c.execute(text(
            "CREATE TABLE gold.banco_sem_tiny (transacao_id text, data date, dias_desde integer,"
            " lado text, valor numeric, banco text, descricao text, contraparte_nome text,"
            " contraparte_documento text, natureza text, natureza_regra text,"
            " categoria_sugerida text, categoria_sugerida_peso numeric, prioridade text,"
            " casamento_provavel_titulo_id bigint, conciliacao_rodada_em timestamptz)"))
    yield
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS gold.banco_sem_tiny"))


@pytest.fixture
def mov(engine, gold_banco_sem_tiny, base_limpa, titulos):  # noqa: F811
    """`mov(...)` grava uma linha em `gold.banco_sem_tiny` e devolve o `transacao_id`."""
    with engine.begin() as c:
        c.execute(text("TRUNCATE gold.banco_sem_tiny"))

    def _mov(data=date(2026, 11, 10), valor=1500, prioridade="media", lado="pagar",
             natureza="fornecedor", natureza_regra="documento", dias=None, titulo=None,
             banco="Santander", rodada=RODADA, contraparte="FORNECEDOR FICTICIO", documento="33333333000133",
             descricao="PIX ENVIADO", categoria="Material de escritório", peso=80):
        tid = f"t{next(_n)}"
        with engine.begin() as c:
            c.execute(text(
                "INSERT INTO gold.banco_sem_tiny VALUES (:t, :d, :dias, :lado, :v, :b, :desc,"
                " :nome, :doc, :nat, :regra, :cat, :peso, :p, :tit, :rod)"),
                {"t": tid, "d": data, "dias": dias if dias is not None else (date(2026, 12, 9) - data).days,
                 "lado": lado, "v": valor, "b": banco, "desc": descricao, "nome": contraparte,
                 "doc": documento, "nat": natureza, "regra": natureza_regra, "cat": categoria,
                 "peso": peso, "p": prioridade, "tit": titulo, "rod": rodada})
        return tid
    return _mov


@pytest.fixture
def db(engine):
    with Session(engine) as sessao:
        yield sessao
        sessao.rollback()


def _lista(db, prioridades=("alta", "media"), semana=None):
    from app.core.lancar_no_tiny import lancar_no_tiny

    return lancar_no_tiny(db, prioridades=list(prioridades), semana=semana)


def _ids(saidas):
    return [s.transacao_id for s in saidas]


def test_lista_filtra_lado_natureza_iof_e_data(db, mov):
    entra = mov(natureza="fornecedor")
    importacao = mov(natureza="importacao")
    mov(lado="receber")
    mov(natureza="divida")
    mov(natureza="tarifa")
    mov(natureza="imposto", natureza_regra="categoria Pluggy IOF")
    mov(data=date(2026, 9, 30))
    imposto = mov(natureza="imposto", natureza_regra="documento de órgão")
    sem_regra = mov(natureza="outros", natureza_regra=None)  # NULL não é IOF: fica
    r = _lista(db)
    assert set(_ids(r.lancar)) == {entra, importacao, imposto, sem_regra}
    assert r.talvez_lancadas == []


def test_lista_padrao_e_alta_e_media(db, mov):
    alta = mov(prioridade="alta", valor=12000)
    media = mov(prioridade="media")
    mov(prioridade="baixa", valor=50)
    assert set(_ids(_lista(db).lancar)) == {alta, media}


def test_lista_inclui_baixa_quando_pedido(db, mov):
    mov(prioridade="alta", valor=12000)
    baixa = mov(prioridade="baixa", valor=50)
    assert _ids(_lista(db, prioridades=["baixa"]).lancar) == [baixa]
    assert len(_lista(db, prioridades=["alta", "media", "baixa"]).lancar) == 2


def test_lista_separa_talvez_lancadas(db, mov, titulos):  # noqa: F811
    tit = titulos.pagar(1499.99, date(2026, 11, 12))
    talvez = mov(titulo=tit)
    lancar = mov()
    r = _lista(db)
    assert _ids(r.lancar) == [lancar]
    [s] = r.talvez_lancadas
    assert s.transacao_id == talvez
    assert s.titulo_provavel.model_dump() == {
        "id": tit, "valor": 1499.99, "vencimento": date(2026, 11, 12), "fornecedor": "Empresa Teste"}
    assert r.lancar[0].titulo_provavel is None


def test_lista_ordena_por_prioridade_e_dias(db, mov):
    media_velha = mov(prioridade="media", data=date(2026, 10, 5))
    alta_nova = mov(prioridade="alta", valor=15000, data=date(2026, 12, 1))
    media_nova = mov(prioridade="media", data=date(2026, 12, 2))
    alta_velha = mov(prioridade="alta", valor=15000, data=date(2026, 10, 20))
    assert _ids(_lista(db).lancar) == [alta_velha, alta_nova, media_velha, media_nova]


def test_lista_filtra_semana(db, mov):
    seg = mov(data=date(2026, 11, 23))
    dom = mov(data=date(2026, 11, 29))
    mov(data=date(2026, 11, 22))
    mov(data=date(2026, 11, 30))
    r = _lista(db, semana=date(2026, 11, 26))  # quinta
    assert set(_ids(r.lancar)) == {seg, dom}


def test_lista_avisa_banco_parado(db, mov, engine):
    agora = datetime.now(timezone.utc)
    with engine.begin() as c:
        for banco, quando in [("Santander", agora - timedelta(days=5)), ("Itaú", agora - timedelta(hours=6))]:
            iid = str(uuid4())
            c.execute(text(
                "INSERT INTO operacao.pluggy_itens (item_id, banco, status, atualizado_na_pluggy)"
                " VALUES (:i, :b, 'UPDATED', :a)"), {"i": iid, "b": banco, "a": quando})
            c.execute(text(
                "INSERT INTO operacao.pluggy_contas (conta_id, item_id, nome, tipo, saldo)"
                " VALUES (:c, :i, 'Conta', 'BANK', 0)"), {"c": f"c-{iid}", "i": iid})
    r = _lista(db)
    assert [b.banco for b in r.bancos_parados] == ["Santander"]
    assert abs(r.bancos_parados[0].atualizado_em - (agora - timedelta(days=5))) < timedelta(seconds=1)


def test_totais_contam_so_lancar(db, mov, titulos):  # noqa: F811
    mov(prioridade="alta", valor=12000)
    mov(prioridade="alta", valor=20000)
    mov(prioridade="media", valor=1500)
    mov(prioridade="media", valor=2000, titulo=titulos.pagar(2000, date(2026, 11, 10)))
    r = _lista(db)
    assert [t.model_dump() for t in r.totais] == [
        {"prioridade": "alta", "quantidade": 2, "valor": 32000},
        {"prioridade": "media", "quantidade": 1, "valor": 1500},
    ]
    # prioridade pedida sem item vem zerada, na ordem alta, media, baixa
    r = _lista(db, prioridades=["baixa", "alta"])
    assert [t.model_dump() for t in r.totais] == [
        {"prioridade": "alta", "quantidade": 2, "valor": 32000},
        {"prioridade": "baixa", "quantidade": 0, "valor": 0},
    ]


def test_rodada_e_a_do_gold_mesmo_fora_do_filtro(db, mov, engine):
    """A conciliação roda antes do dbt: a rodada mais nova pode não estar no gold ainda.
    A data dita é a do dado que a lista mostra — a do gold inteiro, sem o filtro da rota."""
    mov(lado="receber", rodada=RODADA)  # fora do filtro, mas é o gold que a lista leu
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.conciliacao_rodadas (iniciada_em, qualidade)"
                       " VALUES (:r, '{}')"), {"r": RODADA + timedelta(hours=8)})
    r = _lista(db)
    assert r.lancar == [] and r.talvez_lancadas == []
    assert r.conciliacao_rodada_em == RODADA


def test_rodada_vem_da_conciliacao_com_gold_vazio(db, mov, engine):
    assert _lista(db).conciliacao_rodada_em is None
    nova = RODADA + timedelta(hours=8)
    with engine.begin() as c:
        c.execute(text("INSERT INTO operacao.conciliacao_rodadas (iniciada_em, qualidade)"
                       " VALUES (:r, '{}')"), {"r": nova})
    assert _lista(db).conciliacao_rodada_em == nova


def test_seed_tem_a_regra_de_iof():
    """A lista tira o IOF pelo nome da regra: se o seed renomear, o IOF volta à lista."""
    import csv

    from app.core.conciliacao_sql import REGRA_IOF
    from tests.test_conciliar_bancos import SEED_NATUREZA

    with SEED_NATUREZA.open(encoding="utf-8") as f:
        linhas = [l for l in csv.DictReader(f) if l["regra"] == REGRA_IOF]
    assert linhas and all(l["natureza"] == "imposto" for l in linhas)


# ─────────────────────────────────────────────── rota


@pytest.fixture
def pessoas(criar_usuario, login, engine):
    with engine.begin() as c:
        c.execute(text("INSERT INTO auth.papeis (nome) VALUES ('vendas')"))
    criar_usuario("fin", papel="financeiro")
    criar_usuario("vend", papel="vendas")
    return {"financeiro": login("fin"), "vendas": login("vend")}


def test_rota_financeiro_passa_vendas_leva_403(client, pessoas, mov):
    t = mov(prioridade="alta", valor=12000)
    r = client.get(URL, headers=pessoas["financeiro"])
    assert r.status_code == 200, r.text
    j = r.json()
    assert set(j) == {"lancar", "talvez_lancadas", "totais", "conciliacao_rodada_em", "bancos_parados"}
    [s] = j["lancar"]
    assert s["transacao_id"] == t and s["prioridade"] == "alta" and s["valor"] == 12000
    assert s["contraparte"] == "FORNECEDOR FICTICIO" and s["documento"] == "33333333000133"
    assert s["dias_parado"] == 29 and s["natureza"] == "fornecedor"
    assert client.get(URL, headers=pessoas["vendas"]).status_code == 403


def test_rota_prioridade_invalida_422(client, pessoas, mov):
    h = pessoas["financeiro"]
    assert client.get(URL, headers=h, params={"prioridade": "urgente"}).status_code == 422
    r = client.get(URL, headers=h, params={"prioridade": ["baixa"], "semana": "2026-11-26"})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("sql, com_a_lista", [
    ("b.natureza IN :naturezas_lista", True),
    ("x::naturezas_lista", False),           # cast, não parâmetro
    ("x IN :naturezas_lista_x", False),      # outro nome que começa igual
    ("x = :outra", False),
])
def test_texto_com_a_lista_so_declara_o_parametro_quando_ele_esta_no_sql(sql, com_a_lista):
    from app.core.lancar_no_tiny import texto_com_a_lista
    declarados = {k: v.expanding for k, v in texto_com_a_lista(sql)._bindparams.items()}
    assert declarados.get("naturezas_lista", False) is com_a_lista
