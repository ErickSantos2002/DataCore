from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from tests.semente_contas import contas, tabela_contas  # noqa: F401
from tests.semente_conciliacao import conciliacao_pronta  # noqa: F401
from tests.test_pluggy_sincronizacao import migration_018  # noqa: F401
from tests.test_inadimplencia_migracao import rodar_migracao


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine, conciliacao_pronta):  # noqa: F811 — o SQL_BASE lê a conciliação
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS tiny.configuracoes ("
            " id serial PRIMARY KEY, chave varchar NOT NULL UNIQUE, valor varchar NOT NULL)"))
        conn.execute(text("GRANT SELECT, UPDATE, INSERT ON tiny.configuracoes TO app_teste"))
    rodar_migracao(engine, "013_cobranca.sql")
    rodar_migracao(engine, "014_cobranca_anexos.sql")


@pytest.fixture(autouse=True)
def limpa(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE tiny.cobranca_eventos, tiny.cobranca_ciclos, tiny.cobranca_empresas RESTART IDENTITY CASCADE"))


@pytest.fixture
def financeiro(criar_usuario, login):
    uid = criar_usuario("ana", papel="financeiro")
    return SimpleNamespace(id=uid, headers=login("ana"))


ROTAS_GET = ["/inadimplencia/resumo", "/inadimplencia/empresas", "/inadimplencia/indicadores",
             "/inadimplencia/empresas/11111111000111", "/inadimplencia/empresas/11111111000111/titulos",
             "/inadimplencia/pagos-no-banco", "/inadimplencia/fila-do-dia"]


@pytest.mark.parametrize("rota", ROTAS_GET)
def test_papel_comum_leva_403(client, comum, contas, rota):
    contas(venceu_ha=40)
    assert client.get(rota, headers=comum.headers).status_code == 403


@pytest.mark.parametrize("rota", ROTAS_GET)
def test_sem_token_leva_401(client, rota):
    assert client.get(rota).status_code == 401


@pytest.mark.parametrize("rota", ROTAS_GET)
def test_financeiro_e_admin_leem(client, financeiro, admin, contas, rota):
    contas(venceu_ha=40)
    assert client.get(rota, headers=financeiro.headers).status_code == 200
    assert client.get(rota, headers=admin.headers).status_code == 200


def test_lista_filtra_e_ordena(client, financeiro, contas):
    contas(nome="Alfa", doc="11111111000111", venceu_ha=40, valor=100)
    contas(nome="Beta", doc="22222222000122", venceu_ha=100, valor=50)
    r = client.get("/inadimplencia/empresas", params={"ordenar_por": "maior_atraso", "direcao": "desc"},
                   headers=financeiro.headers).json()
    assert [e["nome"] for e in r["itens"]] == ["Beta", "Alfa"]
    assert "possivel_no_fim" in r
    r = client.get("/inadimplencia/empresas", params={"faixa": "31_60"}, headers=financeiro.headers).json()
    assert [e["nome"] for e in r["itens"]] == ["Alfa"]


@pytest.mark.parametrize("params", [{"ordenar_por": "x"}, {"direcao": "lado"}, {"faixa": "x"},
                                    {"status": "inventado"}])
def test_parametros_invalidos_422(client, financeiro, params):
    assert client.get("/inadimplencia/empresas", params=params, headers=financeiro.headers).status_code == 422


def test_empresa_inexistente_404(client, financeiro, contas):
    assert client.get("/inadimplencia/empresas/99999999", headers=financeiro.headers).status_code == 404


def _contato(**extra):
    return {"ocorrido_em": datetime.now(timezone.utc).isoformat(), "canal": "telefone", **extra}


def test_comum_nao_escreve(client, comum, contas):
    contas(venceu_ha=40)
    assert client.post("/inadimplencia/empresas/11111111000111/eventos", json=_contato(),
                       headers=comum.headers).status_code == 403
    assert client.put("/inadimplencia/empresas/11111111000111/observacao", json={"texto": "x"},
                      headers=comum.headers).status_code == 403


def test_registra_contato_com_promessa_e_grava_quem(client, financeiro, contas, engine):
    from datetime import date, timedelta

    contas(venceu_ha=40)
    r = client.post("/inadimplencia/empresas/11111111000111/eventos", headers=financeiro.headers, json=_contato(
        status_novo="promessa", anotacao="Paga na sexta",
        promessa={"data": (date.today() + timedelta(days=3)).isoformat(), "valor": 500}))
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["ciclo"]["status"] == "promessa"
    assert corpo["eventos"][0]["registrado_por"] == "ana"
    assert corpo["eventos"][0]["anotacao"] == "Paga na sexta"


def test_erro_de_regra_vira_422_com_mensagem(client, financeiro, contas):
    contas(venceu_ha=40)
    r = client.post("/inadimplencia/empresas/11111111000111/eventos", headers=financeiro.headers,
                    json=_contato(status_novo="pago"))
    assert r.status_code == 422
    assert "sistema" in r.json()["detail"]


def test_observacao(client, financeiro, contas):
    contas(venceu_ha=40)
    r = client.put("/inadimplencia/empresas/11111111000111/observacao", json={"texto": "Só boleto"},
                   headers=financeiro.headers)
    assert r.status_code == 200
    assert r.json()["observacao"] == "Só boleto"


def test_chave_sem_documento_com_barra_e_alcancavel(client, financeiro, contas):
    contas(nome="A/B Ltda", doc="", venceu_ha=40)
    itens = client.get("/inadimplencia/empresas", headers=financeiro.headers).json()["itens"]
    chave = itens[0]["empresa"]
    assert chave.startswith("nome:") and "/" not in chave
    assert client.get(f"/inadimplencia/empresas/{chave}", headers=financeiro.headers).status_code == 200


def test_anotacao_longa_vira_422_em_portugues(client, financeiro, contas):
    contas(venceu_ha=40)
    r = client.post("/inadimplencia/empresas/11111111000111/eventos", headers=financeiro.headers,
                    json=_contato(anotacao="x" * 4001))
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str) and "4.000" in r.json()["detail"]


