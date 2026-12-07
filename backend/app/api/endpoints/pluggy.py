"""Open Finance pela Pluggy: teste do fluxo de conexão (sandbox, 04/12/2026).

## Por que existe

O Tiny não tem saldo bancário, e o caixa projetado parte de um número que ninguém
sabe de verdade. A ideia é ler o saldo dos bancos PJ pelo Open Finance. Esta é a
primeira etapa: provar o fluxo inteiro contra o banco fictício da Pluggy.

## O fluxo

1. A tela pede `POST /pluggy/connect-token` e abre o widget da Pluggy com ele.
2. A pessoa escolhe o banco e consente lá dentro; o widget devolve o id do item.
3. A tela pede `GET /pluggy/itens/{id}/contas` e mostra contas e saldos.

A tela não grava nada. Quem grava é o webhook (abaixo).

Só admin: saldo de banco é o dado mais sensível do sistema.

## O webhook (`POST /pluggy/webhook`)

A Pluggy avisa aqui quando um item é criado, atualizado, dá erro ou é removido. É a
única rota de dados sem login, porque quem chama é a Pluggy. No lugar do login, ela
manda o valor de `PLUGGY_WEBHOOK_SECRET` no parâmetro `?segredo=` da URL cadastrada
no painel dela. O header `X-Webhook-Secret` também vale, mas cadastrar header exige
a API de webhooks da Pluggy, que nesta conta vem desligada (403
WEBHOOKS_API_FEATURE_NOT_ENABLED, 04/12/2026) — o painel só aceita a URL. O segredo
na URL não vaza no nosso log: o middleware registra só o caminho, sem query string. Fica num router próprio, `webhook_router`, que o
`main.py` registra sem `PROTEGIDO`; `test_protecao.py` aceita esta rota e só ela.
O que cada aviso faz está em `services/pluggy_webhook.py`.
"""

import hmac
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import security as acesso
from app.core.config import settings
from app.models.database import SessionLocal
from app.models.usuario import Usuario
from app.services import pluggy, pluggy_webhook

router = APIRouter(prefix="/pluggy", tags=["Open Finance"])
webhook_router = APIRouter(prefix="/pluggy", tags=["Open Finance"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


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


class ItemConectado(BaseModel):
    item_id: str
    banco: Optional[str] = None
    status: Optional[str] = None
    status_execucao: Optional[str] = None
    erro: Optional[str] = None
    atualizado_na_pluggy: Optional[datetime] = None
    consentimento_expira: Optional[datetime] = None
    contas: int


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


@router.get("/itens", response_model=List[ItemConectado])
def listar_itens(
    usuario: Usuario = Depends(acesso.ADMIN), db: Session = Depends(get_db)
):
    """Todas as conexões gravadas e não removidas, com a quantidade de contas de cada."""
    linhas = db.execute(text(
        "SELECT i.item_id::text AS item_id, i.banco, i.status, i.status_execucao, i.erro,"
        "       i.atualizado_na_pluggy, i.consentimento_expira,"
        "       (SELECT count(*) FROM operacao.pluggy_contas c WHERE c.item_id = i.item_id) AS contas"
        "  FROM operacao.pluggy_itens i"
        " WHERE i.removido_em IS NULL"
        " ORDER BY i.banco NULLS LAST, i.criado_em"
    )).mappings().all()
    return [ItemConectado(**linha) for linha in linhas]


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


@webhook_router.post("/webhook")
def receber_webhook(
    tarefas: BackgroundTasks,
    aviso: dict = Body(...),
    segredo_header: Optional[str] = Header(None, alias="X-Webhook-Secret"),
    segredo_url: Optional[str] = Query(None, alias="segredo"),
    db: Session = Depends(get_db),
):
    esperado = settings.PLUGGY_WEBHOOK_SECRET
    if not esperado:
        raise HTTPException(status_code=503, detail="Webhook da Pluggy não configurado.")
    # compare_digest: a comparação comum para no primeiro byte diferente, e o tempo
    # de resposta entregaria o segredo aos poucos.
    segredo = segredo_header or segredo_url
    if not segredo or not hmac.compare_digest(segredo.encode(), esperado.encode()):
        raise HTTPException(status_code=401, detail="Segredo do webhook inválido.")
    novo = pluggy_webhook.registrar_evento(db, aviso)
    if novo:
        tarefas.add_task(pluggy_webhook.processar_evento, novo)
    return {"recebido": True}
