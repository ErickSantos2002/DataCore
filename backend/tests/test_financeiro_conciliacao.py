"""API /financeiro/conciliacao: resumo, pendências e retiradas do sócio.

Os dados passam pelo job de verdade (`conciliar_agora`) antes da consulta. Dados
fictícios — repo público.
"""
import importlib
from datetime import date

import pytest
from sqlalchemy import text

from app.core.config import settings
from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_conciliar_bancos import DOC, extrato, rodar  # noqa: F401
from tests.test_financeiro_bancos import diretoria  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

HOJE = date(2026, 12, 7)
URL = "/financeiro/conciliacao"


@pytest.fixture(scope="module")
def notas(engine, migration_019):  # noqa: F811
    """`silver.vendas`, `tiny.servicos` e `tiny.clientes` mínimos (colunas que a API lê)."""
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS silver"))
        c.execute(text("DROP TABLE IF EXISTS silver.vendas, tiny.servicos"))
        c.execute(text(
            "CREATE TABLE silver.vendas (id_item serial, numero_nota varchar(20),"
            " data_emissao date, valor_nota_cheio numeric, id_cliente int)"))
        c.execute(text(
            'CREATE TABLE tiny.servicos (id serial PRIMARY KEY, "número_do_rps" numeric,'
            ' "razão_social_do_tomador" text, "cpf_cnpj_do_tomador" text, "valor_dos_serviços" text,'
            ' "data_da_emissão_nfs_e_dsr_e" date, cancelada boolean)'))
        # mesmo desenho do test_notas_entrada, que também cria e não apaga
        c.execute(text(
            "CREATE TABLE IF NOT EXISTS tiny.clientes ("
            " id serial PRIMARY KEY, cpf_cnpj varchar, nome text, uf char(2))"))
    yield
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS silver.vendas, tiny.servicos"))


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    # o pacote reexporta o router com o nome do módulo: pegar o módulo pelo sys.modules
    modulo = importlib.import_module("app.api.endpoints.financeiro_conciliacao")
    monkeypatch.setattr(modulo, "hoje_em_sao_paulo", lambda: HOJE)


@pytest.fixture
def base(extrato, titulos, notas):  # noqa: F811
    """Um item Santander com conta BANK; `base.lanc(data, valor, ...)` lança nele."""
    class B:
        item = extrato.item("Santander")
        conta = extrato.conta(item)

        def lanc(self, data, valor, doc=DOC, classe="externo"):
            return extrato.lanc(self.conta, self.item, data, valor, doc=doc, classe=classe)
    return B()


def pend(client, h, tipo, **p):
    r = client.get(f"{URL}/pendencias", headers=h, params={"tipo": tipo, **p})
    assert r.status_code == 200, r.text
    return r.json()


def resumo(client, h):
    r = client.get(f"{URL}/resumo", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def historico(engine, tabela, id_, texto):
    with engine.begin() as c:
        c.execute(text(f"UPDATE tiny.{tabela} SET historico = :h WHERE id = :i"),
                  {"h": texto, "i": id_})


TIPOS = ["recebido_aberto", "pago_aberto", "faturado_nao_recebido", "nota_sem_titulo",
         "entrada_sem_titulo", "saida_sem_titulo", "baixado_sem_movimento"]


def test_resumo_sem_rodada(client, diretoria, migration_019, titulos):  # noqa: F811
    r = resumo(client, diretoria)
    assert r["rodada"] is None
    assert set(TIPOS) <= set(r["pendencias"])
    assert all(v == {"quantidade": 0, "valor": 0} for v in r["pendencias"].values())
    p = pend(client, diretoria, "recebido_aberto")
    assert p == {"itens": [], "total": 0, "pagina": 1, "tamanho": 50}


def test_recebido_aberto_lista_titulo_casado(client, diretoria, base, titulos, engine):  # noqa: F811
    t = base.lanc(date(2026, 12, 1), 1500)
    tit = titulos.receber(1500, date(2026, 12, 1))
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET nro_documento = '123/01' WHERE id = :i"),
                  {"i": tit})
    rodar()
    r = resumo(client, diretoria)
    assert r["rodada"]["janela_inicio"] == "2026-12-01"
    assert r["rodada"]["qualidade"]["receber"]["casados"] == 1
    assert r["pendencias"]["recebido_aberto"] == {"quantidade": 1, "valor": 1500}
    p = pend(client, diretoria, "recebido_aberto")
    assert p["total"] == 1
    item = p["itens"][0]
    assert item["titulo"] == {"id": tit, "lado": "receber", "nome": "Empresa Teste",
                              "documento": DOC, "numero": "123/01", "vencimento": "2026-12-01",
                              "valor": 1500, "situacao": "aberto"}
    assert item["movimento"]["transacao_id"] == t
    assert item["movimento"]["banco"] == "Santander"
    assert item["movimento"]["valor"] == 1500 and item["movimento"]["data"] == "2026-12-01"
    assert (item["forca"], item["criterio"], item["vencido"]) == ("forte", "R1", None)
    # o mesmo título não aparece nas outras listas
    assert pend(client, diretoria, "faturado_nao_recebido")["total"] == 0
    assert pend(client, diretoria, "entrada_sem_titulo")["total"] == 0


