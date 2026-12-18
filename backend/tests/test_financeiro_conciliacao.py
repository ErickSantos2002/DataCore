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
    """`gold.fato_vendas`, `gold.dim_cliente`, `tiny.servicos` e a seed
    `silver.nfse_cancelada_curada` mínimos (colunas que a API lê)."""
    tabelas = "gold.fato_vendas, gold.dim_cliente, tiny.servicos, silver.nfse_cancelada_curada"
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS silver"))
        c.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        c.execute(text(f"DROP TABLE IF EXISTS {tabelas}"))
        c.execute(text(
            "CREATE TABLE gold.fato_vendas (sk_venda_item serial, numero_nota varchar(20),"
            " data_venda date, valor_nota_rateado numeric, sk_cliente text)"))
        c.execute(text("CREATE TABLE gold.dim_cliente (sk_cliente text, documento text, nome text)"))
        c.execute(text(
            'CREATE TABLE tiny.servicos (id serial PRIMARY KEY, "número_do_rps" numeric,'
            ' "razão_social_do_tomador" text, "cpf_cnpj_do_tomador" text, "valor_dos_serviços" text,'
            ' "data_da_emissão_nfs_e_dsr_e" date, cancelada boolean)'))
        c.execute(text("CREATE TABLE silver.nfse_cancelada_curada (id int, cancelada boolean)"))
    yield
    with engine.begin() as c:
        c.execute(text(f"DROP TABLE IF EXISTS {tabelas}"))


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    # o pacote reexporta o router com o nome do módulo: pegar o módulo pelo sys.modules
    modulo = importlib.import_module("app.api.endpoints.financeiro_conciliacao")
    monkeypatch.setattr(modulo, "hoje_em_sao_paulo", lambda: HOJE)


@pytest.fixture
def base(extrato, titulos, notas, engine):  # noqa: F811
    """Um item Santander com conta BANK; `base.lanc(data, valor, ...)` lança nele."""
    with engine.begin() as c:
        c.execute(text("TRUNCATE gold.fato_vendas, gold.dim_cliente, tiny.servicos,"
                       " silver.nfse_cancelada_curada RESTART IDENTITY"))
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


TIPOS = ["recebido_aberto", "pago_aberto", "faturado_nao_recebido", "receber_em_aberto", "nota_sem_titulo",
         "entrada_sem_titulo", "saida_sem_titulo", "baixado_sem_movimento"]


def test_resumo_sem_rodada(client, diretoria, migration_019, titulos):  # noqa: F811
    r = resumo(client, diretoria)
    assert r["rodada"] is None
    assert set(TIPOS) <= set(r["pendencias"]) and "nfse_sem_rps" in r["pendencias"]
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
                              "valor": 1500, "situacao": "aberto", "liquidacao": None}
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


# --- Sem título pela régua do gold (entrega 5, spec 2026-12-16-entregas-5-10-11) -----
# `gold.banco_sem_tiny` (dbt) criado à mão com as colunas do modelo; `gold.sem_tiny(...)`
# copia um movimento do extrato para ele, como o dbt faria.

_COLUNAS_GOLD = (
    "transacao_id text, data date, dias_desde integer, lado text, valor numeric, banco text,"
    " descricao text, contraparte_nome text, contraparte_documento text, contraparte_raiz text,"
    " categoria_pluggy text, metodo text, natureza text, natureza_regra text,"
    " contas_no_tiny_12m integer, ultima_conta_no_tiny date, categoria_sugerida text,"
    " grupo_dre_sugerido text, categoria_sugerida_peso numeric, meses_com_movimento_6m integer,"
    " recorrente boolean, valor_medio_6m numeric, casamento_provavel_titulo_id bigint,"
    " casamento_provavel_criterio text, casamento_provavel_valor numeric, prioridade text,"
    " conciliacao_rodada_em timestamptz, ainda_nao_conciliado boolean")