def test_observacao_longa_vira_422_em_portugues(client, financeiro, contas):
    contas(venceu_ha=40)
    r = client.put("/inadimplencia/empresas/11111111000111/observacao", json={"texto": "x" * 4001},
                   headers=financeiro.headers)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str) and "4.000" in r.json()["detail"]


def test_filtros_de_data_e_contato_chegam_a_lista_e_ao_resumo(client, financeiro, contas):
    from datetime import date, timedelta

    contas(nome="Alfa", doc="11111111000111", venceu_ha=40, valor=100)
    contas(nome="Alfa", doc="11111111000111", venceu_ha=100, valor=200)
    params = {"data_tipo": "vencimento", "sem_contato": "nunca",
              "data_inicio": (date.today() - timedelta(days=50)).isoformat(),
              "data_fim": (date.today() - timedelta(days=30)).isoformat()}
    r = client.get("/inadimplencia/empresas", params=params, headers=financeiro.headers).json()
    assert r["itens"][0]["valor_devido"] == 100
    r = client.get("/inadimplencia/resumo", params=params, headers=financeiro.headers).json()
    assert r["total_vencido"] == 100


@pytest.mark.parametrize("rota", ["/inadimplencia/empresas", "/inadimplencia/resumo"])
@pytest.mark.parametrize("params", [
    {"data_tipo": "pagamento"}, {"sem_contato": "5"},
    {"data_inicio": "2026-10-10", "data_fim": "2026-10-01"}, {"data_inicio": "ontem"}])
def test_filtros_invalidos_422(client, financeiro, rota, params):
    assert client.get(rota, params=params, headers=financeiro.headers).status_code == 422


def test_resumo_valida_status_e_faixa(client, financeiro):
    assert client.get("/inadimplencia/resumo", params={"faixa": "x"}, headers=financeiro.headers).status_code == 422
    assert client.get("/inadimplencia/resumo", params={"status": "inventado"},
                      headers=financeiro.headers).status_code == 422


def test_indicadores_recebe_os_filtros(client, financeiro, contas):
    contas(nome="Alfa", doc="11111111000111", venceu_ha=40, valor=100, categoria="Venda", uf="PE")
    contas(nome="Beta", doc="22222222000122", venceu_ha=40, valor=200, categoria=None, uf="SP")
    r = client.get("/inadimplencia/indicadores", headers=financeiro.headers,
                   params=[("categoria", "Venda"), ("categoria", "__sem__"), ("uf", "SP")]).json()
    assert r["total"]["valor"] == 200
    assert r["opcoes"] == {"categorias": ["Venda"], "formas_pagamento": [], "ufs": ["PE", "SP"]}
    r = client.get("/inadimplencia/indicadores", headers=financeiro.headers,
                   params={"cliente": "alfa", "forma_pagamento": "__sem__"}).json()
    assert r["total"]["valor"] == 100


def test_indicadores_recebe_o_periodo(client, financeiro, contas):
    from datetime import date, timedelta

    contas(venceu_ha=40, valor=100)
    mes = (date.today() - timedelta(days=40)).strftime("%Y-%m")
    r = client.get("/inadimplencia/indicadores", headers=financeiro.headers,
                   params={"mes_inicio": mes, "mes_fim": mes}).json()
    assert r["total"]["valor"] == 100
    r = client.get("/inadimplencia/indicadores", headers=financeiro.headers,
                   params={"mes_inicio": "2000-01", "mes_fim": "2000-02"}).json()
    assert r["total"]["valor"] == 0


