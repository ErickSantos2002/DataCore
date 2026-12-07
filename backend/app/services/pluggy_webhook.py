"""O que fazer com cada aviso do webhook da Pluggy.

## Em duas partes, de propósito

A Pluggy exige resposta 2xx em até 5 segundos, ou considera o aviso perdido e reenvia.
Buscar item e contas na Pluggy pode passar disso. Então:

1. `registrar_evento` grava o aviso, ainda dentro da requisição. É um INSERT só.
   Reenvio (mesmo `eventId`) bate na chave e não entra de novo.
2. `processar_evento` roda depois da resposta (BackgroundTasks do FastAPI), com sessão
   própria. Falha aqui fica escrita em `pluggy_eventos.erro`; o aviso não se perde.

## O que cada evento faz

- `item/created`, `item/updated`, `item/login_succeeded`: `sincronizar_item` lê item,
  contas, extrato, investimentos e empréstimos e grava tudo.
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
from app.services.pluggy_sincronizacao import gravar_erro_do_item, gravar_item, sincronizar_item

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


def _aplicar(db: Session, evento: str, item_id: str | None, aviso: dict) -> None:
    if item_id is None:
        return
    if evento in SINCRONIZAM:
        sincronizar_item(db, item_id)
    elif evento == "item/error":
        erro = aviso.get("error") or {}
        mensagem = f"{erro.get('code', '?')}: {erro.get('message', '')}".strip()
        # Sem ler contas não há banco a derivar: o upsert preserva o que já estava gravado.
        gravar_item(db, pluggy.buscar_item(item_id), erro=mensagem)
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
            if item_id and linha.evento in SINCRONIZAM:
                try:
                    gravar_erro_do_item(db, item_id, erro)
                except Exception:  # noqa: BLE001 — o aviso em pluggy_eventos já guarda o erro
                    db.rollback()
                    logger.exception("Não consegui gravar o erro do item %s", item_id)
        db.execute(
            text("UPDATE operacao.pluggy_eventos SET processado_em = now(), erro = :erro"
                 " WHERE event_id = :id"),
            {"id": event_id, "erro": erro},
        )
        db.commit()
    finally:
        db.close()
