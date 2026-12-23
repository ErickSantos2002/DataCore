"""Criar e emitir nota no Tiny. Sem rede: o Tiny não tem ambiente de teste.

Emitir manda à SEFAZ: repetir às cegas depois de um timeout emitiria de novo, e o e-mail ao
cliente sai por padrão se ninguém disser que não.
"""
import json

import pytest
import requests

from app.services.tiny_api import TinyAPI, TinyAPIError, TinyConexaoPerdida
from tests.test_tiny_api_baixar import Resposta, Sessao, sem_espera  # noqa: F401

NOTA = {"cliente": {"nome": "Cliente Exemplo"}, "itens": []}
INCLUIDA = {"retorno": {"status": "OK", "registros": [
    {"registro": {"sequencia": "1", "status": "OK", "id": 987, "numero": "10"}}]}}
EMITIDA = {"retorno": {"status": "OK", "nota_fiscal": {"situacao": "autorizado", "chave_acesso": "1" * 44}}}


def _api(sessao):
    return TinyAPI("segredo-tk", espera=0, sessao=sessao)


def _incluir(s):
    return _api(s).incluir_nota(NOTA)


def _emitir(s):
    return _api(s).emitir_nota("987")


def test_incluir_manda_a_nota_e_devolve_o_id():
    s = Sessao(Resposta(INCLUIDA))
    assert _incluir(s) == "987"
    url, corpo, _ = s.chamadas[0]
    assert url.endswith("/nota.fiscal.incluir.php")
    assert json.loads(corpo["nota"]) == {"nota_fiscal": NOTA}


def test_emitir_nunca_manda_email_ao_cliente():
    s = Sessao(Resposta(EMITIDA))
    assert _emitir(s) == {"situacao": "autorizado", "chave_acesso": "1" * 44}
    url, corpo, _ = s.chamadas[0]
    assert url.endswith("/nota.fiscal.emitir.php")
    assert (corpo["id"], corpo["enviar_email"]) == ("987", "N")


@pytest.mark.parametrize("chamar", [_incluir, _emitir])
@pytest.mark.parametrize("falha", [requests.Timeout("token=segredo-tk"), Resposta(status=502),
                                   Resposta(json_invalido=True), Resposta({"outra": 1})],
                         ids=["timeout", "502", "ilegivel", "sem-retorno"])
def test_sem_resposta_clara_nao_repete(chamar, falha):
    s = Sessao(falha)
    with pytest.raises(TinyConexaoPerdida) as e:
        chamar(s)
    assert len(s.chamadas) == 1 and "segredo-tk" not in str(e.value)


@pytest.mark.parametrize("chamar", [_incluir, _emitir])
def test_erro_do_tiny_com_http_200_e_erro(chamar):
    corpo = {"retorno": {"status": "Erro", "codigo_erro": 31, "erros": [{"erro": "NCM inválido"}]}}
    with pytest.raises(TinyAPIError, match="NCM inválido") as e:
        chamar(Sessao(Resposta(corpo)))
    assert not isinstance(e.value, TinyConexaoPerdida)


def test_incluir_ok_sem_id_e_resultado_desconhecido():
    for registros in ([], [{"registro": {"status": "OK"}}]):
        with pytest.raises(TinyConexaoPerdida):
            _incluir(Sessao(Resposta({"retorno": {"status": "OK", "registros": registros}})))


def test_429_repete_porque_nada_foi_feito(sem_espera):  # noqa: F811
    s = Sessao(Resposta(status=429), Resposta(INCLUIDA))
    assert _incluir(s) == "987" and len(s.chamadas) == 2


def test_429_com_uma_tentativa_nao_deixa_a_pessoa_esperando(sem_espera):  # noqa: F811
    with pytest.raises(TinyAPIError, match="429"):
        TinyAPI("tk", espera=0, tentativas=1, sessao=Sessao(Resposta(status=429))).incluir_nota(NOTA)
    assert sem_espera == []
