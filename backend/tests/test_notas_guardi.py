"""Nota criada e emitida pelo Guardi (migration 026). Sem rede: o Tiny aqui é falso.

O que se tranca: nota emitida não se desfaz, então nada se repete às cegas; o que vai à
SEFAZ é o que o cartão mostrou; e a única escrita aberta ao agente não abre as outras.
"""
import copy
import importlib
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.core import nota_guardi as regras
from app.core.config import settings
from app.core.security import ESCRITAS_DO_AGENTE
from app.services import notas_guardi as notas
from app.services.tiny_api import TinyAPIError, TinyConexaoPerdida
from tests.conftest import RAIZ
from tests.test_token_agente import _rotas_get, chave_configurada, token  # noqa: F401

# `from app.api.endpoints import nota_guardi` daria o router: o pacote usa o mesmo nome.
rota = importlib.import_module("app.api.endpoints.nota_guardi")
EMAIL = "fin@healthsafetytech.com"
CORPO = "3526121234567800010055001000001234100005678"
CHAVE = CORPO + regras.digito_da_chave(CORPO)


@pytest.fixture(scope="module", autouse=True)
def tabelas(engine):
    with engine.begin() as c:
        # Sem derrubar o schema: outros módulos deixam tabelas nele para os seguintes.
        c.execute(text("CREATE SCHEMA IF NOT EXISTS operacao"))
        c.execute(text("DROP TABLE IF EXISTS operacao.notas_guardi"))
        c.execute(text("CREATE TABLE IF NOT EXISTS operacao.execucoes_job (id bigserial PRIMARY KEY,"
            " job text, fim timestamptz, resultado text)"))
        c.execute(text("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dbt')"
                       " THEN CREATE ROLE dbt; END IF; END $$"))
        # Só o que `montar` lê, numa cópia à parte: outros módulos têm as suas `tiny.*`.
        for t in ("itens_nota", "notas_fiscais", "estoque", "clientes"):
            c.execute(text(f"DROP TABLE IF EXISTS tiny.{t} CASCADE"))
        c.execute(text("CREATE TABLE tiny.clientes (id int PRIMARY KEY, cpf_cnpj text, nome text, tipo_pessoa"
                       " char(1), ie text, endereco text, numero text, complemento text, bairro text, cep text,"
                       " cidade text, uf char(2), fone text, email text)"))
        c.execute(text("CREATE TABLE tiny.estoque (id int PRIMARY KEY, nome text, codigo int, unidade text,"
                       " preco numeric(10,2), situacao char(1))"))
        c.execute(text("CREATE TABLE tiny.notas_fiscais (id int PRIMARY KEY, id_vendedor text,"
                       " nome_vendedor text, data_emissao date)"))
        c.execute(text("CREATE TABLE tiny.itens_nota (id serial, id_nota int, id_produto text, ncm text)"))
        c.execute(text("INSERT INTO tiny.clientes (id, cpf_cnpj, nome, tipo_pessoa, ie, uf) VALUES"
                       " (1, '12.345.678/0001-00', 'Cliente Exemplo', 'J', '123', 'SP'),"
                       " (2, '12.345.678/0002-00', 'Cliente PE', 'J', '123', 'PE')"))
        c.execute(text("INSERT INTO tiny.estoque VALUES (10, 'Aparelho', 5, 'UN', 1000, 'A'),"
                       " (11, 'Fora de linha', 6, 'UN', 10, 'I'), (12, 'Sem preço', 7, 'UN', 0, 'A')"))
        c.execute(text("INSERT INTO tiny.notas_fiscais VALUES (1, '77', 'Vendas Um', current_date),"
                       " (2, '78', 'Vendas Dois', current_date)"))
        c.execute(text("INSERT INTO tiny.itens_nota (id_nota, id_produto, ncm) VALUES (1, '10', '9027.89.99')"))
    raw = engine.raw_connection()
    try:
        raw.cursor().execute((RAIZ / "migrations" / "026_notas_guardi.sql").read_text(encoding="utf-8"))
        raw.commit()
    finally:
        raw.close()
    yield
    with engine.begin() as c:
        c.execute(text("DROP TABLE operacao.notas_guardi"))
        for t in ("itens_nota", "notas_fiscais", "estoque", "clientes"):
            c.execute(text(f"DROP TABLE IF EXISTS tiny.{t} CASCADE"))


