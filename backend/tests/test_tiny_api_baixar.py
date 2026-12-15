"""Baixa de conta a receber no Tiny: o único POST do cliente. Sem rede."""
import json
from datetime import date
from decimal import Decimal

import pytest
import requests

from app.services import tiny_api
from app.services.tiny_api import (TinyAPI, TinyAPIError, TinyConexaoPerdida, TinyJaPago,
                                   historico_da_baixa)

SUFIXO = "baixado pelo DataCore (conciliação 01/12/2026)"


class Resposta:
    def __init__(self, corpo=None, status=200, json_invalido=False):
        self.corpo, self.status_code, self.json_invalido = corpo, status, json_invalido
        self.headers = {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        if self.json_invalido:
            raise ValueError("sem json")
        return self.corpo


class Sessao:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def post(self, url, data=None, timeout=None):
        self.chamadas.append((url, data, timeout))
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(autouse=True)
def sem_espera(monkeypatch):
    dormiu = []
    monkeypatch.setattr(tiny_api.time, "sleep", dormiu.append)
    return dormiu


def _baixar(sessao):
    TinyAPI("tk", espera=0, sessao=sessao).baixar_conta_receber(
        "350187089", date(2026, 12, 1), Decimal("1500.00"), "Bradesco", "hist")


def _ok(proc=2):
    return Resposta({"retorno": {"status_processamento": proc, "status": "OK", "registros": [
        {"registro": {"sequencia": "1", "status": "OK", "id": "1"}}]}})


def test_baixar_manda_campos():
    s = Sessao(_ok())
    _baixar(s)
    assert len(s.chamadas) == 1
    url, data, _ = s.chamadas[0]
    assert url == "https://api.tiny.com.br/api2/conta.receber.baixar.php"
    assert data["token"] == "tk" and data["formato"] == "json"
    conta = json.loads(data["conta"])["conta"]
    assert conta == {"id": "350187089", "data": "01/12/2026", "valorPago": 1500.0,
                     "contaDestino": "Bradesco", "historico": "hist"}


@pytest.mark.parametrize("proc", [2, 3])
def test_baixar_ok_status_2_e_3(proc):
    _baixar(Sessao(_ok(proc)))


@pytest.mark.parametrize("status_retorno", ["Erro", "OK"])
def test_baixar_ja_paga_levanta_tinyjapago(status_retorno):
    corpo = {"retorno": {"status_processamento": 2, "status": status_retorno, "registros": [
        {"registro": {"sequencia": "1", "status": "Erro", "codigo_erro": "31",
                      "erros": [{"erro": "Essa conta já foi paga."}]}}]}}
    with pytest.raises(TinyJaPago):
        _baixar(Sessao(Resposta(corpo)))


def test_baixar_ja_paga_no_retorno():
    corpo = {"retorno": {"status": "Erro", "codigo_erro": "31",
                         "erros": [{"erro": "Essa Conta JÁ FOI PAGA"}]}}
    with pytest.raises(TinyJaPago):
        _baixar(Sessao(Resposta(corpo)))


def test_baixar_ja_paga_sem_acento():
    corpo = {"retorno": {"status": "Erro", "codigo_erro": "31",
                         "erros": [{"erro": "Essa conta ja foi paga"}]}}
    with pytest.raises(TinyJaPago):
        _baixar(Sessao(Resposta(corpo)))


def test_baixar_erro_generico():
    corpo = {"retorno": {"status_processamento": 1, "status": "Erro", "codigo_erro": "2",
                         "erros": [{"erro": "token invalido"}]}}
    s = Sessao(Resposta(corpo))
    with pytest.raises(TinyAPIError, match="token invalido") as e:
        _baixar(s)
    assert not isinstance(e.value, (TinyJaPago, TinyConexaoPerdida))
    assert len(s.chamadas) == 1


def test_baixar_registro_com_erro_nao_e_sucesso():
    corpo = {"retorno": {"status": "OK", "registros": [
        {"registro": {"status": "OK"}},
        {"registro": {"status": "Erro", "erros": [{"erro": "conta inexistente"}]}}]}}
    with pytest.raises(TinyAPIError, match="conta inexistente"):
        _baixar(Sessao(Resposta(corpo)))


def test_baixar_sem_registros_e_resultado_desconhecido():
    # OK sem registros: não dá para saber se baixou; o job precisa reler o título.
    with pytest.raises(TinyConexaoPerdida):
        _baixar(Sessao(Resposta({"retorno": {"status": "OK"}})))


def test_baixar_timeout_levanta_conexao_perdida():
    s = Sessao(requests.Timeout("lento"), _ok())
    with pytest.raises(TinyConexaoPerdida):
        _baixar(s)
    assert len(s.chamadas) == 1


def test_baixar_json_invalido_levanta_conexao_perdida():
    s = Sessao(Resposta(json_invalido=True), _ok())
    with pytest.raises(TinyConexaoPerdida):
        _baixar(s)
    assert len(s.chamadas) == 1


def test_baixar_429_espera_e_repete(sem_espera):
    s = Sessao(Resposta(status=429), _ok())
    _baixar(s)
    assert len(s.chamadas) == 2
    assert tiny_api.ESPERA_APOS_BLOQUEIO in sem_espera


def test_historico_sufixo():
    assert historico_da_baixa("Ref. a NF nº 123", date(2026, 12, 1)) == \
        f"Ref. a NF nº 123 · {SUFIXO}"
    assert historico_da_baixa(None, date(2026, 12, 1)) == SUFIXO


def test_historico_corta_original_e_mantem_sufixo():
    h = historico_da_baixa("x" * 299, date(2026, 12, 1))
    assert len(h) == 300 and h.endswith(f" · {SUFIXO}")