@pytest.fixture
def gold(engine, base):
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS gold"))
        c.execute(text("DROP TABLE IF EXISTS gold.banco_sem_tiny"))
        c.execute(text(f"CREATE TABLE gold.banco_sem_tiny ({_COLUNAS_GOLD})"))

    class G:
        def sem_tiny(self, transacao_id, natureza="fornecedor", natureza_regra="documento",
                     provavel=None, criterio=None, categoria="Material de escritório",
                     peso=80, prioridade="media", recorrente=False):
            """Grava a linha do gold do movimento (lado e valor vêm do extrato)."""
            with engine.begin() as c:
                c.execute(text("""
                    INSERT INTO gold.banco_sem_tiny (transacao_id, data, dias_desde, lado, valor,
                           banco, descricao, contraparte_nome, natureza, natureza_regra,
                           categoria_sugerida, categoria_sugerida_peso, prioridade, recorrente,
                           casamento_provavel_titulo_id, casamento_provavel_criterio)
                    SELECT t.transacao_id, t.data, CAST(:hoje AS date) - t.data,
                           CASE WHEN t.valor_caixa < 0 THEN 'pagar' ELSE 'receber' END,
                           abs(t.valor_caixa), 'Santander', t.descricao, t.contraparte_nome,
                           :nat, :regra, :cat, :peso, :pri, :rec, :prov, :crit
                      FROM operacao.pluggy_transacoes t WHERE t.transacao_id = :t"""),
                    {"t": transacao_id, "hoje": HOJE, "nat": natureza, "regra": natureza_regra,
                     "cat": categoria, "peso": peso, "pri": prioridade, "rec": recorrente,
                     "prov": provavel, "crit": criterio})

        def solta(self, transacao_id, lado="pagar", valor=10):
            """Linha do gold sem movimento no extrato (fora do universo da conciliação)."""
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO gold.banco_sem_tiny (transacao_id, data, lado, valor, natureza)"
                    " VALUES (:t, '2026-12-01', :l, :v, 'fornecedor')"),
                    {"t": transacao_id, "l": lado, "v": valor})
    yield G()
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS gold.banco_sem_tiny"))


def _ids_mov(p):
    return [i["movimento"]["transacao_id"] for i in p["itens"]]


def test_sem_titulo_le_o_gold(client, diretoria, base, titulos, gold):  # noqa: F811
    e = base.lanc(date(2026, 12, 3), 250, doc="44444444000144")
    s = base.lanc(date(2026, 12, 4), -80, doc="55555555000155")
    base.lanc(date(2026, 12, 4), -70, doc="66666666000166")  # só no extrato: fora
    i = base.lanc(date(2026, 12, 4), -90, classe="interno")
    rodar()
    for t in (e, s, i):  # o interno no gold não passa: fora do universo (`mov`)
        gold.sem_tiny(t)
    ent = pend(client, diretoria, "entrada_sem_titulo")
    sai = pend(client, diretoria, "saida_sem_titulo")
    assert _ids_mov(ent) == [e]
    assert _ids_mov(sai) == [s]
    assert ent["itens"][0]["titulo"] is None and ent["itens"][0]["forca"] is None
    assert sai["itens"][0]["movimento"]["valor"] == -80
    r = resumo(client, diretoria)["pendencias"]
    assert r["entrada_sem_titulo"] == {"quantidade": 1, "valor": 250}
    assert r["saida_sem_titulo"] == {"quantidade": 1, "valor": 80}


def test_sem_titulo_forte_da_rodada_nao_lista(client, diretoria, base, titulos, gold):  # noqa: F811
    """Gold atrasado em relação à rodada: movimento já casado forte não é sem título."""
    casado = base.lanc(date(2026, 12, 1), 1500)
    titulos.receber(1500, date(2026, 12, 1))
    solto = base.lanc(date(2026, 12, 3), 250, doc="44444444000144")
    rodar()
    gold.sem_tiny(casado)
    gold.sem_tiny(solto)
    assert _ids_mov(pend(client, diretoria, "entrada_sem_titulo")) == [solto]
    r = resumo(client, diretoria)["pendencias"]
    assert r["entrada_sem_titulo"] == {"quantidade": 1, "valor": 250}


