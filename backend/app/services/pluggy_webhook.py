"""O que fazer com cada aviso do webhook da Pluggy.

## Em duas partes, de propósito

A Pluggy exige resposta 2xx em até 5 segundos, ou considera o aviso perdido e reenvia.
Buscar item e contas na Pluggy pode passar disso. Então:

1. `registrar_evento` grava o aviso, ainda dentro da requisição. É um INSERT só.
   Reenvio (mesmo `eventId`) bate na chave e não entra de novo.
2. `processar_evento` roda depois da resposta (BackgroundTasks do FastAPI), com sessão
   própria. Falha aqui fica escrita em `pluggy_eventos.erro`; o aviso não se perde.

## O que cada evento faz

- `item/created`, `item/updated`, `item/login_succeeded`: busca item e contas na Pluggy
  e grava o estado do item e o saldo de cada conta.
- `item/error`: grava o estado do item e o erro que veio no aviso. Não lê contas.
- `item/deleted`: marca `removido_em`. As contas ficam, com o último saldo lido.
- Qualquer outro: só fica registrado.
"""

import json
import logging
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.database import SessionLocal
from app.services import pluggy

logger = logging.getLogger(__name__)

SINCRONIZAM = {"item/created", "item/updated", "item/login_succeeded"}


def _uuid_ou_none(valor) -> str | None:
    try:
        return str(uuid.UUID(str(valor)))
    except (TypeError, ValueError):
        return None


def registrar_evento(db: Session, aviso: dict) -> str | None:
    """Grava o aviso. Devolve o event_id se ele é novo, None se é reenvio."""
    event_id = str(aviso.get("eventId") or uuid.uuid4())
    novo = db.execute(
        text(
            "INSERT INTO operacao.pluggy_eventos (event_id, evento, item_id, payload)"
            " VALUES (:id, :evento, :item, CAST(:payload AS jsonb))"
            " ON CONFLICT (event_id) DO NOTHING RETURNING event_id"
        ),
        {
            "id": event_id,
            "evento": str(aviso.get("event") or "?"),
            "item": _uuid_ou_none(aviso.get("itemId")),
            "payload": json.dumps(aviso),
        },
    ).scalar_one_or_none()
    db.commit()
    return novo


def _gravar_item(db: Session, item: dict, erro: str | None = None) -> None:
    execucao = item.get("executionStatus")
    db.execute(
        text(
            "INSERT INTO operacao.pluggy_itens"
            " (item_id, client_user_id, banco, status, status_execucao, erro)"
            " VALUES (:id, :cliente, :banco, :status, :execucao, :erro)"
            " ON CONFLICT (item_id) DO UPDATE SET"
            "  client_user_id = COALESCE(EXCLUDED.client_user_id, pluggy_itens.client_user_id),"
            "  banco = COALESCE(EXCLUDED.banco, pluggy_itens.banco),"
            "  status = EXCLUDED.status, status_execucao = EXCLUDED.status_execucao,"
            "  erro = EXCLUDED.erro, atualizado_em = now(), removido_em = NULL"
        ),
        {
            "id": item["id"],
            "cliente": item.get("clientUserId"),
            "banco": (item.get("connector") or {}).get("name"),
            "status": item.get("status"),
            "execucao": execucao,
            "erro": erro,
        },
    )


def _gravar_contas(db: Session, item_id: str, contas: list[dict]) -> None:
    for c in contas:
        db.execute(
            text(
                "INSERT INTO operacao.pluggy_contas"
                " (conta_id, item_id, nome, tipo, subtipo, numero, saldo, moeda)"
                " VALUES (:id, :item, :nome, :tipo, :subtipo, :numero, :saldo, :moeda)"
                " ON CONFLICT (conta_id) DO UPDATE SET"
                "  item_id = EXCLUDED.item_id, nome = EXCLUDED.nome, tipo = EXCLUDED.tipo,"
                "  subtipo = EXCLUDED.subtipo, numero = EXCLUDED.numero,"
                "  saldo = EXCLUDED.saldo, moeda = EXCLUDED.moeda, lido_em = now()"
            ),
            {
                "id": c["id"],
                "item": item_id,
                "nome": c.get("marketingName") or c.get("name") or "",
                "tipo": c.get("type") or "",
                "subtipo": c.get("subtype"),
                "numero": c.get("number"),
                "saldo": c.get("balance"),
                "moeda": c.get("currencyCode"),
            },
        )


def _aplicar(db: Session, evento: str, item_id: str | None, aviso: dict) -> None:
    if item_id is None:
        return
    if evento in SINCRONIZAM:
        _gravar_item(db, pluggy.buscar_item(item_id))
        _gravar_contas(db, item_id, pluggy.listar_contas(item_id))
    elif evento == "item/error":
        erro = aviso.get("error") or {}
        mensagem = f"{erro.get('code', '?')}: {erro.get('message', '')}".strip()
        _gravar_item(db, pluggy.buscar_item(item_id), erro=mensagem)
    elif evento == "item/deleted":
        db.execute(
            text("UPDATE operacao.pluggy_itens SET removido_em = now(), atualizado_em = now()"
                 " WHERE item_id = :id"),
            {"id": item_id},
        )


def processar_evento(event_id: str) -> None:
    db = SessionLocal()
    try:
        linha = db.execute(
            text("SELECT evento, item_id, payload FROM operacao.pluggy_eventos"
                 " WHERE event_id = :id"),
            {"id": event_id},
        ).one()
        item_id = str(linha.item_id) if linha.item_id else None
        try:
            _aplicar(db, linha.evento, item_id, linha.payload)
            erro = None
        except Exception as e:  # noqa: BLE001 — o erro vai para a tabela, não some
            db.rollback()
            logger.exception("Falha ao processar aviso da Pluggy %s", event_id)
            erro = f"{e.__class__.__name__}: {e}"[:500]
        db.execute(
            text("UPDATE operacao.pluggy_eventos SET processado_em = now(), erro = :erro"
                 " WHERE event_id = :id"),
            {"id": event_id, "erro": erro},
        )
        db.commit()
    finally:
        db.close()
