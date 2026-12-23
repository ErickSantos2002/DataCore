"""Base bancária da Pluggy: migration 018 e, nas próximas tasks, sincronização e job."""
import pytest
from sqlalchemy import inspect, text

TABELAS_018 = ("pluggy_emprestimos, operacao.pluggy_investimentos,"
               " operacao.pluggy_transacoes, operacao.pluggy_saldos_diarios")
TODAS = (TABELAS_018 + ", operacao.pluggy_contas, operacao.pluggy_itens,"
         " operacao.pluggy_eventos")


def _aplicar(engine, arquivo):
    from tests.conftest import RAIZ

    sql = (RAIZ / "migrations" / arquivo).read_text()
    raw = engine.raw_connection()
    try:
        raw.cursor().execute(sql)
        raw.commit()
    finally:
        raw.close()


@pytest.fixture(scope="module")
def migration_018(engine):
    """Aplica a 017 e a 018 de verdade, do zero."""
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS operacao"))
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS operacao.execucoes_job (id bigserial PRIMARY KEY,"
            " job text, fim timestamptz, resultado text)"))
        conn.execute(text(f"DROP TABLE IF EXISTS operacao.{TODAS} CASCADE"))
    _aplicar(engine, "017_open_finance_pluggy.sql")
    _aplicar(engine, "018_base_bancaria.sql")
    _aplicar(engine, "020_caixa_saldo_disponivel.sql")  # o DROP ... CASCADE acima leva a view
    _aplicar(engine, "023_contas_bancarias.sql")


@pytest.fixture
def base_limpa(engine, migration_018):
    """Esvazia as tabelas da Pluggy antes de cada teste que grava."""
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE operacao.{TODAS} CASCADE"))


def colunas(engine, tabela):
    return {c["name"] for c in inspect(engine).get_columns(tabela, schema="operacao")}


def test_018_cria_tabelas_e_colunas(engine, migration_018):
    assert {"atualizado_na_pluggy", "proxima_sincronizacao",
            "consentimento_expira"} <= colunas(engine, "pluggy_itens")
    assert {"banco", "aplicacao_automatica", "cheque_especial_limite",
            "cheque_especial_usado", "cartao_limite", "cartao_disponivel",
            "cartao_pagamento_minimo", "cartao_vencimento"} <= colunas(engine, "pluggy_contas")
    assert colunas(engine, "pluggy_saldos_diarios") == {
        "conta_id", "dia", "saldo", "aplicacao_automatica", "lido_em", "disponivel"}
    assert colunas(engine, "pluggy_transacoes") == {
        "transacao_id", "conta_id", "item_id", "data", "valor", "valor_caixa", "tipo",
        "descricao", "descricao_bruta", "categoria", "tipo_operacao", "metodo", "status",
        "contraparte_documento", "contraparte_tipo_documento", "contraparte_nome",
        "classe", "fatura_id", "payload", "lido_em"}
    assert colunas(engine, "pluggy_investimentos") == {
        "investimento_id", "item_id", "tipo", "subtipo", "nome", "emissor", "saldo",
        "taxa", "tipo_taxa", "vencimento", "data_posicao", "payload", "lido_em"}
    assert colunas(engine, "pluggy_emprestimos") == {
        "emprestimo_id", "item_id", "produto", "valor_contratado", "saldo_devedor",
        "parcelas_total", "parcelas_pagas", "vencimento_final", "payload", "lido_em"}
    indices = {i["name"] for i in inspect(engine).get_indexes(
        "pluggy_transacoes", schema="operacao")}
    assert {"pluggy_transacoes_conta_data_idx", "pluggy_transacoes_contraparte_idx"} <= indices


def test_018_e_idempotente(engine, migration_018):
    _aplicar(engine, "018_base_bancaria.sql")
    _aplicar(engine, "018_base_bancaria.sql")


# ─────────────────────────────────────────────────────────────────────────────
# sincronizar_item
# ─────────────────────────────────────────────────────────────────────────────
import copy  # noqa: E402
from datetime import date  # noqa: E402

from app.services import pluggy, pluggy_sincronizacao  # noqa: E402

ITEM_FICTICIO = "0b7a2c1e-4f3d-4e8a-9c2b-1a2b3c4d5e6f"
CNPJ_FICTICIO_CLIENTE = "11.222.333/0001-81"