def test_pago_aberto(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 2), -300, doc="22222222000122")
    tit = titulos.pagar(300, date(2026, 12, 2), situacao="parcial")
    rodar()
    p = pend(client, diretoria, "pago_aberto")
    assert [i["titulo"]["id"] for i in p["itens"]] == [tit]
    assert p["itens"][0]["movimento"]["valor"] == -300
    assert resumo(client, diretoria)["pendencias"]["pago_aberto"] == {"quantidade": 1, "valor": 300}


def test_faturado_nao_recebido_separa_vencido(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 50, doc="99999999000199")  # só para abrir a janela
    vencido = titulos.receber(700, date(2026, 11, 20))
    a_vencer = titulos.receber(900, date(2027, 1, 10))
    titulos.receber(400, date(2026, 11, 25), situacao="pago")  # baixado: outra lista
    rodar()
    p = pend(client, diretoria, "faturado_nao_recebido")
    assert [(i["titulo"]["id"], i["vencido"]) for i in p["itens"]] == [(a_vencer, False), (vencido, True)]
    assert all(i["movimento"] is None for i in p["itens"])
    r = resumo(client, diretoria)["pendencias"]
    assert r["faturado_nao_recebido"] == {"quantidade": 2, "valor": 1600}
    assert r["faturado_nao_recebido_vencido"] == {"quantidade": 1, "valor": 700}


def test_entrada_e_saida_sem_titulo(client, diretoria, base, titulos):  # noqa: F811
    e = base.lanc(date(2026, 12, 3), 250, doc="44444444000144")
    s = base.lanc(date(2026, 12, 4), -80, doc="55555555000155")
    base.lanc(date(2026, 12, 4), -90, classe="interno")
    rodar()
    ent = pend(client, diretoria, "entrada_sem_titulo")
    sai = pend(client, diretoria, "saida_sem_titulo")
    assert [i["movimento"]["transacao_id"] for i in ent["itens"]] == [e]
    assert [i["movimento"]["transacao_id"] for i in sai["itens"]] == [s]
    assert ent["itens"][0]["titulo"] is None and ent["itens"][0]["forca"] is None
    r = resumo(client, diretoria)["pendencias"]
    assert r["entrada_sem_titulo"] == {"quantidade": 1, "valor": 250}
    assert r["saida_sem_titulo"] == {"quantidade": 1, "valor": 80}


def test_baixado_sem_movimento(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 50, doc="99999999000199")
    rec = titulos.receber(400, date(2026, 11, 25), situacao="pago", liquidacao=date(2026, 11, 26))
    pag = titulos.pagar(600, date(2026, 11, 28), situacao="pago", liquidacao=date(2026, 11, 28))
    rodar()
    p = pend(client, diretoria, "baixado_sem_movimento")
    assert [(i["titulo"]["lado"], i["titulo"]["id"]) for i in p["itens"]] == [("pagar", pag), ("receber", rec)]
    assert p["itens"][0]["titulo"]["situacao"] == "pago"


