"""Migration 019 e job conciliar_bancos. Dados fictícios — repo público."""
import csv
from datetime import date, datetime, timezone
from itertools import count
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import ProgrammingError

from app.core.config import settings
from app.models.database import SessionLocal
from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401

_n = count(1)
DOC = "11111111000111"
SEED_NATUREZA = Path(__file__).parents[2] / "analytics/seeds/natureza_movimento.csv"


def carregar_seed_natureza(engine):
    """`silver.natureza_movimento` com o seed real do dbt: o job lê a natureza dali."""
    with engine.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS silver"))
        c.execute(text("DROP TABLE IF EXISTS silver.natureza_movimento"))
        c.execute(text(
            "CREATE TABLE silver.natureza_movimento (ordem int, lado text, campo text,"
            " padrao text, natureza text, regra text)"))
        with SEED_NATUREZA.open(encoding="utf-8") as f:
            linhas = [{**l, "ordem": int(l["ordem"])} for l in csv.DictReader(f)]
        c.execute(text(
            "INSERT INTO silver.natureza_movimento VALUES"
            " (:ordem, :lado, :campo, :padrao, :natureza, :regra)"), linhas)


@pytest.fixture
def seed_natureza(engine):
    carregar_seed_natureza(engine)


@pytest.fixture
def extrato(engine, base_limpa, titulos):  # noqa: F811
    """O job precisa do seed de natureza: todo teste com extrato já o tem (também quem
    importa esta fixture de outro arquivo, sem importar `seed_natureza`)."""
    carregar_seed_natureza(engine)
    class F:
        def item(self, nome="Santander", removido=False, atualizado=None):
            iid = str(uuid4())
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_itens (item_id, banco, status, removido_em,"
                    " atualizado_na_pluggy) VALUES (:i, :b, 'UPDATED', :r, :a)"),
                    {"i": iid, "b": nome, "a": atualizado or datetime(2026, 12, 1, tzinfo=timezone.utc),
                     "r": datetime.now(timezone.utc) if removido else None})
            return iid

        def conta(self, item, tipo="BANK"):
            cid = f"c{next(_n)}"
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_contas (conta_id, item_id, nome, tipo, saldo)"
                    " VALUES (:c, :i, 'Conta', :t, 0)"), {"c": cid, "i": item, "t": tipo})
            return cid

        def lanc(self, conta, item, data, valor_caixa, doc=DOC, classe="externo",
                 descricao=None, categoria=None, contraparte_nome=None):
            tid = f"t{next(_n)}"
            with engine.begin() as c:
                c.execute(text(
                    "INSERT INTO operacao.pluggy_transacoes (transacao_id, conta_id, item_id, data,"
                    " valor, valor_caixa, contraparte_documento, classe, status, payload,"
                    " descricao, categoria, contraparte_nome)"
                    " VALUES (:t, :c, :i, :d, :v, :v, :doc, :cl, 'POSTED', '{}', :desc, :cat, :nome)"),
                    {"t": tid, "c": conta, "i": item, "d": data, "v": valor_caixa,
                     "doc": doc, "cl": classe, "desc": descricao, "cat": categoria,
                     "nome": contraparte_nome})
            return tid
    return F()


def rodar():
    from app.jobs.conciliar_bancos import conciliar_agora

    with SessionLocal() as db:
        return conciliar_agora(db)


def casamentos(engine):
    with engine.connect() as c:
        return c.execute(text(
            "SELECT transacao_id, lado, titulo_id, forca, criterio FROM"
            " operacao.conciliacao_casamentos ORDER BY id")).all()


def qualidade(engine, rodada):
    with engine.connect() as c:
        return c.execute(text("SELECT qualidade FROM operacao.conciliacao_rodadas WHERE id = :i"),
                         {"i": rodada}).scalar_one()


def test_019_cria_tabelas(engine, migration_019):
    cols = {c["name"] for c in inspect(engine).get_columns("conciliacao_casamentos", schema="operacao")}
    assert cols == {"id", "rodada_id", "transacao_id", "lado", "titulo_id", "forca", "criterio",
                    "grupo", "valor_movimento", "valor_titulo"}
    cols = {c["name"] for c in inspect(engine).get_columns("conciliacao_rodadas", schema="operacao")}
    assert cols == {"id", "iniciada_em", "janela_inicio", "qualidade"}