class PluggyFicticia:
    """Estado que o dublê devolve; os testes mexem nele entre uma sincronização e outra."""

    def __init__(self):
        self.item = {"id": ITEM_FICTICIO, "status": "UPDATED", "executionStatus": "SUCCESS",
                     "connector": {"name": "MeuPluggy"},
                     "lastUpdatedAt": "2026-12-07T10:00:00.000Z",
                     "nextAutoSyncAt": "2026-12-08T10:00:00.000Z",
                     "consentExpiresAt": "2027-03-07T10:00:00.000Z"}
        self.contas = [
            {"id": "cc1", "name": "Conta", "type": "BANK", "subtype": "CHECKING_ACCOUNT",
             "number": "1234", "balance": 100, "currencyCode": "BRL",
             "bankData": {"transferNumber": "033/0001/1234",
                          "automaticallyInvestedBalance": 50,
                          "overdraftContractedLimit": 1000, "overdraftUsedLimit": 10}},
            {"id": "cart1", "name": "Cartão", "type": "CREDIT", "subtype": "CREDIT_CARD",
             "number": "9999", "balance": 60.16, "currencyCode": "BRL",
             "creditData": {"creditLimit": 5000, "availableCreditLimit": 4939.84,
                            "minimumPayment": 20, "balanceDueDate": "2026-12-20T00:00:00.000Z"}},
        ]
        self.transacoes = {
            "cc1": [
                {"id": "t1", "date": "2026-12-01T00:00:00.000Z", "amount": 500, "type": "CREDIT",
                 "status": "POSTED", "description": "Pix recebido", "descriptionRaw": "PIX RECEB",
                 "category": "Transfers", "operationType": "PIX",
                 "paymentData": {"paymentMethod": "PIX", "payer": {
                     "name": "Cliente Ficticio", "documentNumber": {
                         "type": "CNPJ", "value": CNPJ_FICTICIO_CLIENTE}}}},
                {"id": "t2", "date": "2026-12-02T00:00:00.000Z", "amount": -30, "type": "DEBIT",
                 "status": "POSTED", "description": "Tarifa"},
            ],
            "cart1": [
                {"id": "t3", "date": "2026-12-03T00:00:00.000Z", "amount": 60.16, "type": "DEBIT",
                 "status": "POSTED", "description": "Compra",
                 "creditCardMetadata": {"billId": "fat-1"}},
            ],
        }
        self.investimentos = [{"id": "inv1", "type": "FIXED_INCOME", "subtype": "CDB",
                               "name": "CDB Ficticio", "issuer": "Banco X", "balance": 1000,
                               "rate": 100, "rateType": "CDI", "dueDate": "2027-01-10T00:00:00.000Z",
                               "date": "2026-12-06T00:00:00.000Z"}]
        self.emprestimos = [{"id": "emp1", "productName": "Capital de giro", "contractAmount": 9000,
                             "payments": {"contractOutstandingBalance": 7000},
                             "installments": {"totalNumberOfInstallments": 12,
                                              "paidInstallments": 3},
                             "dueDate": "2027-12-01T00:00:00.000Z"}]


@pytest.fixture
def falsa(monkeypatch):
    estado = PluggyFicticia()
    monkeypatch.setattr(pluggy, "buscar_item", lambda i: copy.deepcopy(estado.item))
    monkeypatch.setattr(pluggy, "listar_contas", lambda i: copy.deepcopy(estado.contas))
    monkeypatch.setattr(pluggy, "listar_transacoes",
                        lambda c: copy.deepcopy(estado.transacoes.get(c, [])))
    monkeypatch.setattr(pluggy, "listar_investimentos", lambda i: copy.deepcopy(estado.investimentos))
    monkeypatch.setattr(pluggy, "listar_emprestimos", lambda i: copy.deepcopy(estado.emprestimos))
    monkeypatch.setattr(pluggy_sincronizacao, "hoje_em_sao_paulo", lambda: date(2026, 12, 7))
    return estado


@pytest.fixture
def sincronizar(engine, base_limpa):
    from sqlalchemy.orm import Session

    def rodar():
        with Session(engine) as db:
            pluggy_sincronizacao.sincronizar_item(db, ITEM_FICTICIO)

    def consultar(sql):
        with engine.connect() as conn:
            return conn.execute(text(sql)).all()

    rodar.consultar = consultar
    return rodar


def test_sincroniza_contas_com_banco_derivado(falsa, sincronizar):
    sincronizar()
    contas = {c.conta_id: c for c in sincronizar.consultar(
        "SELECT * FROM operacao.pluggy_contas")}
    assert contas["cc1"].banco == "Santander" and contas["cart1"].banco == "Santander"
    assert float(contas["cc1"].aplicacao_automatica) == 50
    assert float(contas["cc1"].cheque_especial_limite) == 1000
    assert float(contas["cc1"].cheque_especial_usado) == 10
    assert float(contas["cart1"].cartao_limite) == 5000
    assert float(contas["cart1"].cartao_disponivel) == 4939.84
    assert float(contas["cart1"].cartao_pagamento_minimo) == 20
    assert contas["cart1"].cartao_vencimento == date(2026, 12, 20)
    (item,) = sincronizar.consultar(
        "SELECT banco, atualizado_na_pluggy, proxima_sincronizacao, consentimento_expira"
        " FROM operacao.pluggy_itens")
    assert item.banco == "Santander"
    assert item.atualizado_na_pluggy and item.proxima_sincronizacao and item.consentimento_expira


