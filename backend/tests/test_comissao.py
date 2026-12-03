"""GET /comissao/mes: as somas que a Calculadora de Comissão preenche sozinha.

Vendedores e clientes fictícios — o repo é público.
"""
from datetime import date

import pytest
from sqlalchemy import text


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine):
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS tiny.notas_fiscais (
                id serial PRIMARY KEY, data_emissao date, valor_nota numeric,
                valor_produtos numeric, nome_vendedor text, tipo varchar)"""))
        # As colunas que esta rota lê; os testes de outras rotas criam a tabela com
        # outras colunas, então garante as daqui.
        for coluna in ("valor_produtos numeric", "nome_vendedor text", "tipo varchar"):
            conn.execute(text(f"ALTER TABLE tiny.notas_fiscais ADD COLUMN IF NOT EXISTS {coluna}"))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS gold.fato_vendas (
                id_nota int, data_venda date, valor_nota_rateado numeric)"""))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS gold.fato_servicos (
                data_servico date, valor_servicos numeric)"""))
    yield
    # Sai como entrou: a `tiny.notas_fiscais` daqui tem só as colunas desta rota, e os
    # módulos seguintes criam a deles com `IF NOT EXISTS` — achariam esta e quebrariam.
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS tiny.notas_fiscais CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS gold CASCADE"))


@pytest.fixture(autouse=True)
def limpa(engine):
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE tiny.notas_fiscais, gold.fato_vendas, gold.fato_servicos RESTART IDENTITY"))
        conn.execute(text("INSERT INTO auth.papeis (nome) VALUES ('servicos'), ('vendas')"))


@pytest.fixture
def venda(engine):
    """Nota de venda: entra em `tiny.notas_fiscais` e no fato (uma linha, o total)."""
    def _venda(vendedor, produtos, tipo=None, emissao=date(2026, 11, 10), nota=None,
               no_fato=True):
        nota = produtos if nota is None else nota
        with engine.begin() as conn:
            nid = conn.execute(text(
                "INSERT INTO tiny.notas_fiscais (data_emissao, valor_nota, valor_produtos,"
                " nome_vendedor, tipo) VALUES (:d, :n, :p, :v, :t) RETURNING id"),
                {"d": emissao, "n": nota, "p": produtos, "v": vendedor, "t": tipo},
            ).scalar_one()
            if no_fato:
                conn.execute(text(
                    "INSERT INTO gold.fato_vendas VALUES (:i, :d, :n)"),
                    {"i": nid, "d": emissao, "n": nota})
        return nid
    return _venda


@pytest.fixture
def financeiro(criar_usuario, login):
    criar_usuario("fin", papel="financeiro")
    return login("fin")


def dados(client, h, ano=2026, mes=11):
    r = client.get("/comissao/mes", headers=h, params={"ano": ano, "mes": mes})
    assert r.status_code == 200, r.text
    return r.json()


def test_soma_por_vendedor_e_canal_pelo_valor_dos_produtos(client, financeiro, venda):
    venda("Ana Teste", 1000, "Inbound", nota=1100)
    venda("Ana Teste", 500, "ReCompra")
    venda("Ana Teste", 200, "Outbound")
    venda("Bruno Teste", 300, "Inbound")
    r = dados(client, financeiro)
    por_nome = {v["nome"]: v for v in r["vendedores"]}
    assert por_nome["Ana Teste"]["inbound"] == 1000  # produtos, não o total da nota
    assert (por_nome["Ana Teste"]["recompra"], por_nome["Ana Teste"]["outbound"]) == (500, 200)
    assert por_nome["Bruno Teste"]["inbound"] == 300


def test_nota_sem_canal_vem_separada(client, financeiro, venda):
    venda("Ana Teste", 1000, "Inbound")
    venda("Ana Teste", 400, None)
    venda("Ana Teste", 100, None)
    ana = dados(client, financeiro)["vendedores"][0]
    assert ana["inbound"] == 1000
    assert (ana["sem_canal"], ana["notas_sem_canal"]) == (500, 2)


def test_so_o_mes_pedido_e_so_o_que_e_venda(client, financeiro, venda):
    venda("Ana Teste", 1000, "Inbound")
    venda("Ana Teste", 7000, "Inbound", emissao=date(2026, 10, 31))
    venda("Ana Teste", 9000, "Inbound", emissao=date(2026, 12, 1))
    venda("Ana Teste", 5000, "Inbound", no_fato=False)  # remessa/devolução: fora do fato
    r = dados(client, financeiro)
    assert r["vendedores"][0]["inbound"] == 1000
    assert r["faturamento_vendas"] == 1000


def test_nota_sem_vendedor_vira_nao_informado(client, financeiro, venda):
    venda("", 800, "Inbound")
    assert dados(client, financeiro)["vendedores"][0]["nome"] == "Não informado"


def test_faturamentos_da_empresa_e_de_servicos(client, financeiro, venda, engine):
    venda("Ana Teste", 1000, "Inbound", nota=1200)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO gold.fato_servicos VALUES ('2026-11-05', 300), ('2026-11-20', 200),"
            " ('2026-10-30', 999)"))
    r = dados(client, financeiro)
    assert r["faturamento_vendas"] == 1200  # NF-e pelo total rateado, como /faturamento/mensal
    assert r["faturamento_servicos"] == 500


def test_vendedores_conhecidos_inclui_quem_nao_vendeu_no_mes(client, financeiro, venda):
    venda("Ana Teste", 1000, "Inbound")
    venda("Carla Teste", 50, "Inbound", emissao=date(2026, 3, 1))
    r = dados(client, financeiro)
    assert r["vendedores_conhecidos"] == ["Ana Teste", "Carla Teste"]
    assert [v["nome"] for v in r["vendedores"]] == ["Ana Teste"]


def test_equipe_de_servicos_vem_dos_usuarios_com_o_papel(client, financeiro, criar_usuario):
    criar_usuario("zeca", papel="servicos")
    criar_usuario("bia", papel="servicos")
    criar_usuario("outro", papel="vendas")
    assert [p["nome"] for p in dados(client, financeiro)["equipe_servicos"]] == ["Bia", "Zeca"]


def test_so_admin_e_financeiro(client, criar_usuario, login):
    criar_usuario("vend", papel="vendas")
    r = client.get("/comissao/mes", headers=login("vend"), params={"ano": 2026, "mes": 11})
    assert r.status_code == 403