def test_job_casa_e_grava_rodada(engine, extrato, titulos):
    item = extrato.item()
    conta = extrato.conta(item)
    t = extrato.lanc(conta, item, date(2026, 12, 1), 1500)
    tit = titulos.receber(1500, date(2026, 12, 1))
    rodada = rodar()
    assert casamentos(engine) == [(t, "receber", tit, "forte", "R1")]
    q = qualidade(engine, rodada)
    assert q["receber"]["movimentos"] == 1 and q["receber"]["casados"] == 1
    assert q["receber"]["valor"] == 1500 and q["receber"]["valor_casado"] == 1500
    assert q["receber"]["por_criterio"]["R1"] == {"qtd": 1, "valor": 1500}
    assert q["pagar"]["movimentos"] == 0
    with engine.connect() as c:
        assert c.execute(text("SELECT janela_inicio FROM operacao.conciliacao_rodadas"
                              )).scalar_one() == date(2026, 12, 1)


def test_job_casa_saida_com_conta_a_pagar(engine, extrato, titulos):
    item = extrato.item()
    conta = extrato.conta(item)
    t = extrato.lanc(conta, item, date(2026, 12, 2), -300, doc="22222222000122")
    tit = titulos.pagar(300, date(2026, 12, 2))
    q = qualidade(engine, rodar())
    assert casamentos(engine)[0][:3] == (t, "pagar", tit)
    assert q["pagar"]["movimentos"] == 1 and q["pagar"]["casados"] == 1


def test_job_e_idempotente(engine, extrato, titulos):
    item = extrato.item()
    conta = extrato.conta(item)
    extrato.lanc(conta, item, date(2026, 12, 1), 1500)
    titulos.receber(1500, date(2026, 12, 1))
    rodar()
    rodar()
    assert len(casamentos(engine)) == 1
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM operacao.conciliacao_rodadas")).scalar_one() == 2


def test_job_ignora_item_nao_escolhido(engine, extrato, titulos):
    # removido: fora
    removido = extrato.item("Santander", removido=True)
    extrato.lanc(extrato.conta(removido), removido, date(2026, 12, 1), 1500)
    # dois itens ativos do mesmo banco: só o mais novo é o escolhido
    antigo = extrato.item("Itaú", atualizado=datetime(2026, 11, 1, tzinfo=timezone.utc))
    novo = extrato.item("Itaú", atualizado=datetime(2026, 12, 2, tzinfo=timezone.utc))
    extrato.lanc(extrato.conta(antigo), antigo, date(2026, 12, 1), 2000)
    t_novo = extrato.lanc(extrato.conta(novo), novo, date(2026, 12, 1), 2500)
    titulos.receber(1500, date(2026, 12, 1))
    titulos.receber(2000, date(2026, 12, 1))
    tit_novo = titulos.receber(2500, date(2026, 12, 1))
    q = qualidade(engine, rodar())
    assert casamentos(engine) == [(t_novo, "receber", tit_novo, "forte", "R1")]
    assert q["receber"]["movimentos"] == 1 and q["receber"]["valor"] == 2500


def test_job_ignora_interno_e_socio(engine, extrato, titulos, monkeypatch):
    item = extrato.item()
    conta = extrato.conta(item)
    cartao = extrato.conta(item, tipo="CREDIT")
    extrato.lanc(conta, item, date(2026, 12, 1), 700, classe="interno")
    extrato.lanc(conta, item, date(2026, 12, 1), 800, classe="socio")
    extrato.lanc(cartao, item, date(2026, 12, 1), 900)  # conta que não é BANK
    extrato.lanc(conta, item, date(2026, 12, 1), 1000, doc="33333333000133")
    titulos.receber(1000, date(2026, 12, 1), doc="33333333000133")
    monkeypatch.setattr(settings, "SOCIOS_DOCUMENTOS", "33333333000133")
    q = qualidade(engine, rodar())
    assert casamentos(engine) == []  # título do sócio não entra na carga
    assert q["receber"]["movimentos"] == 1  # só o externo em conta BANK