def test_nota_sem_titulo_nfe_e_nfse(client, diretoria, base, titulos, engine):  # noqa: F811
    base.lanc(date(2026, 11, 1), 50, doc="99999999000199")  # janela: 01/11 (emissão ≥ janela)
    citou = titulos.receber(100, date(2026, 12, 10))
    historico(engine, "contas_receber", citou, "Ref. a NF nº 000123 parcela 1")
    citou_rps = titulos.receber(100, date(2026, 12, 10))
    historico(engine, "contas_receber", citou_rps, "Ref. a RPS nº 4023")
    outro = titulos.receber(100, date(2026, 12, 10))
    historico(engine, "contas_receber", outro, "Ref. a NF nº 1245")  # 124 não conta
    with engine.begin() as c:
        cli = c.execute(text("INSERT INTO tiny.clientes (nome) VALUES ('Cliente Fictício')"
                             " RETURNING id")).scalar_one()
        for numero, emissao, valor in (("000123", date(2026, 11, 20), 1000),
                                       ("000124", date(2026, 11, 21), 2000),
                                       ("000124", date(2026, 11, 21), 2000),  # 2º item
                                       ("000099", date(2026, 1, 5), 3000)):   # antes da janela
            c.execute(text("INSERT INTO silver.vendas (numero_nota, data_emissao, valor_nota_cheio,"
                           " id_cliente) VALUES (:n, :d, :v, :c)"),
                      {"n": numero, "d": emissao, "v": valor, "c": cli})
        for rps, valor, cancelada in ((4023, "500.00", False), (4024, "1.500,00", False),
                                      (4025, "800.00", True)):
            c.execute(text(
                'INSERT INTO tiny.servicos ("número_do_rps", "razão_social_do_tomador",'
                ' "valor_dos_serviços", "data_da_emissão_nfs_e_dsr_e", cancelada)'
                " VALUES (:r, 'Tomador Fictício', :v, '2026-11-22', :c)"),
                {"r": rps, "v": valor, "c": cancelada})
    rodar()
    p = pend(client, diretoria, "nota_sem_titulo")
    titulos_ = [i["titulo"] for i in p["itens"]]
    assert [(t["lado"], t["numero"], t["valor"]) for t in titulos_] == [
        ("nfe", "000124", 2000), ("nfse", "4024", 1500)]
    assert titulos_[0]["nome"] == "Cliente Fictício" and titulos_[0]["vencimento"] == "2026-11-21"
    assert titulos_[1]["nome"] == "Tomador Fictício"
    assert resumo(client, diretoria)["pendencias"]["nota_sem_titulo"] == {"quantidade": 2, "valor": 3500}


def test_nota_sem_titulo_vazia_sem_janela(client, diretoria, base, titulos, engine):  # noqa: F811
    with engine.begin() as c:
        c.execute(text("INSERT INTO silver.vendas (numero_nota, data_emissao, valor_nota_cheio)"
                       " VALUES ('777', '2026-11-20', 10)"))
    rodar()  # sem movimento: rodada com janela_inicio nula
    assert pend(client, diretoria, "nota_sem_titulo")["total"] == 0


def test_socio_fora_das_pendencias(client, diretoria, base, titulos, monkeypatch):  # noqa: F811
    socio = "33333333000133"
    monkeypatch.setattr(settings, "SOCIOS_DOCUMENTOS", socio)
    base.lanc(date(2026, 12, 1), 50, doc="99999999000199")
    base.lanc(date(2026, 12, 2), -5000, doc=socio, classe="socio")
    titulos.pagar(5000, date(2026, 12, 2), doc="33.333.333/0001-33")
    titulos.receber(800, date(2026, 12, 2), doc=socio)
    titulos.pagar(900, date(2026, 12, 2), doc=socio, situacao="pago")
    rodar()
    r = resumo(client, diretoria)["pendencias"]
    assert r["saida_sem_titulo"]["quantidade"] == 0
    assert r["faturado_nao_recebido"]["quantidade"] == 0
    assert r["baixado_sem_movimento"]["quantidade"] == 0


def test_rota_socio_soma_retiradas(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 11, 2), -1000, classe="socio")
    base.lanc(date(2026, 12, 2), -500, classe="socio")
    base.lanc(date(2026, 12, 3), -300, classe="socio")
    base.lanc(date(2026, 12, 3), 200, classe="socio")  # aporte, não é retirada
    base.lanc(date(2026, 12, 3), -999)                  # externo
    r = client.get(f"{URL}/socio", headers=diretoria, params={"de": "2026-12-01"})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["total"] == 800
    assert [i["valor"] for i in corpo["itens"]] == [-300, -500]  # mais recente primeiro
    assert corpo["itens"][0]["banco"] == "Santander"
    todos = client.get(f"{URL}/socio", headers=diretoria).json()
    assert todos["total"] == 1800


