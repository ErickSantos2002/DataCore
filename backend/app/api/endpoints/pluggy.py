"""Open Finance pela Pluggy: teste do fluxo de conexão (sandbox, 04/12/2026).

## Por que existe

O Tiny não tem saldo bancário, e o caixa projetado parte de um número que ninguém
sabe de verdade. A ideia é ler o saldo dos bancos PJ pelo Open Finance. Esta é a
primeira etapa: provar o fluxo inteiro contra o banco fictício da Pluggy.

## O fluxo

1. A tela pede `POST /pluggy/connect-token` e abre o widget da Pluggy com ele.
2. A pessoa escolhe o banco e consente lá dentro; o widget devolve o id do item.
3. A tela pede `GET /pluggy/itens/{id}/contas` e mostra contas e saldos.

Nada é gravado ainda. Guardar o item, receber o webhook da Pluggy e atualizar o
saldo sozinho é a segunda etapa.

Só admin: saldo de banco é o dado mais sensível do sistema.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import security as acesso
from app.models.usuario import Usuario
from app.services import pluggy

router = APIRouter(prefix="/pluggy", tags=["Open Finance"])


class ConnectToken(BaseModel):
    accessToken: str


class Conta(BaseModel):
    id: str
    nome: str
    tipo: str
    subtipo: Optional[str] = None
    numero: Optional[str] = None
    saldo: Optional[float] = None
    moeda: Optional[str] = None


class ContasDoItem(BaseModel):
    item_id: str
    banco: Optional[str] = None
    status: Optional[str] = None
    contas: List[Conta]


def _traduzir(e: Exception) -> HTTPException:
    if isinstance(e, pluggy.PluggyNaoConfigurada):
        return HTTPException(status_code=503, detail="Pluggy não configurada no servidor.")
    return HTTPException(status_code=502, detail=str(e))


@router.post("/connect-token", response_model=ConnectToken)
def criar_connect_token(usuario: Usuario = Depends(acesso.ADMIN)):
    try:
        return ConnectToken(accessToken=pluggy.criar_connect_token(str(usuario.id)))
    except (pluggy.PluggyNaoConfigurada, pluggy.ErroPluggy) as e:
        raise _traduzir(e)


@router.get("/itens/{item_id}/contas", response_model=ContasDoItem)
def contas_do_item(item_id: UUID, usuario: Usuario = Depends(acesso.ADMIN)):
    # UUID no tipo do parâmetro: o id vai no caminho da chamada à Pluggy.
    try:
        item = pluggy.buscar_item(str(item_id))
        contas = pluggy.listar_contas(str(item_id))
    except (pluggy.PluggyNaoConfigurada, pluggy.ErroPluggy) as e:
        raise _traduzir(e)
    return ContasDoItem(
        item_id=str(item_id),
        banco=(item.get("connector") or {}).get("name"),
        status=item.get("status"),
        contas=[
            Conta(
                id=c["id"],
                nome=c.get("marketingName") or c.get("name") or "",
                tipo=c.get("type") or "",
                subtipo=c.get("subtype"),
                numero=c.get("number"),
                saldo=c.get("balance"),
                moeda=c.get("currencyCode"),
            )
            for c in contas
        ],
    )