class Tiny:
    """O Tiny de mentira: guarda a nota incluída e a devolve como o `obter` devolve."""
    def __init__(self):
        self.incluidas, self.emitidas, self.nf = [], [], None
        self.erro_incluir = self.erro_emitir = None
        self.situacao_depois = "6"

    def incluir_nota(self, nota):
        self.incluidas.append(nota)
        if self.erro_incluir:
            raise self.erro_incluir
        total = sum(int(i["item"]["quantidade"]) * Decimal(i["item"]["valor_unitario"]) for i in nota["itens"])
        cfop = {v: k for k, v in NATUREZAS.items()}[nota["id_natureza_operacao"]]
        self.nf = {"id": "900", "numero": "10", "serie": "1", "situacao": "1", "descricao_situacao": "Pendente",
                   "natureza_operacao": regras.NATUREZAS[cfop], "cliente": nota["cliente"], "obs": nota["obs"],
                   "itens": [{"item": {**i["item"], "valor_total": i["item"]["valor_unitario"]}} for i in nota["itens"]],
                   "valor_nota": str(total), "frete_por_conta": nota["frete_por_conta"]}
        return "900"

    def obter_nota(self, _id):
        return copy.deepcopy(self.nf)

    def emitir_nota(self, id_tiny):
        self.emitidas.append(id_tiny)
        self.nf["situacao"] = self.situacao_depois
        if self.erro_emitir:
            raise self.erro_emitir
        return {"situacao": "autorizado"}

    def link_da_nota(self, _id):
        return "https://exemplo.test/danfe.pdf"


NATUREZAS = {"5102": 1, "6102": 2, "6108": 3, "5916": 4, "6916": 5}


@pytest.fixture
def tiny(monkeypatch, engine):
    with engine.begin() as c:
        c.execute(text("TRUNCATE operacao.notas_guardi"))
    falso = Tiny()
    monkeypatch.setattr(rota, "cliente_tiny", lambda: falso)
    monkeypatch.setattr(settings, "NOTAS_GUARDI_ATIVO", True)
    monkeypatch.setattr(settings, "NOTAS_GUARDI_EMAILS", f"outra@healthsafetytech.com, {EMAIL.upper()}")
    monkeypatch.setattr(settings, "NOTAS_GUARDI_NATUREZAS", str(NATUREZAS).replace("'", '"'))
    monkeypatch.setattr(settings, "NOTAS_GUARDI_BANCO", "Banco Exemplo")
    return falso


@pytest.fixture
def h(criar_usuario):
    criar_usuario("fin", papel="financeiro", email=EMAIL)
    return token(sub=EMAIL)


def venda(**muda):
    return {"tipo": "venda", "cliente_id": 1, "itens": [{"produto_id": 10, "quantidade": 2}], "series": ["A1", "A2"],
            "frete": "R", "forma_pagamento": "boleto", "prazos": [30, 60], "vendedor": "vendas um", **muda}


def retorno(**muda):
    return {"tipo": "retorno_conserto", "cliente_id": 1, "series": ["A1"], "remessa_chave": CHAVE,
            "remessa_emissao": "2026-12-01",
            "itens": [{"produto_id": 10, "quantidade": 1, "valor_unitario": "800.00"}], **muda}


def criar(client, h, corpo=None, pedido=None):
    return client.post("/notas_guardi/", headers=h, json={**(corpo or venda()), "pedido": pedido or str(uuid.uuid4())})