@pytest.mark.parametrize("params", [{"mes_inicio": "2026-13"}, {"mes_fim": "10/2026"},
                                    {"mes_inicio": "2026-08", "mes_fim": "2026-07"}])
def test_indicadores_periodo_invalido_422(client, financeiro, params):
    r = client.get("/inadimplencia/indicadores", params=params, headers=financeiro.headers)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)


# ───────────────────────────────────────────── puxar baixas do Tiny (onda 1.3)

URL_PUXAR = "/inadimplencia/puxar-baixas"


@pytest.fixture
def fila(engine):
    """A fila `operacao.pedidos_atualizacao` com as migrations 012, 022 e 024 de verdade, vazia."""
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS operacao"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS operacao.execucoes_job (id bigserial PRIMARY KEY,"
            " job text, fim timestamptz, resultado text)"))
        conn.execute(text("DROP TABLE IF EXISTS operacao.pedidos_atualizacao CASCADE"))
        conn.execute(text(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dbt')"
            " THEN CREATE ROLE dbt; END IF; END $$"))
    rodar_migracao(engine, "012_pedidos_de_atualizacao.sql")
    rodar_migracao(engine, "022_pedidos_por_tipo.sql")
    rodar_migracao(engine, "024_baixas_tiny.sql")


def test_puxar_baixas_cria_pedido(client, financeiro, fila):
    r = client.post(URL_PUXAR, headers=financeiro.headers)
    assert r.status_code == 202, r.text
    assert r.json()["tipo"] == "baixas_receber" and r.json()["pedido_por"] == "ana"
    r2 = client.post(URL_PUXAR, headers=financeiro.headers)
    assert r2.status_code == 409
    assert r2.json()["detail"]["pedido"]["id"] == r.json()["id"]
    atual = client.get(URL_PUXAR, headers=financeiro.headers).json()
    assert atual["id"] == r.json()["id"] and atual["resultado"] is None


def test_puxar_baixas_abandona_pedido_orfao(client, financeiro, fila, engine):
    pedido = client.post(URL_PUXAR, headers=financeiro.headers).json()
    with engine.begin() as conn:
        conn.execute(text(
            "UPDATE operacao.pedidos_atualizacao SET pedido_em = now() - interval '2 hours'"))
    atual = client.get(URL_PUXAR, headers=financeiro.headers).json()
    assert atual["id"] == pedido["id"]
    assert atual["resultado"] == "abandonado" and atual["concluido_em"] is not None


def test_puxar_baixas_sem_pedido_devolve_null(client, financeiro, fila):
    r = client.get(URL_PUXAR, headers=financeiro.headers)
    assert r.status_code == 200 and r.json() is None


def test_puxar_baixas_nao_trava_completa(client, financeiro, admin, fila):
    assert client.post(URL_PUXAR, headers=financeiro.headers).status_code == 202
    r = client.post("/operacao/atualizacao-manual", headers=admin.headers)
    assert r.status_code == 202 and r.json()["tipo"] == "completa"


def test_puxar_baixas_papel(client, comum, fila):
    assert client.post(URL_PUXAR, headers=comum.headers).status_code == 403
    assert client.get(URL_PUXAR, headers=comum.headers).status_code == 403
    assert client.post(URL_PUXAR).status_code == 401


def test_puxar_baixas_fora_do_alcance_do_agente():
    from app.core.security import ROTAS_DO_AGENTE
    assert URL_PUXAR not in ROTAS_DO_AGENTE


# ───────────────────────────────────── histórico do grupo (inadimplência por CNPJ)

def _ciclo_e_evento(engine, empresa, *, status="em_contato", encerrado=False, anotacao="x"):
    with engine.begin() as conn:
        ciclo = conn.execute(text(
            "INSERT INTO tiny.cobranca_ciclos (empresa, status, aberto_por, encerrado_em)"
            " VALUES (:e, :s, 'teste', CASE WHEN :enc THEN now() END) RETURNING id"
        ), {"e": empresa, "s": status, "enc": encerrado}).scalar_one()
        conn.execute(text(
            "INSERT INTO tiny.cobranca_eventos (ciclo_id, ocorrido_em, registrado_por, tipo, canal, anotacao)"
            " VALUES (:c, now(), 'teste', 'contato', 'telefone', :a)"
        ), {"c": ciclo, "a": anotacao})
    return ciclo


