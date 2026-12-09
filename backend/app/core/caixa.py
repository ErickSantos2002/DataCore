"""Caixa projetado e alertas de saída: só lê e formata o que o dbt já calculou.

Lê `gold.caixa_saldo_inicial`, `gold.caixa_semanal`, `gold.saidas_fora_do_padrao`,
`gold.semana_pelo_banco`, `gold.caixa_x_competencia_mensal` e `gold.caixa_mensal_realizado`. Nenhuma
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


class SemanaPeloBanco(BaseModel):
    semana: date
    semana_fim: Optional[date] = None
    semana_completa: Optional[bool] = None
    movimentos: Optional[int] = None
    entradas_total: Optional[float] = None
    saidas_total: Optional[float] = None
    variacao_extrato: Optional[float] = None
    entradas_clientes: Optional[float] = None
    saidas_operacionais: Optional[float] = None
    impostos: Optional[float] = None
    tarifas_bancarias: Optional[float] = None
    importacao: Optional[float] = None
    amortizacao_de_divida: Optional[float] = None
    dividendos: Optional[float] = None
    investimento: Optional[float] = None
    aporte_socio: Optional[float] = None
    rendimento: Optional[float] = None
    estorno: Optional[float] = None
    aplicacao_financeira_liquida: Optional[float] = None
    sem_classificacao_entrada: Optional[float] = None
    sem_classificacao_saida: Optional[float] = None
    outras: Optional[float] = None
    fora_dos_baldes: Optional[float] = None
    pct_saida_classificada_pelo_tiny: Optional[float] = None
    saldo_fim: Optional[float] = None
    saldo_dia: Optional[date] = None
    pago_sem_tiny: Optional[int] = None
    pago_sem_tiny_valor: Optional[float] = None
    recebido_ainda_sem_baixa: Optional[int] = None
    recebido_ainda_sem_baixa_valor: Optional[float] = None
    alertas_novos: Optional[int] = None
    alertas_altos: Optional[int] = None


class MesPeloBanco(BaseModel):
    mes: date
    mes_completo: Optional[bool] = None
    entradas_clientes: Optional[float] = None
    receita_bruta_papel: Optional[float] = None
    diferenca_receita: Optional[float] = None
    saidas_operacionais: Optional[float] = None
    despesa_operacional_papel: Optional[float] = None
    diferenca_despesa: Optional[float] = None
    impostos: Optional[float] = None
    impostos_papel: Optional[float] = None
    diferenca_impostos: Optional[float] = None
    tarifas_bancarias: Optional[float] = None
    despesa_financeira_papel: Optional[float] = None
    resultado_caixa: Optional[float] = None
    resultado_papel_sem_cmv: Optional[float] = None
    diferenca_resultado: Optional[float] = None
    resultado_papel: Optional[float] = None
    importacao: Optional[float] = None
    importacao_papel: Optional[float] = None
    cmv_papel: Optional[float] = None
    amortizacao_de_divida: Optional[float] = None
    amortizacao_de_divida_papel: Optional[float] = None
    dividendos: Optional[float] = None
    dividendos_papel: Optional[float] = None
    investimento: Optional[float] = None
    investimento_papel: Optional[float] = None
    aporte_socio: Optional[float] = None
    rendimento: Optional[float] = None
    estorno: Optional[float] = None
    aplicacao_financeira_liquida: Optional[float] = None
    sem_classificacao_entrada: Optional[float] = None
    sem_classificacao_saida: Optional[float] = None
    outras: Optional[float] = None
    fora_dos_baldes: Optional[float] = None
    variacao_saldo: Optional[float] = None
    papel_provisorio: Optional[bool] = None
    pct_saida_classificada_pelo_tiny: Optional[float] = None
    pct_saida_por_palpite: Optional[float] = None
    pct_saida_sem_classificacao: Optional[float] = None


class SemanasPeloBanco(BaseModel):
    semanas: List[SemanaPeloBanco] = []
    dbt_em: Optional[datetime] = None


class MesesPeloBanco(BaseModel):
    meses: List[MesPeloBanco] = []
    dbt_em: Optional[datetime] = None


class LinhaRealizada(BaseModel):
    mes: date
    lado: str
    linha_dre: str
    valor: float
    movimentos: int
    mes_completo: bool


class Realizado(BaseModel):
    linhas: List[LinhaRealizada] = []
    dbt_em: Optional[datetime] = None


# Todos os itens escolhidos (view já exclui removidos), mesmo os nunca lidos (atualizado_em nulo):
# a aba decide o "não lido hoje".
SQL_BANCOS = text("""
SELECT banco, atualizado_na_pluggy AS atualizado_em
  FROM operacao.itens_escolhidos
 ORDER BY banco
""")

SQL_DBT_EM = text("""
SELECT max(fim) FROM operacao.execucoes_job WHERE job = 'dbt_build' AND resultado = 'sucesso'
""")


def _existe(db: Session, tabela: str) -> bool:
    return db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": tabela}).scalar()


def _dbt_em(db: Session) -> Optional[datetime]:
    if not _existe(db, "operacao.execucoes_job"):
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


def semana(db: Session) -> SemanasPeloBanco:
    lista: List[SemanaPeloBanco] = []
    if _existe(db, "gold.semana_pelo_banco"):
        linhas = db.execute(text(
            "SELECT * FROM gold.semana_pelo_banco ORDER BY semana DESC")).mappings().all()
        lista = [SemanaPeloBanco(**l) for l in linhas]
    return SemanasPeloBanco(semanas=lista, dbt_em=_dbt_em(db))


def mes(db: Session) -> MesesPeloBanco:
    lista: List[MesPeloBanco] = []
    if _existe(db, "gold.caixa_x_competencia_mensal"):
        linhas = db.execute(text(
            "SELECT * FROM gold.caixa_x_competencia_mensal ORDER BY mes DESC")).mappings().all()
        lista = [MesPeloBanco(**l) for l in linhas]
    return MesesPeloBanco(meses=lista, dbt_em=_dbt_em(db))


def realizado(db: Session, ano: int) -> Realizado:
    lista: List[LinhaRealizada] = []
    if _existe(db, "gold.caixa_mensal_realizado"):
        linhas = db.execute(text(
            "SELECT mes, lado, linha_dre, sum(valor) AS valor, sum(movimentos)::int AS movimentos,"
            " bool_and(mes_completo) AS mes_completo FROM gold.caixa_mensal_realizado"
            " WHERE mes >= make_date(:a, 1, 1) AND mes < make_date(:a + 1, 1, 1)"
            " GROUP BY mes, lado, linha_dre ORDER BY mes, lado, linha_dre"),
            {"a": ano}).mappings().all()
        lista = [LinhaRealizada(**l) for l in linhas]
    return Realizado(linhas=lista, dbt_em=_dbt_em(db))
