"""Caixa projetado e alertas de saída: só lê e formata o que o dbt já calculou.

Lê `gold.caixa_saldo_inicial`, `gold.caixa_semanal` e `gold.saidas_fora_do_padrao`. Nenhuma
conta de negócio aqui. Pessimista = `saldo_projetado_conservador`; provável = `saldo_projetado`.
Tabela gold ausente (dbt ainda não rodou) ou vazia devolve resposta vazia, nunca erro.
"""
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session


class SaldoDoCaixa(BaseModel):
    saldo_inicial: Optional[float] = None
    saldo_lido_em: Optional[datetime] = None
    saldo_motivo: Optional[str] = None
    bancos_somados: Optional[str] = None
    piso_sugerido: Optional[float] = None
    semanas_de_extrato: Optional[int] = None


class SemanaDoCaixa(BaseModel):
    semana: int
    inicio_semana: date
    fim_semana: date
    entrada_total: float
    saida_total: float
    fluxo_acumulado: float
    fluxo_acumulado_conservador: float
    saldo_projetado: Optional[float] = None
    saldo_projetado_conservador: Optional[float] = None
    confianca: Optional[str] = None


class BancoLido(BaseModel):
    banco: str
    atualizado_em: Optional[datetime] = None


class ProjecaoDoCaixa(BaseModel):
    saldo: Optional[SaldoDoCaixa] = None
    semanas: List[SemanaDoCaixa] = []
    semana_abaixo_do_piso: Optional[int] = None
    bancos: List[BancoLido] = []
    dbt_em: Optional[datetime] = None


class AlertaDeSaida(BaseModel):
    alerta_id: str
    tipo: str
    gravidade: str
    data: date
    valor: float
    contraparte_nome: Optional[str] = None
    banco: Optional[str] = None
    natureza: Optional[str] = None
    explicacao: str
    tem_conta_no_tiny: Optional[bool] = None


class AlertasDeSaida(BaseModel):
    alertas: List[AlertaDeSaida] = []
    dbt_em: Optional[datetime] = None


# Itens escolhidos, não removidos, com leitura da Pluggy (mesmo universo do SQL_BANCOS_PARADOS,
# sem a condição de atraso: aqui a aba mostra todos e decide o "não lido hoje").
SQL_BANCOS = text("""
SELECT banco, atualizado_na_pluggy AS atualizado_em
  FROM operacao.itens_escolhidos
 WHERE atualizado_na_pluggy IS NOT NULL
 ORDER BY banco
""")

SQL_DBT_EM = text("""
SELECT max(fim) FROM operacao.execucoes_job WHERE job = 'dbt_build' AND resultado = 'sucesso'
""")


def _existe(db: Session, tabela: str) -> bool:
    return db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": tabela}).scalar()


def _dbt_em(db: Session) -> Optional[datetime]:
    if not db.execute(text("SELECT to_regclass('operacao.execucoes_job') IS NOT NULL")).scalar():
        return None
    return db.execute(SQL_DBT_EM).scalar()


def projecao(db: Session) -> ProjecaoDoCaixa:
    saldo = None
    if _existe(db, "gold.caixa_saldo_inicial"):
        linha = db.execute(text(
            "SELECT saldo_inicial, saldo_lido_em, saldo_motivo, bancos_somados, piso_sugerido,"
            " semanas_de_extrato FROM gold.caixa_saldo_inicial LIMIT 1")).mappings().first()
        saldo = SaldoDoCaixa(**linha) if linha else None

    semanas: List[SemanaDoCaixa] = []
    abaixo = None
    if _existe(db, "gold.caixa_semanal"):
        linhas = db.execute(text(
            "SELECT semana, inicio_semana, fim_semana, entrada_total, saida_total, fluxo_acumulado,"
            " fluxo_acumulado_conservador, saldo_projetado, saldo_projetado_conservador, confianca,"
            " semana_abaixo_do_piso FROM gold.caixa_semanal ORDER BY semana")).mappings().all()
        # o mínimo vem repetido em toda linha (janela): qualquer uma serve
        abaixo = linhas[0]["semana_abaixo_do_piso"] if linhas else None
        semanas = [SemanaDoCaixa(**{k: v for k, v in l.items() if k != "semana_abaixo_do_piso"})
                   for l in linhas]

    bancos = [BancoLido(**b) for b in db.execute(SQL_BANCOS).mappings().all()]
    return ProjecaoDoCaixa(saldo=saldo, semanas=semanas, semana_abaixo_do_piso=abaixo,
                           bancos=bancos, dbt_em=_dbt_em(db))


def alertas(db: Session) -> AlertasDeSaida:
    lista: List[AlertaDeSaida] = []
    if _existe(db, "gold.saidas_fora_do_padrao"):
        linhas = db.execute(text(
            "SELECT alerta_id::text AS alerta_id, tipo, gravidade, data, valor, contraparte_nome,"
            " banco, natureza, explicacao, tem_conta_no_tiny FROM gold.saidas_fora_do_padrao"
            " ORDER BY (gravidade = 'alta') DESC, data DESC, alerta_id")).mappings().all()
        lista = [AlertaDeSaida(**l) for l in linhas]
    return AlertasDeSaida(alertas=lista, dbt_em=_dbt_em(db))
