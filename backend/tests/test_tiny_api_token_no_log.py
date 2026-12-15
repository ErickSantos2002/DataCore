"""O token do Tiny não pode ir para o log nem para a mensagem de erro (15/12/2026: 7 linhas
do journal da VPS traziam a URL do 504 com `token=` em claro)."""
import logging

import pytest
import requests

from app.services.tiny_api import TinyAPI, TinyAPIError, sem_token

TOKEN = "abc123segredo"


class _Sessao:
    def get(self, url, params=None, timeout=None):
        raise requests.HTTPError(
            f"504 Server Error: Gateway Timeout for url: {url}?token={params['token']}&formato=json")


def test_sem_token_redige_url_e_valor_cru():
    assert sem_token(f"x?token={TOKEN}&a=1 e {TOKEN}", TOKEN) == "x?token=***&a=1 e ***"


def test_falha_de_rede_nao_grava_token(caplog, monkeypatch):
    monkeypatch.setattr("app.services.tiny_api.time.sleep", lambda s: None)
    api = TinyAPI(TOKEN, espera=0)
    api.sessao = _Sessao()
    with caplog.at_level(logging.WARNING), pytest.raises(TinyAPIError) as erro:
        api._get("contas.pagar.pesquisa.php", {})
    assert TOKEN not in caplog.text
    assert TOKEN not in str(erro.value)
    assert "token=***" in caplog.text