def test_sem_titulo_fora_do_universo_some(client, diretoria, base, titulos, gold):  # noqa: F811
    s = base.lanc(date(2026, 12, 4), -80, doc="55555555000155")
    rodar()
    gold.sem_tiny(s)
    gold.solta("t-fora-1", valor=999)
    gold.solta("t-fora-2", lado="receber", valor=888)
    sai = pend(client, diretoria, "saida_sem_titulo")
    assert _ids_mov(sai) == [s] and sai["total"] == 1
    assert pend(client, diretoria, "entrada_sem_titulo")["total"] == 0
    r = resumo(client, diretoria)["pendencias"]
    assert r["saida_sem_titulo"] == {"quantidade": 1, "valor": 80}
    assert r["entrada_sem_titulo"] == {"quantidade": 0, "valor": 0}


def test_sem_titulo_provavel_vai_no_fim_com_titulo(client, diretoria, base, titulos, gold):  # noqa: F811
    maior = base.lanc(date(2026, 12, 4), -900, doc="55555555000155")
    menor = base.lanc(date(2026, 12, 4), -100, doc="66666666000166")
    rodar()
    tit = titulos.pagar(905, date(2026, 12, 5), doc="77.777.777/0001-77")
    gold.sem_tiny(maior, provavel=tit, criterio="P2", recorrente=True)
    gold.sem_tiny(menor)
    itens = pend(client, diretoria, "saida_sem_titulo")["itens"]
    assert _ids_mov({"itens": itens}) == [menor, maior]
    assert itens[0]["forca"] is None and itens[0]["titulo"] is None
    prov = itens[1]
    assert (prov["forca"], prov["criterio"]) == ("provavel", "P2")
    assert prov["titulo"]["id"] == tit and prov["titulo"]["lado"] == "pagar"
    assert prov["titulo"]["valor"] == 905
    assert prov["palpite"] == {"natureza": "fornecedor",
                               "categoria_sugerida": "Material de escritório",
                               "categoria_sugerida_peso": 80.0, "prioridade": "media",
                               "recorrente": True, "na_lista_do_financeiro": True}


def test_sem_titulo_na_lista_do_financeiro(client, diretoria, base, titulos, gold):  # noqa: F811
    na_lista = base.lanc(date(2026, 12, 4), -500, doc="55555555000155")
    tarifa = base.lanc(date(2026, 12, 4), -30, doc="66666666000166")
    antiga = base.lanc(date(2026, 9, 30), -200, doc="77777777000177")
    iof = base.lanc(date(2026, 12, 3), -40, doc="88888888000188")
    entrada = base.lanc(date(2026, 12, 3), 60, doc="99999999000199")
    rodar()
    from app.core.lancar_no_tiny import REGRA_IOF
    gold.sem_tiny(na_lista)
    gold.sem_tiny(tarifa, natureza="tarifa")
    gold.sem_tiny(antiga)
    gold.sem_tiny(iof, natureza="imposto", natureza_regra=REGRA_IOF)
    gold.sem_tiny(entrada)  # entrada nunca está na lista (é lista de contas a pagar)
    sai = pend(client, diretoria, "saida_sem_titulo")["itens"]
    marca = {i["movimento"]["transacao_id"]: i["palpite"]["na_lista_do_financeiro"] for i in sai}
    assert marca == {na_lista: True, tarifa: False, antiga: False, iof: False}
    ent = pend(client, diretoria, "entrada_sem_titulo")["itens"]
    assert ent[0]["palpite"]["na_lista_do_financeiro"] is False
    r = resumo(client, diretoria)["pendencias"]
    assert r["saida_sem_titulo_na_lista_do_financeiro"] == {"quantidade": 1, "valor": 500}
    assert r["saida_sem_titulo"] == {"quantidade": 4, "valor": 770}