def _observacao(engine, empresa, texto):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO tiny.cobranca_empresas (empresa, observacao, alterado_por)"
                          " VALUES (:e, :t, 'teste')"), {"e": empresa, "t": texto})


def test_detalhe_traz_historico_do_grupo(client, financeiro, contas, engine):
    contas(nome="Alfa - A", doc="11.222.333/0001-81", venceu_ha=40)
    contas(nome="Alfa - B", doc="11.222.333/0002-62", venceu_ha=40)
    grupo = _ciclo_e_evento(engine, "11222333", status="migrado", encerrado=True, anotacao="do grupo")
    proprio = _ciclo_e_evento(engine, "11222333000181", anotacao="do CNPJ")
    _ciclo_e_evento(engine, "11222333000262", anotacao="da outra filial")
    d = client.get("/inadimplencia/empresas/11222333000181", headers=financeiro.headers).json()
    assert d["grupo"] == "11222333" and d["cnpjs_no_grupo"] == 2
    assert "filiais" not in d
    assert {e["anotacao"]: e["do_grupo"] for e in d["eventos"]} == {"do grupo": True, "do CNPJ": False}
    assert d["ciclo"]["id"] == proprio and d["ciclo"]["do_grupo"] is False
    assert [(c["id"], c["do_grupo"]) for c in d["ciclos_anteriores"]] == [(grupo, True)]


def test_observacao_do_grupo_quando_nao_ha_propria(client, financeiro, contas, engine):
    contas(doc="11.222.333/0001-81", venceu_ha=40)
    _observacao(engine, "11222333", "Do grupo: só boleto")
    d = client.get("/inadimplencia/empresas/11222333000181", headers=financeiro.headers).json()
    assert d["observacao"] == "Do grupo: só boleto" and d["observacao_do_grupo"] is True


def test_observacao_propria_vence_a_do_grupo(client, financeiro, contas, engine):
    contas(doc="11.222.333/0001-81", venceu_ha=40)
    _observacao(engine, "11222333", "Do grupo")
    _observacao(engine, "11222333000181", "Do CNPJ")
    d = client.get("/inadimplencia/empresas/11222333000181", headers=financeiro.headers).json()
    assert d["observacao"] == "Do CNPJ" and d["observacao_do_grupo"] is False
    # gravar vale sempre o CNPJ inteiro; a do grupo fica como está
    r = client.put("/inadimplencia/empresas/11222333000181/observacao", json={"texto": "Nova"},
                   headers=financeiro.headers).json()
    assert r["observacao"] == "Nova" and r["observacao_do_grupo"] is False
    with engine.connect() as conn:
        assert dict(conn.execute(text("SELECT empresa, observacao FROM tiny.cobranca_empresas")).all()) == {
            "11222333": "Do grupo", "11222333000181": "Nova"}


def test_gravar_observacao_com_a_do_grupo_grava_no_cnpj(client, financeiro, contas, engine):
    contas(doc="11.222.333/0001-81", venceu_ha=40)
    _observacao(engine, "11222333", "Do grupo")
    r = client.put("/inadimplencia/empresas/11222333000181/observacao", json={"texto": "Minha"},
                   headers=financeiro.headers).json()
    assert r["observacao"] == "Minha" and r["observacao_do_grupo"] is False
    with engine.connect() as conn:
        assert conn.execute(text("SELECT observacao FROM tiny.cobranca_empresas"
                                 " WHERE empresa = '11222333000181'")).scalar() == "Minha"


def test_cpf_nao_procura_grupo(client, financeiro, contas, engine):
    contas(nome="Pessoa", doc="112.223.330-01", venceu_ha=40)
    _ciclo_e_evento(engine, "11222333", status="migrado", encerrado=True, anotacao="do grupo")
    _observacao(engine, "11222333", "Do grupo")
    d = client.get("/inadimplencia/empresas/11222333001", headers=financeiro.headers).json()
    assert d["grupo"] is None and d["cnpjs_no_grupo"] == 1
    assert d["eventos"] == [] and d["ciclos_anteriores"] == []
    assert d["observacao"] is None and d["observacao_do_grupo"] is False


def test_registrar_contato_sem_filial(client, financeiro, contas, engine):
    contas(doc="11.222.333/0001-81", venceu_ha=40)
    # cliente antigo (HS.OS) ainda manda o campo: a API ignora, sem 422
    r = client.post("/inadimplencia/empresas/11222333000181/eventos", headers=financeiro.headers,
                    json=_contato(filial_cnpj="11222333000262"))
    assert r.status_code == 200, r.text
    with engine.connect() as conn:
        assert conn.execute(text("SELECT filial_cnpj FROM tiny.cobranca_eventos")).one() == (None,)