def emitir(client, h, nota):
    return client.post(f"/notas_guardi/{nota['id']}/emitir", headers=h, json={"impressao": nota["impressao"]})


# ------------------------------------------------------------------------- quem entra

def test_desligada_recusa_e_nao_chama_o_tiny(client, h, tiny, monkeypatch):
    monkeypatch.setattr(settings, "NOTAS_GUARDI_ATIVO", False)
    assert criar(client, h).status_code == 503
    assert client.post("/notas_guardi/previa", headers=h, json=venda()).status_code == 503
    assert tiny.incluidas == []


def test_fora_da_lista_ou_do_papel_403(client, h, criar_usuario, tiny, monkeypatch):
    criar_usuario("joao", papel="comum", email="joao@healthsafetytech.com")
    monkeypatch.setattr(settings, "NOTAS_GUARDI_EMAILS", "joao@healthsafetytech.com")
    assert criar(client, h).status_code == 403  # financeiro, mas fora da lista
    assert criar(client, token(sub="joao@healthsafetytech.com")).status_code == 403  # na lista, sem o papel
    monkeypatch.setattr(settings, "NOTAS_GUARDI_EMAILS", "")
    assert criar(client, h).status_code == 403
    assert tiny.incluidas == []


def test_escritas_do_agente_existem_e_sao_so_estas():
    todas = {(m, c) for c, ms in _rotas_get() for m in ms}
    assert ESCRITAS_DO_AGENTE <= todas
    assert all(m == "POST" and c.startswith("/notas_guardi/") for m, c in ESCRITAS_DO_AGENTE)


def test_nenhuma_outra_escrita_aceita_o_agente(client, h, tiny):
    for caminho, metodos in _rotas_get():
        for m in set(metodos) - {"GET", "HEAD", "OPTIONS"}:
            if (m, caminho) in ESCRITAS_DO_AGENTE or caminho.startswith(("/auth", "/pluggy/webhook")):
                continue
            r = client.request(m, caminho.replace("{", "").replace("}", ""), headers=h, json={})
            assert r.status_code == 403, (m, caminho, r.status_code)


def test_capacidades_so_lista_a_escrita_para_quem_emite(client, h, tiny, monkeypatch):
    def posts():
        rotas = client.get("/agente/capacidades", headers=h).json()["rotas"]
        return {(m, r) for m, r in rotas if m != "GET"}
    assert posts() == ESCRITAS_DO_AGENTE
    monkeypatch.setattr(settings, "NOTAS_GUARDI_ATIVO", False)
    assert posts() == set()


# --------------------------------------------------------------------------- a prévia

def test_previa_da_venda(client, h, tiny, engine):
    r = client.post("/notas_guardi/previa", headers=h, json=venda()).json()
    assert (r["resumo"]["natureza"], r["resumo"]["total"], r["resumo"]["vendedor"]) == ("6102", "2000.00", "Vendas Um")
    assert "Prazo para pagamento 30/60D" in r["resumo"]["observacao"] and "Banco Exemplo" in r["resumo"]["observacao"]
    assert r["avisos"] == [] and tiny.incluidas == []
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM operacao.notas_guardi")).scalar() == 0


def test_preco_e_natureza_fora_do_costume_avisam(client, h, tiny):
    corpo = venda(natureza="6108", itens=[{"produto_id": 10, "quantidade": 2, "valor_unitario": "900"}])
    avisos = client.post("/notas_guardi/previa", headers=h, json=corpo).json()["avisos"]
    assert any("R$ 900,00" in a and "R$ 1.000,00" in a for a in avisos)
    assert any("6108" in a and "6102" in a for a in avisos)