def test_palpite_so_nos_tipos_sem_titulo(client, diretoria, base, titulos, gold):  # noqa: F811
    base.lanc(date(2026, 12, 1), 1500)
    titulos.receber(1500, date(2026, 12, 1))
    rodar()
    itens = pend(client, diretoria, "recebido_aberto")["itens"]
    assert itens and all(i["palpite"] is None for i in itens)


def test_sem_titulo_sem_gold_vazio(client, diretoria, base, titulos, gold, engine):  # noqa: F811
    s = base.lanc(date(2026, 12, 4), -80, doc="55555555000155")
    rodar()
    gold.sem_tiny(s)
    with engine.begin() as c:
        c.execute(text("DROP TABLE gold.banco_sem_tiny"))
    for tipo in TIPOS_DIRETORIA:
        assert pend(client, diretoria, tipo)["itens"] == []
    r = resumo(client, diretoria)["pendencias"]
    for chave in (*TIPOS_DIRETORIA, "saida_sem_titulo_na_lista_do_financeiro"):
        assert r[chave] == {"quantidade": 0, "valor": 0}


def test_resumo_da_diretoria_tem_gold_em(client, diretoria, base, titulos, engine):  # noqa: F811
    from datetime import datetime, timezone
    with engine.begin() as c:
        for coluna, tipo in (("job", "text"), ("fim", "timestamptz"), ("resultado", "text")):
            c.execute(text(f"ALTER TABLE operacao.execucoes_job ADD COLUMN IF NOT EXISTS {coluna} {tipo}"))
        c.execute(text("DELETE FROM operacao.execucoes_job WHERE job = 'dbt_build'"))
        c.execute(text("INSERT INTO operacao.execucoes_job (job, fim, resultado)"
                       " VALUES ('dbt_build', :f, 'sucesso')"),
                  {"f": datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)})
    try:
        rodar()
        r = resumo(client, diretoria)
        assert r["gold_em"].startswith("2026-12-07T12:00")
        assert "saida_sem_titulo_na_lista_do_financeiro" in r["pendencias"]
    finally:
        # A linha do dbt fica no banco de teste para o próximo arquivo: um `gold_em` ou
        # `dbt_em` que aparece sem ninguém pedir. Sai aqui, passe ou falhe.
        with engine.begin() as c:
            c.execute(text("DELETE FROM operacao.execucoes_job WHERE job = 'dbt_build'"))


def test_resumo_do_financeiro_sem_gold_em_nem_extra_da_lista(client, financeiro, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 1500)
    rodar()
    r = resumo(client, financeiro)
    assert "gold_em" not in r
    assert "saida_sem_titulo_na_lista_do_financeiro" not in r["pendencias"]


def test_baixado_sem_movimento(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 50, doc="99999999000199")
    rec = titulos.receber(400, date(2026, 11, 25), situacao="pago", liquidacao=date(2026, 11, 26))
    pag = titulos.pagar(600, date(2026, 11, 28), situacao="pago", liquidacao=date(2026, 11, 28))
    rodar()
    p = pend(client, diretoria, "baixado_sem_movimento")
    assert [(i["titulo"]["lado"], i["titulo"]["id"]) for i in p["itens"]] == [("pagar", pag), ("receber", rec)]
    assert p["itens"][0]["titulo"]["situacao"] == "pago"


def test_baixado_sem_movimento_so_liquidado_desde_o_extrato(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 50, doc="99999999000199")  # janela 01/12: pagos desde 26/11
    titulos.receber(400, date(2026, 11, 10), situacao="pago", liquidacao=date(2026, 11, 25))
    dentro = titulos.receber(500, date(2026, 11, 10), situacao="pago", liquidacao=date(2026, 11, 26))
    rodar()
    p = pend(client, diretoria, "baixado_sem_movimento")
    assert [i["titulo"]["id"] for i in p["itens"]] == [dentro]
    assert p["itens"][0]["titulo"]["liquidacao"] == "2026-11-26"
    assert resumo(client, diretoria)["pendencias"]["baixado_sem_movimento"] == {
        "quantidade": 1, "valor": 500}
    # de/ate pela liquidação (o vencimento, 10/11, ficaria fora de de=26/11)
    assert pend(client, diretoria, "baixado_sem_movimento", de="2026-11-26")["total"] == 1
    assert pend(client, diretoria, "baixado_sem_movimento", ate="2026-11-25")["total"] == 0