def test_job_ignora_titulo_cancelado_excluido_e_antigo(engine, extrato, titulos):
    item = extrato.item()
    conta = extrato.conta(item)
    extrato.lanc(conta, item, date(2026, 12, 1), 500)
    titulos.receber(500, date(2026, 12, 1), situacao="cancelada")
    titulos.receber(500, date(2026, 12, 1), excluida=True)
    titulos.receber(500, date(2026, 9, 1))  # vencimento muito antes da janela
    rodar()
    assert casamentos(engine) == []


def test_job_sem_movimentos_grava_rodada_vazia(engine, extrato, titulos):
    titulos.receber(500, date(2026, 12, 1))
    rodada = rodar()
    assert casamentos(engine) == []
    q = qualidade(engine, rodada)
    assert q["receber"] == {"movimentos": 0, "valor": 0, "casados": 0, "valor_casado": 0,
                            "por_criterio": {}}
    with engine.connect() as c:
        assert c.execute(text("SELECT janela_inicio FROM operacao.conciliacao_rodadas"
                              )).scalar_one() is None


def test_job_espera_a_trava_de_outra_rodada(engine, extrato, titulos):
    """Duas rodadas ao mesmo tempo: a segunda espera a trava da primeira."""
    import threading

    from app.jobs.conciliar_bancos import TRAVA

    resultado = []
    with engine.connect() as outra:
        outra.execute(text("SELECT pg_advisory_lock(:k)"), {"k": TRAVA})
        fio = threading.Thread(target=lambda: resultado.append(rodar()))
        fio.start()
        fio.join(1.0)
        assert fio.is_alive() and resultado == []  # parada na trava
        outra.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": TRAVA})
        fio.join(10)
    assert not fio.is_alive() and len(resultado) == 1


# ─────────────────────────────────────────────── natureza do movimento (Lançar no Tiny)

DOC_ORGAO = "99999999000199"  # órgão fictício


def test_job_casa_imposto_por_p3(engine, extrato, titulos, seed_natureza):
    item = extrato.item()
    conta = extrato.conta(item)
    t = extrato.lanc(conta, item, date(2026, 12, 3), -1500, doc=DOC_ORGAO,
                     contraparte_nome="Receita Federal")
    tit = titulos.pagar(1500, date(2026, 12, 3), doc=None, situacao="pago",
                        liquidacao=date(2026, 12, 3), categoria="8.1 - IRPJ")
    rodar()
    assert casamentos(engine) == [(t, "pagar", tit, "forte", "P3")]


def test_job_marca_imposto_com_acento_no_nome(engine, extrato, titulos, seed_natureza):
    item = extrato.item()
    conta = extrato.conta(item)
    t = extrato.lanc(conta, item, date(2026, 12, 3), -1500, doc=DOC_ORGAO,
                     contraparte_nome="  Ministério\u00a0da   Fazenda ")
    tit = titulos.pagar(1500, date(2026, 12, 3), doc=None, situacao="pago",
                        liquidacao=date(2026, 12, 3), categoria="7.4 - ICMS")
    rodar()
    assert casamentos(engine) == [(t, "pagar", tit, "forte", "P3")]


def test_job_nao_casa_iof_por_p3(engine, extrato, titulos, seed_natureza):
    item = extrato.item()
    conta = extrato.conta(item)
    t = extrato.lanc(conta, item, date(2026, 12, 3), -45.67, doc=None,
                     categoria="Tax on financial operations")
    titulos.pagar(45.67, date(2026, 12, 3), doc=None, situacao="pago",
                  liquidacao=date(2026, 12, 3), categoria="7.9 - IOF")
    rodar()
    assert [c for c in casamentos(engine) if c[4] == "P3"] == []
    assert all(c[0] == t and c[4] == "P2" for c in casamentos(engine))


def test_job_casa_lote_de_folha(engine, extrato, titulos, seed_natureza):
    item = extrato.item()
    conta = extrato.conta(item)
    t = extrato.lanc(conta, item, date(2026, 12, 4), -3000, doc=None,
                     descricao="DEBITO PAGAMENTO DE SALARIO PAGSAL")
    tits = [titulos.pagar(1000, date(2026, 12, 4), doc=f"0000000000{i}", situacao="pago",
                          liquidacao=date(2026, 12, 4), categoria="1.3 - Salários")
            for i in range(3)]
    rodar()
    with engine.connect() as c:
        linhas = c.execute(text(
            "SELECT transacao_id, titulo_id, criterio, grupo FROM operacao.conciliacao_casamentos"
            " ORDER BY titulo_id")).all()
    assert [(l[0], l[1], l[2]) for l in linhas] == [(t, i, "P4") for i in tits]
    assert len({l[3] for l in linhas}) == 1 and linhas[0][3] is not None