@pytest.mark.parametrize("corpo,trecho", [
    (venda(cliente_id=99), "cliente"), (venda(natureza="5102"), "6102 ou 6108"),
    (venda(frete=None), "frete"), (venda(vendedor="vendas"), "mais de um vendedor"),
    (venda(vendedor="ninguém"), "não achei esse vendedor"), (venda(prazos=[]), "prazo"),
    (venda(itens=[{"produto_id": 11, "quantidade": 1}]), "não está ativo"),
    (venda(itens=[{"produto_id": 12, "quantidade": 1}]), "sem preço"),
    (retorno(remessa_chave=CHAVE[:-1]), "44 números"), (retorno(remessa_emissao="2026-11-30"), "não bate"),
    (retorno(remessa_emissao=None), "nota de remessa"),
    (retorno(itens=[{"produto_id": 10, "quantidade": 1}]), "falta o valor"),
])
def test_pedido_incompleto_ou_errado_explica(client, h, tiny, corpo, trecho):
    r = client.post("/notas_guardi/previa", headers=h, json=corpo)
    assert r.status_code == 422 and trecho in r.json()["detail"], r.text


def test_natureza_sem_id_configurado_recusa(client, h, tiny, monkeypatch):
    """O Tiny troca natureza desconhecida pela padrão, sem erro: melhor não criar."""
    for torto in (None, "", "{", "[1]", '{"5102": 1}'):
        monkeypatch.setattr(settings, "NOTAS_GUARDI_NATUREZAS", torto)
        r = criar(client, h)
        assert r.status_code == 422 and "configurada" in r.json()["detail"]
    assert tiny.incluidas == []


# --------------------------------------------------------------------------- criar

def test_criar_venda_manda_o_corpo_certo(client, h, tiny):
    r = criar(client, h).json()
    assert (r["estado"], r["avisos"], r["impedimentos"]) == ("pendente", [], [])
    corpo = tiny.incluidas[0]
    assert corpo["cliente"]["atualizar_cliente"] == "N"
    assert (corpo["id_natureza_operacao"], corpo["id_vendedor"]) == (2, "77")
    assert [p["parcela"]["valor"] for p in corpo["parcelas"]] == ["1000.00", "1000.00"]


def test_criar_retorno_nao_leva_pagamento_nem_frete(client, h, tiny):
    assert criar(client, h, retorno()).json()["estado"] == "pendente"
    corpo = tiny.incluidas[0]
    assert corpo["frete_por_conta"] == "S" and not {"parcelas", "forma_pagamento", "id_vendedor"} & set(corpo)
    assert corpo["itens"][0]["item"]["valor_unitario"] == "800.00"


def test_centavos_sobram_na_ultima_parcela():
    ps = notas.parcelas(Decimal("100.00"), [30, 60, 90], "boleto")
    assert [p["parcela"]["valor"] for p in ps] == ["33.33", "33.33", "33.34"]


def test_mesmo_pedido_duas_vezes_cria_uma(client, h, tiny):
    p = str(uuid.uuid4())
    a, b = criar(client, h, pedido=p).json(), criar(client, h, pedido=p).json()
    assert a["id"] == b["id"] and len(tiny.incluidas) == 1


def test_criar_sem_resposta_fica_desconhecido_e_nao_repete(client, h, tiny):
    tiny.erro_incluir = TinyConexaoPerdida("caiu")
    p = str(uuid.uuid4())
    r = criar(client, h, pedido=p).json()
    assert r["estado"] == "desconhecido" and "Confira no Tiny" in r["erro"]
    assert criar(client, h, pedido=p).json()["estado"] == "desconhecido"
    assert emitir(client, h, {"id": r["id"], "impressao": "x"}).status_code == 409
    assert len(tiny.incluidas) == 1 and tiny.emitidas == []


def test_tiny_recusa_criar(client, h, tiny):
    tiny.erro_incluir = TinyAPIError("NCM inválido")
    r = criar(client, h).json()
    assert (r["estado"], r["erro"]) == ("falhou", "NCM inválido")


# --------------------------------------------------------------------------- emitir