def nfse(engine, rps, valor, cancelada=False, curada=None, emissao="2026-11-22"):
    with engine.begin() as c:
        sid = c.execute(text(
            'INSERT INTO tiny.servicos ("número_do_rps", "razão_social_do_tomador",'
            ' "valor_dos_serviços", "data_da_emissão_nfs_e_dsr_e", cancelada)'
            " VALUES (:r, 'Tomador Fictício', :v, :e, :c) RETURNING id"),
            {"r": rps, "v": valor, "e": emissao, "c": cancelada}).scalar_one()
        if curada is not None:
            c.execute(text("INSERT INTO silver.nfse_cancelada_curada VALUES (:i, :c)"),
                      {"i": sid, "c": curada})


def venda(engine, numero, emissao, rateado, sk="sk-ficticio"):
    """Um item de nota no `gold.fato_vendas` (o valor da nota é a soma dos rateados)."""
    with engine.begin() as c:
        c.execute(text("INSERT INTO gold.fato_vendas (numero_nota, data_venda, valor_nota_rateado,"
                       " sk_cliente) VALUES (:n, :d, :v, :s)"),
                  {"n": numero, "d": emissao, "v": rateado, "s": sk})


def test_nota_sem_titulo_nfe_e_nfse(client, diretoria, base, titulos, engine):  # noqa: F811
    base.lanc(date(2026, 11, 1), 50, doc="99999999000199")  # janela: 01/11 (emissão ≥ janela)
    citou = titulos.receber(100, date(2026, 12, 10))
    historico(engine, "contas_receber", citou, "Ref. a NF nº 000123 parcela 1")
    citou_rps = titulos.receber(100, date(2026, 12, 10))
    historico(engine, "contas_receber", citou_rps, "Ref. a RPS nº 4023")
    outro = titulos.receber(100, date(2026, 12, 10))
    historico(engine, "contas_receber", outro, "Ref. a NF nº 1245")  # 124 não conta
    with engine.begin() as c:
        c.execute(text("INSERT INTO gold.dim_cliente VALUES ('sk-ficticio', '44444444000144',"
                       " 'Cliente Fictício')"))
    venda(engine, "000123", date(2026, 11, 20), 1000)
    venda(engine, "000124", date(2026, 11, 21), 1200)
    venda(engine, "000124", date(2026, 11, 21), 800)    # 2º item: a nota vale 2000
    venda(engine, "000099", date(2026, 1, 5), 3000)     # antes da janela
    nfse(engine, 4023, "500.00")
    nfse(engine, 4024, "1.500,00")
    nfse(engine, 4025, "800.00", cancelada=True)
    rodar()
    p = pend(client, diretoria, "nota_sem_titulo")
    titulos_ = [i["titulo"] for i in p["itens"]]
    assert [(t["lado"], t["numero"], t["valor"]) for t in titulos_] == [
        ("nfe", "000124", 2000), ("nfse", "4024", 1500)]
    assert titulos_[0]["nome"] == "Cliente Fictício" and titulos_[0]["vencimento"] == "2026-11-21"
    assert titulos_[0]["documento"] == "44444444000144"
    assert titulos_[1]["nome"] == "Tomador Fictício"
    assert resumo(client, diretoria)["pendencias"]["nota_sem_titulo"] == {"quantidade": 2, "valor": 3500}


def test_nota_citada_sem_no_nao_vira_sem_titulo(client, diretoria, base, titulos, engine):  # noqa: F811
    base.lanc(date(2026, 11, 1), 50, doc="99999999000199")
    t = titulos.receber(100, date(2026, 12, 10))
    historico(engine, "contas_receber", t, "Referente NF452")
    venda(engine, "452", date(2026, 11, 20), 1000)
    rodar()
    assert pend(client, diretoria, "nota_sem_titulo")["total"] == 0


