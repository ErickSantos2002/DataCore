"""Recebido sem conta no Tiny: entradas de cliente no banco sem conta a receber no Tiny.

A lista do Financeiro em Contas a Receber, irmã do "Lançar no Tiny" de Contas a Pagar.
Mesma fonte, `gold.banco_sem_tiny` (dbt), recortada no lado `receber` e na natureza
`cliente`. O corte por natureza é a regra de acesso: o que não é de cliente (cobrança de
boleto, aplicação, transferência) não é trabalho do Financeiro e não entra aqui.
Spec: docs/superpowers/specs/2026-12-16-quatro-entregas-design.md ("Recebido sem conta").
"""
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.core.lancar_no_tiny import (
    DIAS_BANCO_PARADO,
    INICIO_DA_LISTA,
    PRIORIDADES,
    SQL_BANCOS_PARADOS,
    BancoParado,
    TotalDaPrioridade,
    rodada_do_gold,
)


class TituloProvavelReceber(BaseModel):
    id: int
    valor: float
    vencimento: date
    cliente: Optional[str]


class EntradaSemConta(BaseModel):
    transacao_id: str
    data: date
    dias_parado: int
    valor: float
    banco: Optional[str]
    contraparte: Optional[str]
    documento: Optional[str]
    descricao: Optional[str]
    natureza: str
    categoria_sugerida: Optional[str]
    categoria_sugerida_peso: Optional[float]
    prioridade: str
    titulo_provavel: Optional[TituloProvavelReceber] = None


class RecebidoSemConta(BaseModel):
    receber: List[EntradaSemConta]          # sem título provável
    talvez_lancadas: List[EntradaSemConta]  # com título provável: conferir antes de lançar
    totais: List[TotalDaPrioridade]         # só de `receber`, uma por prioridade pedida
    conciliacao_rodada_em: Optional[datetime] = None
    bancos_parados: List[BancoParado]


SQL_LISTA = text("""
SELECT b.transacao_id, b.data, b.dias_desde AS dias_parado, b.valor, b.banco,
       b.contraparte_nome AS contraparte, b.contraparte_documento AS documento,
       b.descricao, b.natureza, b.categoria_sugerida, b.categoria_sugerida_peso,
       b.prioridade,
       r.id AS titulo_id, r.valor AS titulo_valor, r.vencimento AS titulo_vencimento,
       r.cliente_nome AS titulo_cliente
  FROM gold.banco_sem_tiny b
  LEFT JOIN tiny.contas_receber r ON r.id = b.casamento_provavel_titulo_id
 WHERE b.lado = 'receber'
   AND b.natureza = 'cliente'
   AND b.data >= :inicio_lista
   AND b.prioridade IN :prioridades
 ORDER BY CASE b.prioridade WHEN 'alta' THEN 1 WHEN 'media' THEN 2 ELSE 3 END,
          b.dias_desde DESC, b.transacao_id
""").bindparams(bindparam("prioridades", expanding=True))


def recebido_sem_conta(db: Session, *, prioridades: list[str]) -> RecebidoSemConta:
    linhas = db.execute(SQL_LISTA, {
        "inicio_lista": INICIO_DA_LISTA, "prioridades": list(prioridades),
    }).mappings().all()

    receber: List[EntradaSemConta] = []
    talvez: List[EntradaSemConta] = []
    for l in linhas:
        d = {k: v for k, v in l.items() if not k.startswith("titulo_")}
        if l["titulo_id"] is not None:
            d["titulo_provavel"] = TituloProvavelReceber(
                id=l["titulo_id"], valor=l["titulo_valor"], vencimento=l["titulo_vencimento"],
                cliente=l["titulo_cliente"])
            talvez.append(EntradaSemConta(**d))
        else:
            receber.append(EntradaSemConta(**d))

    totais = []
    for p in PRIORIDADES:
        if p not in prioridades:
            continue
        da_prioridade = [e for e in receber if e.prioridade == p]
        totais.append(TotalDaPrioridade(prioridade=p, quantidade=len(da_prioridade),
                                        valor=round(sum(e.valor for e in da_prioridade), 2)))

    parados = db.execute(SQL_BANCOS_PARADOS, {"dias": DIAS_BANCO_PARADO}).mappings().all()
    return RecebidoSemConta(receber=receber, talvez_lancadas=talvez, totais=totais,
                            conciliacao_rodada_em=rodada_do_gold(db),
                            bancos_parados=[BancoParado(**p) for p in parados])