def test_emitir(client, h, tiny):
    nota = criar(client, h).json()
    r = emitir(client, h, nota).json()
    assert (r["estado"], r["erro"]) == ("emitida", None) and r["link"].endswith(".pdf")
    assert emitir(client, h, nota).json()["estado"] == "emitida"  # segundo clique
    assert tiny.emitidas == ["900"]


def test_nota_alterada_depois_do_cartao_nao_sai(client, h, tiny):
    nota = criar(client, h).json()
    tiny.nf["itens"][0]["item"]["valor_unitario"] = "1.00"
    r = emitir(client, h, nota)
    assert r.status_code == 409 and "mudou no Tiny" in r.json()["detail"] and tiny.emitidas == []
    relida = client.get(f"/notas_guardi/{nota['id']}", headers=h).json()
    assert any("itens" in a for a in relida["avisos"])
    assert emitir(client, h, relida).json()["estado"] == "emitida"


@pytest.mark.parametrize("campo,valor", [("natureza_operacao", "CFOP 6949 - Outra saída"), ("natureza_operacao", ""),
                                         ("situacao", "3"), ("cliente", {"nome": "Outro", "cpf_cnpj": "1"})])
def test_impedimento_nao_se_confirma(client, h, tiny, campo, valor):
    nota = criar(client, h).json()
    tiny.nf[campo] = valor
    relida = client.get(f"/notas_guardi/{nota['id']}", headers=h).json()
    assert relida["impedimentos"]
    assert emitir(client, h, relida).status_code == 409 and tiny.emitidas == []


def test_observacao_cortada_pelo_tiny_avisa(client, h, tiny):
    nota = criar(client, h).json()
    tiny.nf["obs"] = tiny.nf["obs"][:100]
    assert any("cortada" in a for a in client.get(f"/notas_guardi/{nota['id']}", headers=h).json()["avisos"])


def test_emitir_sem_resposta_nao_libera_segundo_envio(client, h, tiny, engine):
    """O Tiny ainda pode estar mandando: "pendente" lido na hora não prova que não saiu."""
    tiny.erro_emitir, tiny.situacao_depois = TinyConexaoPerdida("caiu"), "1"
    nota = criar(client, h).json()
    assert emitir(client, h, nota).json()["estado"] == "desconhecido"
    assert client.get(f"/notas_guardi/{nota['id']}", headers=h).json()["estado"] == "desconhecido"
    assert emitir(client, h, nota).status_code == 409 and len(tiny.emitidas) == 1
    with engine.begin() as c:
        c.execute(text("UPDATE operacao.notas_guardi SET atualizado_em = now() - interval '6 minutes'"))
    assert client.get(f"/notas_guardi/{nota['id']}", headers=h).json()["estado"] == "pendente"


def test_emitir_sem_resposta_mas_autorizada(client, h, tiny):
    tiny.erro_emitir = TinyConexaoPerdida("caiu")
    r = emitir(client, h, criar(client, h).json()).json()
    assert (r["estado"], r["erro"]) == ("emitida", None)


def test_rejeitada_mostra_o_motivo_e_pode_tentar_de_novo(client, h, tiny):
    tiny.erro_emitir, tiny.situacao_depois = TinyAPIError("Rejeição 539"), "5"
    nota = criar(client, h).json()
    r = emitir(client, h, nota).json()
    assert (r["estado"], r["erro"]) == ("rejeitada", "Rejeição 539")
    tiny.erro_emitir, tiny.situacao_depois = None, "6"
    assert emitir(client, h, r).json()["estado"] == "emitida"


def test_nota_de_outra_pessoa_nao_existe_para_mim(client, h, tiny, criar_usuario):
    nota = criar(client, h).json()
    criar_usuario("outra", papel="financeiro", email="outra@healthsafetytech.com")
    outra = token(sub="outra@healthsafetytech.com")
    assert client.get(f"/notas_guardi/{nota['id']}", headers=outra).status_code == 404
    assert emitir(client, outra, nota).status_code == 404 and tiny.emitidas == []
