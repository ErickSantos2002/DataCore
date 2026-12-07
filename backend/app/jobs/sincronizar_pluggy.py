"""Sincronização diária de reserva da Pluggy (o webhook é o caminho principal).

    python -m app.jobs.sincronizar_pluggy

Cobre o webhook que não chegou: sincroniza todo item ativo (`removido_em IS NULL`) com
status `UPDATED`. Item esperando o usuário (`WAITING_USER_INPUT`, `LOGIN_ERROR`...) não
tem o que ler. Código de saída 1 se algum item falhou; a falha de um não impede os demais.
"""

from __future__ import annotations

import logging
import sys

from sqlalchemy import text

from app.models.database import SessionLocal
from app.services.execucao import registrar_execucao
from app.services.pluggy_sincronizacao import gravar_erro_do_item, sincronizar_item

logger = logging.getLogger("sincronizar_pluggy")


def _itens_para_sincronizar() -> list[str]:
    with SessionLocal() as db:
        linhas = db.execute(text(
            "SELECT item_id FROM operacao.pluggy_itens"
            " WHERE removido_em IS NULL AND status = 'UPDATED' ORDER BY item_id"
        )).all()
    return [str(l[0]) for l in linhas]


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s",
                        datefmt="%H:%M:%S", stream=sys.stdout)
    with registrar_execucao("sincronizar_pluggy", " ".join(argv if argv is not None else sys.argv[1:])) as registro:
        codigo = _sincronizar(registro)
        registro.falhou = codigo != 0
        return codigo


def _sincronizar(registro) -> int:
    itens = _itens_para_sincronizar()
    logger.info("== Pluggy: %d item(ns) para sincronizar ==", len(itens))
    ok = erros = 0
    for item_id in itens:
        # Sessão própria por item: `sincronizar_item` não faz rollback ao falhar.
        db = SessionLocal()
        try:
            sincronizar_item(db, item_id)
            ok += 1
        except Exception as erro:                              # noqa: BLE001
            db.rollback()
            erros += 1
            logger.error("  ! item %s falhou: %s", item_id, erro)
            try:
                gravar_erro_do_item(db, item_id, f"{erro.__class__.__name__}: {erro}")
            except Exception:                                  # noqa: BLE001
                db.rollback()
        finally:
            db.close()
    registro.contagens = {"sincronizados": ok}
    registro.erros = erros
    logger.info("== Resumo: %d ok, %d erro(s) ==", ok, erros)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