def test_nfse_cancelada_pela_seed_e_sem_rps(client, diretoria, base, titulos, engine):  # noqa: F811
    base.lanc(date(2026, 11, 1), 50, doc="99999999000199")
    nfse(engine, 5001, "100.00", curada=True)                  # cancelada só na seed: fora
    nfse(engine, 5002, "200.00", cancelada=True, curada=False)  # seed manda: entra
    nfse(engine, None, "300.00")                                # sem RPS: só no resumo
    nfse(engine, None, "999.00", cancelada=True)                # sem RPS e cancelada: nada
    nfse(engine, None, "50.00", emissao="2026-10-01")           # sem RPS antes da janela
    rodar()
    p = pend(client, diretoria, "nota_sem_titulo")
    assert [(i["titulo"]["numero"], i["titulo"]["valor"]) for i in p["itens"]] == [("5002", 200)]
    r = resumo(client, diretoria)["pendencias"]
    assert r["nota_sem_titulo"] == {"quantidade": 1, "valor": 200}
    assert r["nfse_sem_rps"] == {"quantidade": 1, "valor": 300}


def test_nota_sem_titulo_vazia_sem_janela(client, diretoria, base, titulos, engine):  # noqa: F811
    venda(engine, "777", date(2026, 11, 20), 10)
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


def test_filtros_e_paginacao(client, diretoria, base, titulos, engine, gold):  # noqa: F811
    for i in range(55):
        gold.sem_tiny(base.lanc(date(2026, 12, 1 + i % 5), 100 + i, doc="44444444000144"))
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


# Corte por perfil (spec 2026-12-15-conciliacao-pagina-propria-design.md): o papel
# financeiro (e o admin fora da diretoria) vê a tela operacional; o que é gestão sai na API.
TIPOS_DIRETORIA = ["entrada_sem_titulo", "saida_sem_titulo"]
TIPOS_FINANCEIRO = [t for t in TIPOS if t not in TIPOS_DIRETORIA]


@pytest.fixture
def financeiro(criar_usuario, login, diretoria):  # noqa: F811 — diretoria fica com o id 1
    criar_usuario("ana", papel="financeiro")
    return login("ana")


def test_comum_nao_entra(client, criar_usuario, login, diretoria, migration_019):  # noqa: F811
    criar_usuario("joao", papel="comum")
    h = login("joao")
    for rota, p in (("/resumo", {}), ("/pendencias", {"tipo": "recebido_aberto"}), ("/socio", {})):
        assert client.get(URL + rota, headers=h, params=p).status_code == 403


@pytest.mark.parametrize("papel", ["financeiro", "admin"])
def test_fora_da_diretoria_ve_o_resumo_cortado(client, criar_usuario, login, diretoria, base,
                                               titulos, papel):  # noqa: F811
    criar_usuario("fulano", papel=papel)  # id 2: fora da diretoria
    h = login("fulano")
    base.lanc(date(2026, 12, 1), 1500)
    base.lanc(date(2026, 12, 2), -300)
    titulos.receber(1500, date(2026, 12, 1))
    rodar()
    completo = resumo(client, diretoria)
    cortado = resumo(client, h)
    assert set(cortado["rodada"]) == {"iniciada_em"}
    assert cortado["rodada"]["iniciada_em"] == completo["rodada"]["iniciada_em"]
    assert not set(TIPOS_DIRETORIA) & set(cortado["pendencias"])
    so_da_diretoria = {*TIPOS_DIRETORIA, "saida_sem_titulo_na_lista_do_financeiro"}
    assert not so_da_diretoria & set(cortado["pendencias"]) and "gold_em" not in cortado
    esperado = {k: v for k, v in completo["pendencias"].items() if k not in so_da_diretoria}
    assert cortado["pendencias"] == esperado
    assert cortado["pendencias"]["recebido_aberto"]["quantidade"] == 1


