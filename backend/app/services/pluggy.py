"""Cliente mínimo da API da Pluggy (Open Finance).

Usa `requests` direto em vez do `pluggy_sdk`: são três chamadas, e a dependência a
mais não compensa.

## Autenticação

`POST /auth` com client id e secret devolve uma `apiKey` que vale 2 horas. Ela fica
guardada em memória e é renovada com folga de 10 minutos. Cada worker do gunicorn
tem a sua cópia, o que é aceitável: são poucas chamadas por dia.

As credenciais nunca saem do backend. O front recebe só o connect token, que vale
30 minutos e serve apenas para abrir o widget.
"""

import threading
import time

import requests

from app.core.config import settings

BASE_URL = "https://api.pluggy.ai"
TIMEOUT = 20
VALIDADE_API_KEY = 2 * 60 * 60
FOLGA = 10 * 60


class PluggyNaoConfigurada(Exception):
    """PLUGGY_CLIENT_ID ou PLUGGY_CLIENT_SECRET vazios."""


class ErroPluggy(Exception):
    """A Pluggy respondeu fora do 2xx ou não respondeu."""


_trava = threading.Lock()
_api_key: str | None = None
_expira_em = 0.0


def _chamar(metodo: str, caminho: str, **kwargs) -> dict:
    try:
        r = requests.request(metodo, BASE_URL + caminho, timeout=TIMEOUT, **kwargs)
    except requests.RequestException as e:
        raise ErroPluggy(f"Pluggy não respondeu: {e.__class__.__name__}") from e
    if not r.ok:
        # O corpo de erro da Pluggy traz message e code; credencial não volta nele.
        raise ErroPluggy(f"Pluggy respondeu {r.status_code} em {caminho}: {r.text[:200]}")
    return r.json()


def _chave() -> str:
    global _api_key, _expira_em
    if not (settings.PLUGGY_CLIENT_ID and settings.PLUGGY_CLIENT_SECRET):
        raise PluggyNaoConfigurada()
    with _trava:
        if _api_key and time.monotonic() < _expira_em:
            return _api_key
        dados = _chamar(
            "POST",
            "/auth",
            json={
                "clientId": settings.PLUGGY_CLIENT_ID,
                "clientSecret": settings.PLUGGY_CLIENT_SECRET,
            },
        )
        chave: str = dados["apiKey"]
        _api_key = chave
        _expira_em = time.monotonic() + VALIDADE_API_KEY - FOLGA
        return chave


def _autenticado(metodo: str, caminho: str, **kwargs) -> dict:
    return _chamar(metodo, caminho, headers={"X-API-KEY": _chave()}, **kwargs)


def criar_connect_token(client_user_id: str) -> str:
    """Token de 30 minutos para o front abrir o Pluggy Connect.

    `clientUserId` volta no item criado: é como se sabe depois quem conectou.
    """
    dados = _autenticado("POST", "/connect_token", json={"options": {"clientUserId": client_user_id}})
    return dados["accessToken"]


def buscar_item(item_id: str) -> dict:
    return _autenticado("GET", f"/items/{item_id}")


def listar_contas(item_id: str) -> list[dict]:
    return _autenticado("GET", "/accounts", params={"itemId": item_id}).get("results", [])


MAX_PAGINAS_EXTRATO = 1000  # só contra laço infinito


def listar_transacoes(conta_id: str) -> list[dict]:
    """Extrato da conta pelo `/v2/transactions`, seguindo `next` até acabar.

    O v2 recusa `pageSize` e `cursor` (400). A resposta traz `next` como query
    (`?accountId=...&after=...`), que é colada ao caminho para buscar a página seguinte.
    """
    transacoes: list[dict] = []
    pagina = _autenticado("GET", "/v2/transactions", params={"accountId": conta_id})
    for _ in range(MAX_PAGINAS_EXTRATO):
        transacoes.extend(pagina.get("results", []))
        proxima = pagina.get("next")
        if not proxima:
            return transacoes
        pagina = _autenticado("GET", "/v2/transactions" + proxima)
    raise ErroPluggy("paginação do extrato não terminou")


def listar_investimentos(item_id: str) -> list[dict]:
    return _autenticado("GET", "/investments", params={"itemId": item_id}).get("results", [])


def listar_emprestimos(item_id: str) -> list[dict]:
    return _autenticado("GET", "/loans", params={"itemId": item_id}).get("results", [])