def test_foto_do_dia_sobrescreve_no_mesmo_dia(falsa, sincronizar):
    sincronizar()
    falsa.contas[0]["balance"] = 120
    sincronizar()
    linhas = sincronizar.consultar(
        "SELECT dia, saldo, aplicacao_automatica FROM operacao.pluggy_saldos_diarios"
        " WHERE conta_id = 'cc1'")
    assert len(linhas) == 1
    assert linhas[0].dia == date(2026, 12, 7) and float(linhas[0].saldo) == 120
    assert float(linhas[0].aplicacao_automatica) == 50


@pytest.mark.parametrize("numero, disponivel", [
    ("033/0001/1234", 150),   # Santander: saldo + aplicação automática
    ("341/0001/1234", 100),   # Itaú: só o saldo
    ("999/0001/1234", None),  # banco sem regra: desconhecido
])
def test_foto_grava_disponivel_pela_regra_do_banco(falsa, sincronizar, numero, disponivel):
    falsa.contas[0]["bankData"]["transferNumber"] = numero
    sincronizar()
    fotos = dict(sincronizar.consultar(
        "SELECT conta_id, disponivel FROM operacao.pluggy_saldos_diarios"))
    assert (None if fotos["cc1"] is None else float(fotos["cc1"])) == disponivel
    assert fotos["cart1"] is None  # cartão nunca entra no disponível


def test_020_view_tem_um_item_por_banco(engine, base_limpa):
    from uuid import uuid4

    with engine.begin() as c:
        ids = {}
        for nome, banco, removido, com_conta, quando in [
            ("velho", "Santander", False, True, "2026-12-01"),
            ("novo", "Santander", False, True, "2026-12-05"),
            ("removido", "Santander", True, True, "2026-12-07"),
            ("sem_conta", "Santander", False, False, "2026-12-08"),
            ("itau", "Itaú", False, True, "2026-12-03"),
        ]:
            ids[nome] = str(uuid4())
            c.execute(text(
                "INSERT INTO operacao.pluggy_itens (item_id, banco, status, removido_em,"
                " atualizado_na_pluggy) VALUES (:i, :b, 'UPDATED',"
                " CASE WHEN :r THEN now() END, CAST(:q AS timestamptz))"),
                {"i": ids[nome], "b": banco, "r": removido, "q": quando})
            if com_conta:
                c.execute(text("INSERT INTO operacao.pluggy_contas (conta_id, item_id, nome,"
                               " tipo, saldo) VALUES (:c, :i, 'Conta', 'BANK', 0)"),
                          {"c": "c-" + nome, "i": ids[nome]})
        linhas = dict(c.execute(text(
            "SELECT banco, item_id::text FROM operacao.itens_escolhidos")).all())
    assert linhas == {"Santander": ids["novo"], "Itaú": ids["itau"]}


def test_extrato_grava_derivados(falsa, sincronizar):
    sincronizar()
    sincronizar()
    ts = {t.transacao_id: t for t in sincronizar.consultar(
        "SELECT * FROM operacao.pluggy_transacoes")}
    assert len(ts) == 3
    assert ts["t1"].classe == "externo"
    assert ts["t1"].contraparte_documento == "11222333000181"
    assert ts["t1"].contraparte_tipo_documento == "CNPJ"
    assert ts["t1"].metodo == "PIX" and ts["t1"].descricao_bruta == "PIX RECEB"
    assert ts["t1"].data == date(2026, 12, 1) and ts["t1"].tipo == "CREDIT"
    assert float(ts["t1"].valor_caixa) == 500
    assert float(ts["t3"].valor_caixa) == -60.16
    assert ts["t3"].fatura_id == "fat-1"
    assert ts["t3"].payload["id"] == "t3"


def test_documento_de_socio_grava_classe_socio(falsa, sincronizar, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "SOCIOS_DOCUMENTOS", CNPJ_FICTICIO_CLIENTE)
    sincronizar()
    ts = {t.transacao_id: t for t in sincronizar.consultar(
        "SELECT transacao_id, classe FROM operacao.pluggy_transacoes")}
    assert ts["t1"].classe == "socio"
    assert ts["t2"].classe == "externo"