def test_job_falha_sem_seed_de_natureza(engine, extrato, titulos):
    item = extrato.item()
    conta = extrato.conta(item)
    extrato.lanc(conta, item, date(2026, 12, 1), 1500)
    titulos.receber(1500, date(2026, 12, 1))
    rodar()
    antes = casamentos(engine)
    assert len(antes) == 1
    with engine.begin() as c:
        c.execute(text("DROP TABLE silver.natureza_movimento"))
    with pytest.raises(ProgrammingError):
        rodar()
    assert casamentos(engine) == antes  # rodada anterior intacta
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM operacao.conciliacao_rodadas")).scalar_one() == 1


# ─────────────────────────────────────────────── cobrança depois da rodada (entrega 3)

def _main_com(monkeypatch, sincronizar):
    import contextlib
    import types

    from app.jobs import conciliar_bancos
    from app.services import cobranca

    registro = types.SimpleNamespace(contagens=None, falhou=False, erros=None, detalhe=None)

    @contextlib.contextmanager
    def registrar(*_a, **_k):
        yield registro

    class SessaoFalsa:
        commits = rollbacks = 0

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def commit(self):
            SessaoFalsa.commits += 1

        def rollback(self):
            SessaoFalsa.rollbacks += 1

        def close(self):
            pass

    monkeypatch.setattr(conciliar_bancos, "registrar_execucao", registrar)
    monkeypatch.setattr(conciliar_bancos, "SessionLocal", SessaoFalsa)
    monkeypatch.setattr(conciliar_bancos, "conciliar_agora", lambda db: 7)
    monkeypatch.setattr(cobranca, "sincronizar", sincronizar)
    return conciliar_bancos.main([]), registro, SessaoFalsa


def test_conciliar_bancos_sincroniza_cobranca(monkeypatch):
    codigo, registro, sessao = _main_com(
        monkeypatch, lambda db, hoje: {"abertos": 0, "pagos": 3, "quebradas": 0})
    assert codigo == 0 and sessao.commits == 1
    assert registro.contagens == {"rodada": 7, "cobrança: abertos": 0, "cobrança: pagos": 3,
                                  "cobrança: quebradas": 0}


def test_conciliar_bancos_segue_se_a_cobranca_falha(monkeypatch):
    def quebra(db, hoje):
        raise RuntimeError("banco fora")

    codigo, registro, sessao = _main_com(monkeypatch, quebra)
    assert codigo == 0 and sessao.rollbacks == 1 and not registro.falhou
    assert registro.contagens["cobrança: falhou"] == 1
    assert "banco fora" in registro.detalhe


def test_job_nao_casa_tarifa_por_p2_com_titulo_de_outra_categoria(engine, extrato, titulos,
                                                                   seed_natureza):
    item = extrato.item()
    conta = extrato.conta(item)
    extrato.lanc(conta, item, date(2026, 12, 3), -45.67, doc=None, descricao="TARIFA MANUTENCAO")
    titulos.pagar(45.67, date(2026, 12, 3), doc=None, situacao="pago",
                  liquidacao=date(2026, 12, 3), categoria="3.7 - Prestador PJ")
    rodar()
    assert casamentos(engine) == []


def test_job_casa_tarifa_por_p2_com_titulo_de_tarifa_bancaria(engine, extrato, titulos,
                                                             seed_natureza):
    item = extrato.item()
    conta = extrato.conta(item)
    extrato.lanc(conta, item, date(2026, 12, 3), -45.67, doc=None, descricao="TARIFA MANUTENCAO")
    tid = titulos.pagar(45.67, date(2026, 12, 3), doc=None, situacao="pago",
                        liquidacao=date(2026, 12, 3), categoria="9.3 - Tarifas Bancárias")
    rodar()
    assert [(c.titulo_id, c.criterio) for c in casamentos(engine)] == [(tid, "P2")]