def test_filtros_e_paginacao(client, diretoria, base, titulos, engine):  # noqa: F811
    for i in range(55):
        base.lanc(date(2026, 12, 1 + i % 5), 100 + i, doc="44444444000144")
    rodar()
    p1 = pend(client, diretoria, "entrada_sem_titulo")
    assert p1["total"] == 55 and len(p1["itens"]) == 50
    assert p1["itens"][0]["movimento"]["valor"] == 154  # maior valor primeiro
    p2 = pend(client, diretoria, "entrada_sem_titulo", pagina=2)
    assert len(p2["itens"]) == 5 and p2["pagina"] == 2
    assert pend(client, diretoria, "entrada_sem_titulo", de="2026-12-05")["total"] == 11
    assert pend(client, diretoria, "entrada_sem_titulo", ate="2026-12-01")["total"] == 11
    assert pend(client, diretoria, "entrada_sem_titulo", banco="Itaú")["total"] == 0
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.pluggy_transacoes SET descricao = 'PIX Alfa Ltda'"
                       " WHERE valor_caixa = 154"))
    assert pend(client, diretoria, "entrada_sem_titulo", busca="alfa")["total"] == 1
    assert client.get(f"{URL}/pendencias", headers=diretoria,
                      params={"tipo": "entrada_sem_titulo", "pagina": 0}).status_code == 422


def test_tipo_invalido_422(client, diretoria, migration_019):  # noqa: F811
    r = client.get(f"{URL}/pendencias", headers=diretoria, params={"tipo": "qualquer"})
    assert r.status_code == 422


def test_so_diretoria(client, criar_usuario, login, migration_019):  # noqa: F811
    criar_usuario("dono", papel="admin")     # id 1
    criar_usuario("fulano", papel="admin")   # id 2: admin, mas fora da diretoria
    h = login("fulano")
    for rota, p in (("/resumo", {}), ("/pendencias", {"tipo": "recebido_aberto"}), ("/socio", {})):
        assert client.get(URL + rota, headers=h, params=p).status_code == 403


def test_rotas_no_agente():
    from app.core.security import DIRETORIA_IDS, QUEM_PASSA_NAS_ROTAS_DO_AGENTE
    for rota in ("/resumo", "/pendencias", "/socio"):
        assert QUEM_PASSA_NAS_ROTAS_DO_AGENTE[URL + rota] is DIRETORIA_IDS


def test_aberto_antigo_fora_da_janela_e_faturado_vencido(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 50, doc="99999999000199")  # janela 01/12; folga até 02/10
    antigo = titulos.receber(1200, date(2026, 3, 10))
    titulos.receber(300, date(2026, 3, 10), situacao="pago", liquidacao=date(2026, 3, 10))
    rodar()
    p = pend(client, diretoria, "faturado_nao_recebido")
    assert [(i["titulo"]["id"], i["vencido"]) for i in p["itens"]] == [(antigo, True)]
    r = resumo(client, diretoria)["pendencias"]
    assert r["faturado_nao_recebido"] == {"quantidade": 1, "valor": 1200}
    assert r["faturado_nao_recebido_vencido"] == {"quantidade": 1, "valor": 1200}
    assert r["baixado_sem_movimento"]["quantidade"] == 0  # pago antigo: a janela vale


def test_busca_trata_curinga_como_literal(client, diretoria, base, titulos, engine):  # noqa: F811
    a = base.lanc(date(2026, 12, 1), 100, doc="44444444000144")
    base.lanc(date(2026, 12, 1), 200, doc="44444444000144")
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.pluggy_transacoes SET descricao = 'Taxa 100% ok'"
                       " WHERE transacao_id = :t"), {"t": a})
        c.execute(text("UPDATE operacao.pluggy_transacoes SET descricao = 'Taxa 1000 ok'"
                       " WHERE transacao_id <> :t"), {"t": a})
    rodar()
    p = pend(client, diretoria, "entrada_sem_titulo", busca="100%")
    assert [i["movimento"]["transacao_id"] for i in p["itens"]] == [a]
    assert pend(client, diretoria, "entrada_sem_titulo", busca="Taxa_1")["total"] == 0
