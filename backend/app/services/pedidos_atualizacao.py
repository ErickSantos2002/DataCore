"""Fila do botão "Atualizar dados agora", em `operacao.pedidos_atualizacao`.

Dois lados usam este módulo e nenhum dos dois executa a atualização:

* a **API** grava o pedido (`pedir`) e responde a tela (`ultimo`);
* a **VPS**, pelo `deploy/atender-pedidos.sh`, pega o pedido (`pegar`), roda as três
  cargas e fecha a linha (`concluir`) — ver `app/jobs/pedido_atualizacao.py`.

A API não roda as cargas porque o dbt mora em outro container, que ela não alcança. Ver
a migration 012.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Pedido aberto há mais que isso não vai mais terminar: a VPS caiu ou o timer está
# desligado. A sequência normal leva ~7 min; o pior caso honesto é o dbt esgotar as três
# tentativas (~10 min) depois de esperar uma carga agendada terminar (~6 min).
ABANDONO = "1 hour"

# `completa` = botão "Atualizar dados agora"; `baixas_receber` = botão de puxar baixas;
# `baixar_receber` = baixa no Tiny dos títulos casados (leva `parametros`, migration 024).
# Cada tipo tem a própria fila: um pedido aberto por tipo (migration 022).
TIPOS = ("completa", "baixas_receber", "baixar_receber")

_COLUNAS = ("id, pedido_em, pedido_por, iniciado_em, concluido_em, resultado, detalhe, "
            "tipo, parametros")


def _validar_tipo(tipo: str) -> None:
    if tipo not in TIPOS:
        raise ValueError(f"tipo de pedido inválido: {tipo!r}")


class PedidoEmAndamento(Exception):
    """Já existe um pedido aberto. Carrega esse pedido, para a tela mostrar o estado dele."""

    def __init__(self, pedido: Optional[dict[str, Any]]) -> None:
        super().__init__("já existe uma atualização em andamento")
        self.pedido = pedido


def _abandonar_velhos(db: Session) -> None:
    db.execute(text(
        "UPDATE operacao.pedidos_atualizacao"
        "   SET concluido_em = now(), resultado = 'abandonado',"
        "       detalhe = 'ficou aberto mais de 1 hora sem terminar'"
        f" WHERE concluido_em IS NULL AND pedido_em < now() - interval '{ABANDONO}'"
    ))


def ultimo(db: Session, tipo: str = "completa") -> Optional[dict[str, Any]]:
    _validar_tipo(tipo)
    # pedido órfão (a VPS caiu no meio) não pode ficar "aberto" para sempre na tela
    _abandonar_velhos(db)
    db.commit()
    linha = db.execute(text(
        f"SELECT {_COLUNAS} FROM operacao.pedidos_atualizacao"
        " WHERE tipo = :tipo ORDER BY id DESC LIMIT 1"
    ), {"tipo": tipo}).mappings().first()
    return dict(linha) if linha else None


def pedir(db: Session, usuario: str, tipo: str = "completa",
          parametros: Optional[dict] = None) -> dict[str, Any]:
    """Grava um pedido novo, com `parametros` opcionais. Se já houver um aberto do mesmo
    tipo, levanta `PedidoEmAndamento`."""
    _validar_tipo(tipo)
    _abandonar_velhos(db)
    db.commit()
    try:
        linha = db.execute(text(
            "INSERT INTO operacao.pedidos_atualizacao (pedido_por, tipo, parametros)"
            f" VALUES (:usuario, :tipo, CAST(:parametros AS jsonb)) RETURNING {_COLUNAS}"
        ), {"usuario": usuario, "tipo": tipo,
            "parametros": None if parametros is None else json.dumps(parametros)}).mappings().one()
        db.commit()
    except IntegrityError:
        # O índice único parcial é quem garante "um por vez", não um SELECT antes do
        # INSERT: dois cliques simultâneos passariam os dois pelo SELECT.
        db.rollback()
        raise PedidoEmAndamento(ultimo(db, tipo))
    return dict(linha)


def pegar(db: Session, tipo: str = "completa") -> Optional[int]:
    """Marca o pedido pendente do tipo como iniciado e devolve o id; None se não houver."""
    _validar_tipo(tipo)
    pedido_id = db.execute(text(
        "UPDATE operacao.pedidos_atualizacao SET iniciado_em = now()"
        " WHERE id = (SELECT id FROM operacao.pedidos_atualizacao"
        "              WHERE iniciado_em IS NULL AND concluido_em IS NULL"
        "                AND tipo = :tipo"
        "              ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)"
        " RETURNING id"
    ), {"tipo": tipo}).scalar()
    db.commit()
    return pedido_id


def parametros(db: Session, pedido_id: int) -> Optional[dict]:
    """Os parâmetros gravados no pedido; None se não houver pedido ou parâmetros."""
    return db.execute(text(
        "SELECT parametros FROM operacao.pedidos_atualizacao WHERE id = :id"
    ), {"id": pedido_id}).scalar()


def concluir(db: Session, pedido_id: int, resultado: str,
             detalhe: Optional[str] = None) -> None:
    db.execute(text(
        "UPDATE operacao.pedidos_atualizacao"
        "   SET concluido_em = now(), resultado = :resultado, detalhe = :detalhe"
        " WHERE id = :id AND concluido_em IS NULL"
    ), {"id": pedido_id, "resultado": resultado, "detalhe": detalhe or None})
    db.commit()
