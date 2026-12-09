"""`extrair_contas --so-reconferir`: o modo do botão "puxar baixas".

Sem rede e sem banco: a API do Tiny é uma classe pequena e o banco é um objeto vazio,
porque o que se testa aqui é a orquestração (o que é pesquisado, o que é detalhado, o
código de saída e a contagem `reconferida`).
"""
from contextlib import contextmanager

import pytest

from app.core.config import settings
from app.jobs import extrair_contas
from app.services.execucao import Registro
from app.services.tiny_api import TinyAPIError


class ApiFalsa:
    def __init__(self, em_aberto=(), falha_pesquisa=False, falha_obter=()):
        self.em_aberto = [{"id": i} for i in em_aberto]
        self.falha_pesquisa = falha_pesquisa
        self.falha_obter = set(falha_obter)
        self.janela_chamada = 0
        self.em_aberto_chamada = 0
        self.obtidas: list[str] = []

    def pesquisar_contas(self, tipo, inicio, fim):
        self.janela_chamada += 1
        return iter(())

    def pesquisar_contas_em_aberto(self, tipo):
        self.em_aberto_chamada += 1
        return self._paginas()

    def _paginas(self):
        # gerador, como o de verdade: a falha só aparece ao iterar
        if self.falha_pesquisa:
            raise TinyAPIError("pesquisa fora do ar")
        yield from self.em_aberto

    def obter_conta(self, tipo, id_tiny):
        self.obtidas.append(id_tiny)
        if id_tiny in self.falha_obter:
            raise TinyAPIError("erro ao obter")
        return {"id": id_tiny}


class BancoFalso:
    def close(self):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass


@pytest.fixture
def rodar(monkeypatch):
    """`rodar(api, *args)` executa `main` e devolve (código, registro)."""
    registros: list[Registro] = []

    @contextmanager
    def registrar(job, argumentos=""):
        registro = Registro()
        registros.append(registro)
        yield registro

    def _rodar(api, *args, no_banco=("1", "2", "3"), dry_run=True):
        monkeypatch.setattr(extrair_contas, "TinyAPI", lambda *a, **k: api)
        monkeypatch.setattr(extrair_contas, "SessionLocal", BancoFalso)
        monkeypatch.setattr(extrair_contas, "registrar_execucao", registrar)
        monkeypatch.setattr(settings, "TINY_TOKEN", "token-de-teste")
        monkeypatch.setattr(extrair_contas, "ids_em_aberto_no_banco",
                            lambda db, tipo: list(no_banco))
        monkeypatch.setattr(extrair_contas, "registros_por_id", lambda db, tipo, ids: {})
        monkeypatch.setattr(extrair_contas, "resumo_confere",
                            lambda tipo, registro, resumo: resumo["id"] in ("1", "2"))
        monkeypatch.setattr(extrair_contas, "salvar_conta",
                            lambda db, tipo, conta, dry_run=False: {
                                "acao": "atualizada", "mudancas": {}, "id_tiny": conta["id"],
                                "situacao": "pago"})
        if not dry_run:  # a cobrança tem teste próprio; aqui só a orquestração da carga
            monkeypatch.setattr("app.services.cobranca.sincronizar", lambda db, hoje: {})
        extra = ["--dry-run"] if dry_run else []
        codigo = extrair_contas.main(["--tipo", "receber", *extra, "--espera", "0", *args])
        return codigo, registros[0]

    return _rodar


def test_so_reconferir_nao_pesquisa_janela(rodar):
    api = ApiFalsa(em_aberto=["1", "2"])
    rodar(api, "--so-reconferir")
    assert api.janela_chamada == 0
    assert api.em_aberto_chamada == 1


def test_so_reconferir_obtem_so_quem_saiu(rodar):
    api = ApiFalsa(em_aberto=["1", "2"])
    codigo, _ = rodar(api, "--so-reconferir")
    assert codigo == 0
    assert api.obtidas == ["3"]


def test_pesquisa_falha_sai_3(rodar):
    api = ApiFalsa(falha_pesquisa=True)
    codigo, registro = rodar(api, "--so-reconferir")
    assert codigo == 3
    assert "receber: reconferida" not in registro.contagens
    assert registro.falhou is True


def test_obter_falha_sai_4_e_marca_reconferida(rodar):
    api = ApiFalsa(em_aberto=["1", "2"], falha_obter=["3"])
    codigo, registro = rodar(api, "--so-reconferir", dry_run=False)
    assert codigo == 4
    assert registro.contagens["receber: reconferida"] == 1


def test_carga_diaria_inalterada(rodar):
    api = ApiFalsa(em_aberto=["1", "2"])
    codigo, registro = rodar(api, dry_run=False)
    assert codigo == 0
    assert api.janela_chamada == 1
    assert api.em_aberto_chamada == 1
    assert registro.contagens["receber: reconferida"] == 1


def test_dry_run_nao_marca_reconferida(rodar):
    api = ApiFalsa(em_aberto=["1", "2"])
    codigo, registro = rodar(api, "--so-reconferir")  # dry-run por padrão na fixture
    assert codigo == 0
    assert "receber: reconferida" not in registro.contagens


def test_sem_reconferir_nao_marca_reconferida(rodar):
    api = ApiFalsa()
    _, registro = rodar(api, "--sem-reconferir")
    assert "receber: reconferida" not in registro.contagens


def test_modos_sao_exclusivos(rodar):
    with pytest.raises(SystemExit):
        extrair_contas.montar_argumentos(["--so-reconferir", "--sem-reconferir"])