def test_pendente_que_some_e_apagado(falsa, sincronizar):
    falsa.transacoes["cc1"] = [
        {"id": "p1", "date": "2026-12-05T00:00:00.000Z", "amount": -10, "type": "DEBIT",
         "status": "PENDING", "description": "Pendente"},
        {"id": "p2", "date": "2026-12-04T00:00:00.000Z", "amount": -20, "type": "DEBIT",
         "status": "POSTED", "description": "Efetivada"},
    ]
    falsa.transacoes["cart1"] = []
    sincronizar()
    assert len(sincronizar.consultar("SELECT 1 FROM operacao.pluggy_transacoes")) == 2
    falsa.transacoes["cc1"] = falsa.transacoes["cc1"][1:]
    sincronizar()
    assert [t.transacao_id for t in sincronizar.consultar(
        "SELECT transacao_id FROM operacao.pluggy_transacoes")] == ["p2"]


def test_investimento_e_emprestimo_gravados(falsa, sincronizar):
    sincronizar()
    (inv,) = sincronizar.consultar("SELECT * FROM operacao.pluggy_investimentos")
    assert inv.investimento_id == "inv1" and float(inv.saldo) == 1000
    assert float(inv.taxa) == 100 and inv.tipo_taxa == "CDI"
    assert inv.vencimento == date(2027, 1, 10) and inv.data_posicao == date(2026, 12, 6)
    (emp,) = sincronizar.consultar("SELECT * FROM operacao.pluggy_emprestimos")
    assert emp.emprestimo_id == "emp1" and emp.produto == "Capital de giro"
    assert float(emp.valor_contratado) == 9000 and float(emp.saldo_devedor) == 7000
    assert (emp.parcelas_total, emp.parcelas_pagas) == (12, 3)
    assert emp.vencimento_final == date(2027, 12, 1)


def test_item_sem_conta_corrente_fica_sem_banco(falsa, sincronizar):
    falsa.contas = [falsa.contas[1]]
    falsa.transacoes = {}
    sincronizar()
    assert sincronizar.consultar("SELECT banco FROM operacao.pluggy_itens") == [(None,)]


def test_investimento_so_com_taxa_anual_fixa(falsa, sincronizar):
    falsa.investimentos = [{"id": "inv2", "type": "FIXED_INCOME", "balance": 500,
                            "fixedAnnualRate": 12.5}]
    sincronizar()
    (inv,) = sincronizar.consultar("SELECT taxa FROM operacao.pluggy_investimentos")
    assert float(inv.taxa) == 12.5


# ---------------------------------------------------------------- job diário de reserva
ID_A = "00000000-0000-4000-8000-00000000000a"
ID_B = "00000000-0000-4000-8000-00000000000b"
ID_C = "00000000-0000-4000-8000-00000000000c"


@pytest.fixture
def job(engine, base_limpa, monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace

    from sqlalchemy.orm import sessionmaker

    from app.jobs import sincronizar_pluggy

    monkeypatch.setattr(sincronizar_pluggy, "SessionLocal", sessionmaker(bind=engine))

    @contextmanager
    def sem_registro(*a, **k):
        yield SimpleNamespace()

    monkeypatch.setattr(sincronizar_pluggy, "registrar_execucao", sem_registro)

    def item(item_id, status, removido=False):
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO operacao.pluggy_itens (item_id, status, removido_em)"
                " VALUES (:i, :s, CASE WHEN CAST(:r AS boolean) THEN now() END)"),
                {"i": item_id, "s": status, "r": removido})

    chamadas = []
    return SimpleNamespace(modulo=sincronizar_pluggy, item=item, chamadas=chamadas, mp=monkeypatch)


def test_job_pula_item_esperando_usuario(job):
    job.item(ID_A, "UPDATED")
    job.item(ID_B, "WAITING_USER_INPUT")
    job.item(ID_C, "UPDATED", removido=True)
    job.mp.setattr(job.modulo, "sincronizar_item", lambda db, i: job.chamadas.append(i))
    assert job.modulo.main([]) == 0
    assert job.chamadas == [ID_A]


def test_job_segue_quando_um_item_falha(job):
    job.item(ID_A, "UPDATED")
    job.item(ID_B, "UPDATED")

    def falsa(db, item_id):
        job.chamadas.append(item_id)
        if item_id == ID_A:
            raise pluggy.ErroPluggy("fora do ar")

    job.mp.setattr(job.modulo, "sincronizar_item", falsa)
    assert job.modulo.main([]) == 1
    assert job.chamadas == [ID_A, ID_B]


def test_job_grava_o_erro_no_item_que_falhou(job, engine):
    job.item(ID_A, "UPDATED")

    def falsa(db, item_id):
        raise pluggy.ErroPluggy("fora do ar")

    job.mp.setattr(job.modulo, "sincronizar_item", falsa)
    assert job.modulo.main([]) == 1
    with engine.connect() as conn:
        erro = conn.execute(text("SELECT erro FROM operacao.pluggy_itens WHERE item_id = :i"),
                            {"i": ID_A}).scalar_one()
    assert "fora do ar" in erro