def test_resumo_cortado_sem_rodada(client, financeiro, migration_019, titulos, engine):  # noqa: F811
    with engine.begin() as c:  # sem extrato de testes anteriores: nenhum banco
        c.execute(text("TRUNCATE operacao.pluggy_transacoes, operacao.pluggy_contas,"
                       " operacao.pluggy_itens CASCADE"))
    r = resumo(client, financeiro)
    assert r["rodada"] is None
    assert set(r["pendencias"]) == {*TIPOS_FINANCEIRO, "faturado_nao_recebido_vencido",
                                    "nfse_sem_rps"}
    assert r["bancos"] == []


def test_financeiro_lista_os_tipos_operacionais(client, financeiro, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 1500)
    titulos.receber(1500, date(2026, 12, 1))
    rodar()
    assert pend(client, financeiro, "recebido_aberto")["total"] == 1
    for tipo in TIPOS_FINANCEIRO:
        pend(client, financeiro, tipo)


@pytest.mark.parametrize("tipo", TIPOS_DIRETORIA)
def test_financeiro_nao_lista_movimento_sem_titulo(client, financeiro, migration_019, tipo):  # noqa: F811
    r = client.get(f"{URL}/pendencias", headers=financeiro, params={"tipo": tipo})
    assert r.status_code == 403


def test_financeiro_nao_ve_retiradas_do_socio(client, financeiro, migration_019):  # noqa: F811
    assert client.get(f"{URL}/socio", headers=financeiro).status_code == 403


def test_diretoria_ve_tudo(client, diretoria, base, titulos):  # noqa: F811
    base.lanc(date(2026, 12, 1), 1500)
    rodar()
    r = resumo(client, diretoria)
    assert {"iniciada_em", "janela_inicio", "qualidade"} <= set(r["rodada"])
    assert set(TIPOS) <= set(r["pendencias"])
    for tipo in TIPOS:
        pend(client, diretoria, tipo)
    assert client.get(f"{URL}/socio", headers=diretoria).status_code == 200


def test_rotas_no_agente():
    from app.core.security import DIRETORIA_IDS, PAPEIS_FINANCEIRO, QUEM_PASSA_NAS_ROTAS_DO_AGENTE
    for rota in ("/resumo", "/pendencias", "/baixas"):
        assert QUEM_PASSA_NAS_ROTAS_DO_AGENTE[URL + rota] is PAPEIS_FINANCEIRO
    assert QUEM_PASSA_NAS_ROTAS_DO_AGENTE[URL + "/socio"] is DIRETORIA_IDS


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


def test_busca_trata_curinga_como_literal(client, diretoria, base, titulos, engine, gold):  # noqa: F811
    a = base.lanc(date(2026, 12, 1), 100, doc="44444444000144")
    gold.sem_tiny(a)
    gold.sem_tiny(base.lanc(date(2026, 12, 1), 200, doc="44444444000144"))
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.pluggy_transacoes SET descricao = 'Taxa 100% ok'"
                       " WHERE transacao_id = :t"), {"t": a})
        c.execute(text("UPDATE operacao.pluggy_transacoes SET descricao = 'Taxa 1000 ok'"
                       " WHERE transacao_id <> :t"), {"t": a})
    rodar()
    p = pend(client, diretoria, "entrada_sem_titulo", busca="100%")
    assert [i["movimento"]["transacao_id"] for i in p["itens"]] == [a]
    assert pend(client, diretoria, "entrada_sem_titulo", busca="Taxa_1")["total"] == 0


def test_busca_por_documento_e_numero(client, diretoria, base, titulos, engine):  # noqa: F811
    base.lanc(date(2026, 12, 1), 50, doc="99999999000199")
    a = titulos.receber(700, date(2026, 12, 20), doc="44.444.444/0001-44")
    titulos.receber(800, date(2026, 12, 20), doc="55.555.555/0001-55")
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET nro_documento = '321/02' WHERE id = :i"),
                  {"i": a})
    rodar()
    def ids(busca):
        return [i["titulo"]["id"] for i in pend(client, diretoria, "faturado_nao_recebido",
                                                  busca=busca)["itens"]]
    assert ids("321/02") == [a]
    assert ids("44.444.444") == [a]
    assert ids("44444444") == [a]   # só os dígitos também acha o documento formatado


