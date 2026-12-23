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


# ─────────────────────────────────────────────────────────────────────────────
# As regras
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def migration_016(engine):
    """Aplica a 016 de verdade: o dono das tabelas é copiado de `execucoes_job`."""
    from tests.conftest import RAIZ

    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS operacao"))
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS operacao.execucoes_job (id bigserial PRIMARY KEY,"
            " job text, fim timestamptz, resultado text)"))
        conn.execute(text(
            "DROP TABLE IF EXISTS operacao.regras_comissao, operacao.regras_comissao_historico"))
    sql = (RAIZ / "migrations" / "016_regras_de_comissao.sql").read_text()
    raw = engine.raw_connection()
    try:
        raw.cursor().execute(sql)
        raw.commit()
    finally:
        raw.close()


@pytest.fixture
def regras_limpas(engine, migration_016):
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE operacao.regras_comissao, operacao.regras_comissao_historico RESTART IDENTITY"))


def test_sem_nada_gravado_valem_as_regras_padrao(client, financeiro, regras_limpas):
    r = client.get("/comissao/regras", headers=financeiro)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["padrao"] is True
    assert corpo["regras"]["vendas"]["rateio_minimo_vendedor"] == 75_000
    assert corpo["regras"]["servico"]["percentuais_dos_papeis"] == [1, 0.75, 0.5]


def test_gravar_troca_a_regra_e_registra_quem_mudou(client, financeiro, regras_limpas):
    regras = client.get("/comissao/regras", headers=financeiro).json()["regras"]
    regras["vendas"]["aliquota_outbound"] = 0.02
    r = client.put("/comissao/regras", headers=financeiro, json=regras)
    assert r.status_code == 200, r.text
    assert r.json()["alterado_por"] == "fin"

    lido = client.get("/comissao/regras", headers=financeiro).json()
    assert (lido["padrao"], lido["regras"]["vendas"]["aliquota_outbound"]) == (False, 0.02)

    regras["vendas"]["aliquota_outbound"] = 0.025
    client.put("/comissao/regras", headers=financeiro, json=regras)
    historico = client.get("/comissao/regras/historico", headers=financeiro).json()
    assert [h["regras"]["vendas"]["aliquota_outbound"] for h in historico] == [0.025, 0.02]


@pytest.mark.parametrize("estragar", [
    lambda r: r["vendas"]["faixas_inbound"].reverse(),                       # fora de ordem
    lambda r: r["vendas"]["faixas_recompra"].pop(0),                         # sem faixa do zero
    lambda r: r["vendas"].__setitem__("rateio_percentual", 1.5),             # acima de 100%
    lambda r: r["vendas"]["faixas_bonus"].append(r["vendas"]["faixas_bonus"][0]),  # repetida
    lambda r: r["servico"].__setitem__("degraus", []),                       # sem degrau
])
def test_regra_incoerente_e_recusada_e_nada_muda(client, financeiro, regras_limpas, estragar):
    regras = client.get("/comissao/regras", headers=financeiro).json()["regras"]
    estragar(regras)
    assert client.put("/comissao/regras", headers=financeiro, json=regras).status_code == 422
    assert client.get("/comissao/regras", headers=financeiro).json()["padrao"] is True


def test_vendas_nao_le_nem_grava_regras(client, criar_usuario, login, regras_limpas):
    criar_usuario("vend", papel="vendas")
    h = login("vend")
    assert client.get("/comissao/regras", headers=h).status_code == 403
    from app.core.regras_comissao import REGRAS_PADRAO

    r = client.put("/comissao/regras", headers=h, json=REGRAS_PADRAO.model_dump())
    assert r.status_code == 403