def test_provavel_vai_para_o_fim(client, diretoria, base, titulos, engine):  # noqa: F811
    """Pedido do Nicholson: o que bateu mas falta conferir vai para baixo, cada grupo por valor."""
    base.lanc(date(2026, 12, 1), 1500)
    base.lanc(date(2026, 12, 2), 200)
    base.lanc(date(2026, 12, 3), 90)
    grande = titulos.receber(1500, date(2026, 12, 1))
    medio = titulos.receber(200, date(2026, 12, 2))
    pequeno = titulos.receber(90, date(2026, 12, 3))
    rodar()
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.conciliacao_casamentos SET forca = 'provavel'"
                       " WHERE lado = 'receber' AND titulo_id = ANY(:ids)"), {"ids": [grande, pequeno]})
    p = pend(client, diretoria, "recebido_aberto")
    assert [i["titulo"]["id"] for i in p["itens"]] == [medio, grande, pequeno]


def test_receber_em_aberto_junta_as_duas_listas(client, diretoria, base, titulos, engine):  # noqa: F811
    """Pedido do Nicholson (10/12): a receber não achado no banco primeiro, do maior para o
    menor; o que já bateu no banco (forte ou provável) no fim, também por valor."""
    base.lanc(date(2026, 12, 1), 1500)
    base.lanc(date(2026, 12, 2), 200)
    achado_forte = titulos.receber(1500, date(2026, 12, 1))
    achado_provavel = titulos.receber(200, date(2026, 12, 2))
    nao_achado_maior = titulos.receber(900, date(2026, 11, 20))
    nao_achado_menor = titulos.receber(100, date(2027, 1, 10))
    titulos.receber(400, date(2026, 11, 25), situacao="pago")  # baixado: fora
    rodar()
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.conciliacao_casamentos SET forca = 'provavel'"
                       " WHERE lado = 'receber' AND titulo_id = :i"), {"i": achado_provavel})
    p = pend(client, diretoria, "receber_em_aberto")
    assert [(i["titulo"]["id"], i["forca"]) for i in p["itens"]] == [
        (nao_achado_maior, None), (nao_achado_menor, None),
        (achado_forte, "forte"), (achado_provavel, "provavel")]
    assert p["itens"][0]["vencido"] is True and p["itens"][1]["vencido"] is False
    assert p["itens"][2]["movimento"]["banco"] == "Santander"
    r = resumo(client, diretoria)["pendencias"]
    assert r["receber_em_aberto"] == {"quantidade": 4, "valor": 2700}
    # o filtro de banco não se aplica: os não achados não têm movimento
    assert pend(client, diretoria, "receber_em_aberto", banco="Itaú")["total"] == 4


def test_toda_rota_da_conciliacao_exige_financeiro_ou_diretoria():
    """O router não tem dependência própria desde 15/12/2026 (cada rota declara a sua):
    uma rota nova esquecida nasceria aberta a qualquer logado, com o extrato junto."""
    from app.api.endpoints.financeiro_conciliacao import router
    from app.core import security as acesso
    guardas = {acesso.FINANCEIRO, acesso.DIRETORIA}
    for rota in router.routes:
        chamadas = {d.call for d in rota.dependant.dependencies}
        assert chamadas & guardas, f"{rota.path} {rota.methods} sem FINANCEIRO nem DIRETORIA"


def test_resumo_traz_bancos(client, diretoria, financeiro, base, titulos, extrato):  # noqa: F811
    extrato.conta(extrato.item("Itaú"))
    rodar()
    esperado = ["Itaú", "Santander"]
    assert resumo(client, diretoria)["bancos"] == esperado
    assert resumo(client, financeiro)["bancos"] == esperado
