"""Inadimplência: as consultas de leitura da página, somadas no banco.

Spec: docs/superpowers/specs/2026-10-09-inadimplencia-design.md

As definições — empresa, faixas, carência e taxa de safra — moram aqui e em nenhum
outro lugar. A tela recebe tudo somado, como em `contas_agregado.py` (item 9.4).
"""
import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.lancar_no_tiny import DIAS_BANCO_PARADO, SQL_BANCOS_PARADOS, BancoParado
from app.core.contas_agregado import (
    COLUNAS_DA_TELA,
    QUITADAS_A_RECEBER,
    SITUACOES_CANCELADAS,
    SITUACOES_QUE_NAO_VENCEM,
    ContaDaTela,
)

#: Até aqui é atraso; depois, inadimplência. Decisão do Erick (padrão de mercado).
CARENCIA_DIAS = 30

#: Rodada da conciliação mais velha que isto não tira título da cobrança (Pluggy fora do ar,
#: banco desconectado): tudo volta a contar como aberto. Decisão de 08/12/2026.
FRESCOR_DA_CONCILIACAO_DIAS = 3

#: As faixas de atraso, em dias, inclusivas. `None` é sem teto.
FAIXAS = {"atraso": (1, 30), "31_60": (31, 60), "61_90": (61, 90), "90_mais": (91, None)}

#: Desde quando a série anual começa — antes disso a base tem pouco volume.
ANO_INICIAL = 2019
#: Quantos meses a série mensal mostra.
MESES_NA_SERIE = 24


FUSO_DA_EMPRESA = ZoneInfo("America/Sao_Paulo")


def hoje_na_empresa() -> date:
    """O dia na empresa: o container roda em UTC e, depois das 21h em Brasília, date.today() já é amanhã."""
    return datetime.now(FUSO_DA_EMPRESA).date()


#: Os filtros de data que recortam TÍTULOS (antes de agregar) e os que recortam EMPRESAS
#: (pelo ciclo de cobrança aberto). O nome vem do pedido; o campo, desta lista fechada.
DATAS_DE_TITULO = ("vencimento", "emissao")
DATAS_DE_EMPRESA = ("promessa", "contato")
TIPOS_DE_DATA = DATAS_DE_TITULO + DATAS_DE_EMPRESA

#: "Sem contato há mais de": dias, ou "nunca" (sem ciclo aberto ou sem contato registrado).
SEM_CONTATO = {"7": 7, "15": 15, "30": 30, "nunca": None}


def params_base(hoje: date) -> dict:
    return {
        "hoje": hoje,
        "quitadas": QUITADAS_A_RECEBER,
        "canceladas": SITUACOES_CANCELADAS,
        "carencia": CARENCIA_DIAS,
        "frescor": FRESCOR_DA_CONCILIACAO_DIAS,
        # sem recorte de títulos: tudo nulo
        "tit_campo": "vencimento", "tit_ini": None, "tit_fim": None,
        "tit_categorias": None, "tit_formas": None, "tit_ufs": None, "tit_nome": None, "tit_doc": None,
    }


#: O valor da lista de categoria/forma/UF que quer dizer "nulo ou vazio" ("Sem categoria" na tela).
SEM_VALOR = "__sem__"
#: A partir de quantos dígitos o texto do cliente também procura no documento (a raiz do CNPJ tem 8).
DIGITOS_PARA_DOCUMENTO = 8
#: Só texto com cara de documento (dígitos e pontuação) busca no documento: "Alfa 2024 0001" tem
#: 8 dígitos, mas é nome — sem esta trava ele casava qualquer CNPJ que começasse por 20240001.
_SO_DOCUMENTO = re.compile(r"[\d./\- ]+")
_MES = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def intervalo_dos_meses(mes_inicio: Optional[str], mes_fim: Optional[str]) -> Tuple[Optional[date], Optional[date]]:
    """`AAAA-MM` → (1º dia do mês inicial, último dia do mês final). `ValueError` com a frase do 422."""
    def ler(mes: Optional[str], nome: str):
        if mes is None or mes == "":
            return None
        m = _MES.match(mes)
        if not m:
            raise ValueError(f"`{nome}` deve estar no formato AAAA-MM.")
        return int(m.group(1)), int(m.group(2))

    ini, fim = ler(mes_inicio, "mes_inicio"), ler(mes_fim, "mes_fim")
    if ini and fim and fim < ini:
        raise ValueError("O mês final não pode ser anterior ao inicial.")
    de = date(ini[0], ini[1], 1) if ini else None
    ate = date(fim[0], fim[1], monthrange(fim[0], fim[1])[1]) if fim else None
    return de, ate


def _padrao_do_nome(texto: str) -> str:
    """O texto do cliente como pedaço de LIKE: `%`, `_` e a barra viram literais (a barra é o escape padrão)."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def params_de_titulos(hoje: date, *, mes_inicio: Optional[str] = None, mes_fim: Optional[str] = None,
                      categoria: Optional[List[str]] = None, forma_pagamento: Optional[List[str]] = None,
                      uf: Optional[List[str]] = None, cliente: Optional[str] = None) -> dict:
    """Os filtros da aba Indicadores: todos recortam TÍTULOS, na CTE `titulos`. Lista vazia = sem filtro."""
    de, ate = intervalo_dos_meses(mes_inicio, mes_fim)
    texto = (cliente or "").strip()
    digitos = re.sub(r"[^0-9]", "", texto)
    return {**params_base(hoje),
            "tit_campo": "vencimento", "tit_ini": de, "tit_fim": ate,
            "tit_categorias": categoria or None, "tit_formas": forma_pagamento or None, "tit_ufs": uf or None,
            "tit_nome": _padrao_do_nome(texto) if texto else None,
            "tit_doc": digitos if _SO_DOCUMENTO.fullmatch(texto) and len(digitos) >= DIGITOS_PARA_DOCUMENTO
                       else None}


def params_do_recorte(hoje: date, *, status: Optional[List[str]] = None, faixa: Optional[str] = None,
                      data_tipo: Optional[str] = None, data_inicio: Optional[date] = None,
                      data_fim: Optional[date] = None, sem_contato: Optional[str] = None) -> dict:
    """Os parâmetros dos filtros que a lista e o resumo compartilham (menos busca e ordenação)."""
    lo, hi = FAIXAS[faixa] if faixa else (None, None)
    p = {**params_base(hoje), "status": status or None, "faixa_lo": lo, "faixa_hi": hi,
         "emp_campo": None, "emp_ini": None, "emp_fim": None,
         "sem_dias": None, "nunca": False}
    if data_tipo in DATAS_DE_TITULO:
        p.update(tit_campo=data_tipo, tit_ini=data_inicio, tit_fim=data_fim)
    elif data_tipo in DATAS_DE_EMPRESA:
        p.update(emp_campo=data_tipo, emp_ini=data_inicio, emp_fim=data_fim)
    if sem_contato == "nunca":
        p["nunca"] = True
    elif sem_contato:
        p["sem_dias"] = SEM_CONTATO[sem_contato]
    # Só restringe os cards a um conjunto de empresas quando algum filtro de empresa está ativo.
    p["restringe"] = bool(p["status"] or lo is not None or p["nunca"] or p["sem_dias"]
                          or (p["emp_campo"] and (data_inicio or data_fim)))
    return p


# A chave da empresa: CNPJ inteiro (14 dígitos), CPF inteiro (11), ou o nome normalizado.
# `CAST` e nunca o cast com dois-pontos — ver o aviso em `contas_agregado._clausulas`.
SQL_BASE = """
WITH banco AS (
    -- Casamentos da conciliação (entrega 3 do Open Finance): só da rodada com até
    -- `:frescor` dias e com o movimento ainda no extrato (a data dele é a do pagamento).
    SELECT cas.titulo_id, cas.forca, cas.transacao_id, mov.data AS data_banco
      FROM operacao.conciliacao_casamentos cas
      JOIN operacao.conciliacao_rodadas rod ON rod.id = cas.rodada_id
           AND rod.iniciada_em >= now() - make_interval(days => CAST(:frescor AS int))
      JOIN operacao.pluggy_transacoes mov ON mov.transacao_id = cas.transacao_id
     WHERE cas.lado = 'receber'
),
crus AS (
    SELECT id, data AS emissao, vencimento, liquidacao, situacao,
           cliente_nome, cliente_cpf_cnpj, cliente_fone, cliente_email,
           COALESCE(valor, 0) AS valor,
           COALESCE(saldo, 0) AS saldo,
           regexp_replace(COALESCE(cliente_cpf_cnpj, ''), '[^0-9]', '', 'g') AS doc,
           lower(COALESCE(situacao, '')) = ANY(CAST(:quitadas AS text[])) AS quitada_no_tiny,
           b.forca, b.transacao_id, b.data_banco
    FROM tiny.contas_receber
    LEFT JOIN banco b ON b.titulo_id = contas_receber.id
    WHERE excluida_na_origem_em IS NULL
      AND lower(COALESCE(situacao, '')) <> ALL(CAST(:canceladas AS text[]))
      -- recorte opcional de títulos por vencimento ou emissão (`:tit_campo` vem de lista fechada)
      AND (CAST(:tit_ini AS date) IS NULL
           OR CASE WHEN CAST(:tit_campo AS text) = 'emissao' THEN data ELSE vencimento END
              >= CAST(:tit_ini AS date))
      AND (CAST(:tit_fim AS date) IS NULL
           OR CASE WHEN CAST(:tit_campo AS text) = 'emissao' THEN data ELSE vencimento END
              <= CAST(:tit_fim AS date))
      -- recortes da aba Indicadores; `__sem__` é nulo ou vazio (ver `SEM_VALOR`)
      AND (CAST(:tit_categorias AS text[]) IS NULL
           OR COALESCE(NULLIF(trim(categoria), ''), '__sem__') = ANY(CAST(:tit_categorias AS text[])))
      AND (CAST(:tit_formas AS text[]) IS NULL
           OR COALESCE(NULLIF(trim(forma_pagamento), ''), '__sem__') = ANY(CAST(:tit_formas AS text[])))
      AND (CAST(:tit_ufs AS text[]) IS NULL
           OR COALESCE(NULLIF(trim(cliente_uf), ''), '__sem__') = ANY(CAST(:tit_ufs AS text[])))
      -- cliente: nome contém o texto (já escapado), ou documento começa pelos dígitos (raiz pega as filiais)
      AND (CAST(:tit_nome AS text) IS NULL
           OR cliente_nome ILIKE '%' || CAST(:tit_nome AS text) || '%'
           OR (CAST(:tit_doc AS text) IS NOT NULL
               AND regexp_replace(COALESCE(cliente_cpf_cnpj, ''), '[^0-9]', '', 'g')
                   LIKE CAST(:tit_doc AS text) || '%'))
),
-- Pago no banco: casamento forte e o Tiny ainda sem baixa. Conta como quitado em tudo
-- (total, vencido, faixas, safra, ciclo), com a data do movimento como liquidação. O
-- provável não quita: só vira aviso. Spec: 2026-12-08-cobranca-pela-conciliacao-design.md
marcados AS (
    SELECT *, COALESCE(forca = 'forte' AND NOT quitada_no_tiny, false) AS pago_no_banco
    FROM crus
),
titulos AS (
    SELECT id, emissao, vencimento,
           -- pago no banco: vale a data do extrato, mesmo com liquidação parcial no Tiny
           CASE WHEN pago_no_banco THEN data_banco ELSE liquidacao END AS liquidacao,
           situacao, cliente_nome, cliente_cpf_cnpj, cliente_fone, cliente_email,
           valor, saldo, doc,
           quitada_no_tiny OR pago_no_banco AS quitada,
           pago_no_banco,
           CASE WHEN pago_no_banco THEN data_banco END AS pago_banco_em,
           CASE WHEN forca = 'provavel' AND NOT quitada_no_tiny THEN data_banco END
               AS possivel_pagamento_em,
           transacao_id
    FROM marcados
),
t AS (
    SELECT *,
           -- a chave é o documento inteiro: cada CNPJ (filial) é uma empresa; o grupo é a raiz
           CASE WHEN length(doc) IN (11, 14) THEN doc
                ELSE 'nome' || chr(58) || md5(lower(trim(COALESCE(cliente_nome, ''))))
           END AS empresa,
           NOT quitada AS em_aberto,
           CASE WHEN NOT quitada AND vencimento < CAST(:hoje AS date)
                THEN CAST(:hoje AS date) - vencimento ELSE 0 END AS atraso
    FROM titulos
),
empresas AS (
    SELECT empresa,
           -- nome nunca vazio: o do título aberto mais novo que tem nome (senão, o de qualquer título)
           (array_agg(NULLIF(trim(cliente_nome), '') ORDER BY em_aberto DESC, emissao DESC, id DESC)
               FILTER (WHERE NULLIF(trim(cliente_nome), '') IS NOT NULL))[1] AS nome,
           -- grupo: a raiz do CNPJ (nulo para CPF e sem documento); a contagem roda depois do
           -- HAVING, então só conta os CNPJs da raiz que estão devendo, ele incluído
           CASE WHEN length(empresa) = 14 THEN left(empresa, 8) END   AS grupo,
           CASE WHEN length(empresa) = 14
                THEN count(*) OVER (PARTITION BY CASE WHEN length(empresa) = 14 THEN left(empresa, 8) END)
                ELSE 1 END                                            AS cnpjs_no_grupo,
           count(*) FILTER (WHERE atraso > 0)                        AS titulos,
           COALESCE(sum(saldo) FILTER (WHERE atraso > 0), 0)         AS valor_vencido,
           -- o provável não quita: só diz quanto do vencido o banco talvez já pagou
           COALESCE(sum(saldo) FILTER (WHERE atraso > 0
                                       AND possivel_pagamento_em IS NOT NULL), 0)
                                                                      AS valor_possivel,
           COALESCE(sum(saldo) FILTER (WHERE atraso > CAST(:carencia AS int)), 0)
                                                                      AS valor_inadimplente,
           COALESCE(max(atraso), 0)                                  AS maior_atraso
    FROM t
    GROUP BY empresa
    HAVING count(*) FILTER (WHERE atraso > 0) > 0
)
"""
# `chr(58)` é o dois-pontos: escrito literal dentro de `text()` ele vira bind param.
# Sem documento, a chave é `nome:` + md5 do nome normalizado (minúsculo, sem espaços das pontas):
# o nome cru podia ter "/" e a rota nunca o alcançaria (o Starlette decodifica %2F antes de rotear).


def documento_exibido(empresa: str) -> Optional[str]:
    """O que vai embaixo do nome: o CNPJ ou o CPF formatado; sem documento, nada."""
    d = empresa
    if len(d) == 14 and d.isdigit():
        return f"{d[0:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:14]}"
    if len(d) == 11 and d.isdigit():
        return f"{d[0:3]}.{d[3:6]}.{d[6:9]}-{d[9:11]}"
    return None


# ─────────────────────────────────────────────────────────────── resumo

class Faixa(BaseModel):
    faixa: str
    titulos: int
    empresas: int
    valor: float


class ResumoDeInadimplencia(BaseModel):
    total_a_receber: float
    total_vencido: float
    em_atraso: float
    inadimplente: float
    inadimplencia_carteira: float
    recuperado: Optional[float]
    titulos_vencidos: int
    titulos_inadimplentes: int
    empresas_inadimplentes: int
    faixas: List[Faixa]
    sem_contato: int
    promessas_7_dias: int
    promessas_quebradas: int
    em_negociacao: int


# Os filtros de EMPRESA, iguais na lista e no resumo. `c` é o ciclo aberto, `e` a empresa.
# O dia do contato é o dia no fuso da empresa; `AT TIME ZONE` e `CAST`, nunca o cast com dois-pontos.
STATUS_DA_EMPRESA = "COALESCE(c.status, CASE WHEN e.valor_inadimplente > 0 THEN 'sem_contato' END)"
DIA_DO_CONTATO = "CAST((c.ultimo_contato_em AT TIME ZONE 'America/Sao_Paulo') AS date)"
FILTROS_DE_EMPRESA = f"""
      AND (CAST(:status AS text[]) IS NULL OR {STATUS_DA_EMPRESA} = ANY(CAST(:status AS text[])))
      AND (CAST(:faixa_lo AS int) IS NULL OR EXISTS (
            SELECT 1 FROM t WHERE t.empresa = e.empresa
               AND t.atraso >= CAST(:faixa_lo AS int)
               AND (CAST(:faixa_hi AS int) IS NULL OR t.atraso <= CAST(:faixa_hi AS int))))
      AND (CAST(:emp_campo AS text) IS NULL OR (
            (CAST(:emp_ini AS date) IS NULL OR
               CASE WHEN CAST(:emp_campo AS text) = 'promessa' THEN c.promessa_data
                    ELSE {DIA_DO_CONTATO} END >= CAST(:emp_ini AS date))
        AND (CAST(:emp_fim AS date) IS NULL OR
               CASE WHEN CAST(:emp_campo AS text) = 'promessa' THEN c.promessa_data
                    ELSE {DIA_DO_CONTATO} END <= CAST(:emp_fim AS date))))
      AND (NOT CAST(:nunca AS boolean) OR c.ultimo_contato_em IS NULL)
      AND (CAST(:sem_dias AS int) IS NULL OR c.ultimo_contato_em IS NULL
           OR {DIA_DO_CONTATO} < CAST(:hoje AS date) - CAST(:sem_dias AS int))
"""

# As empresas do recorte (sem busca nem "incluir só em atraso") e os títulos delas: o resumo
# conta em cima de `tr`. Sem filtro de empresa ativo, `tr` é `t` inteiro.
SQL_RECORTE = f"""
, recorte AS (
    SELECT e.*, c.status AS ciclo_status, c.promessa_data
    FROM empresas e
    LEFT JOIN tiny.cobranca_ciclos c ON c.empresa = e.empresa AND c.encerrado_em IS NULL
    WHERE TRUE {FILTROS_DE_EMPRESA}
),
tr AS (
    SELECT * FROM t WHERE NOT CAST(:restringe AS boolean) OR empresa IN (SELECT empresa FROM recorte)
)
"""

SQL_RESUMO = """
SELECT
    COALESCE(sum(saldo) FILTER (WHERE em_aberto), 0)                         AS total_a_receber,
    COALESCE(sum(saldo) FILTER (WHERE atraso > 0), 0)                        AS total_vencido,
    COALESCE(sum(saldo) FILTER (WHERE atraso BETWEEN 1 AND CAST(:carencia AS int)), 0) AS em_atraso,
    COALESCE(sum(saldo) FILTER (WHERE atraso > CAST(:carencia AS int)), 0)   AS inadimplente,
    count(*) FILTER (WHERE atraso > 0)                                       AS titulos_vencidos,
    count(*) FILTER (WHERE atraso > CAST(:carencia AS int))                  AS titulos_inadimplentes,
    count(DISTINCT empresa) FILTER (WHERE atraso > CAST(:carencia AS int))   AS empresas_inadimplentes
FROM tr
"""

# A safra inteira: o que passou de 30 dias (estritamente) sem pagar, na história; pago no dia 30
# ainda é em dia, e 30 dias de atraso ainda é atraso, como nas faixas. É o histórico todo: roda
# com os parâmetros SEM filtro, e por isso o "recuperado" não segue os filtros da tela.
SQL_SAFRA = """
SELECT COALESCE(sum(saldo) FILTER (WHERE atraso > CAST(:carencia AS int)), 0) AS inadimplente,
       COALESCE(sum(CASE WHEN em_aberto THEN saldo
                         WHEN liquidacao > vencimento + CAST(:carencia AS int) THEN valor
                         ELSE 0 END)
                FILTER (WHERE vencimento + CAST(:carencia AS int) < CAST(:hoje AS date)), 0)
                                                                              AS safra_inadimplente
FROM t
"""

SQL_FAIXA = """
SELECT count(*) AS titulos, count(DISTINCT empresa) AS empresas, COALESCE(sum(saldo), 0) AS valor
FROM tr
WHERE atraso >= CAST(:lo AS int) AND (CAST(:hi AS int) IS NULL OR atraso <= CAST(:hi AS int))
"""

SQL_CONTAGEM_COBRANCA = """
SELECT
    count(*) FILTER (WHERE valor_inadimplente > 0
                     AND COALESCE(ciclo_status, 'sem_contato') = 'sem_contato') AS sem_contato,
    count(*) FILTER (WHERE ciclo_status = 'promessa'
                     AND promessa_data BETWEEN CAST(:hoje AS date)
                                           AND CAST(:hoje AS date) + 7)       AS promessas_7_dias,
    count(*) FILTER (WHERE ciclo_status = 'quebrada')                         AS promessas_quebradas,
    count(*) FILTER (WHERE ciclo_status = 'negociacao')                       AS em_negociacao
FROM recorte
"""


def resumo(db: Session, hoje: date, *, status: Optional[List[str]] = None, faixa: Optional[str] = None,
           data_tipo: Optional[str] = None, data_inicio: Optional[date] = None,
           data_fim: Optional[date] = None, sem_contato: Optional[str] = None) -> ResumoDeInadimplencia:
    """Os cards. Seguem os filtros da lista, menos a busca por nome. A barra de faixas ignora o
    filtro de faixa (senão escolher uma zeraria as outras); o recuperado ignora todos."""
    recorte = dict(status=status, faixa=faixa, data_tipo=data_tipo, data_inicio=data_inicio,
                   data_fim=data_fim, sem_contato=sem_contato)
    p = params_do_recorte(hoje, **recorte)
    base = SQL_BASE + SQL_RECORTE
    linha = db.execute(text(base + SQL_RESUMO), p).mappings().one()
    cobranca = db.execute(text(base + SQL_CONTAGEM_COBRANCA), p).mappings().one()
    safra = db.execute(text(SQL_BASE + SQL_SAFRA), params_base(hoje)).mappings().one()

    pf = params_do_recorte(hoje, **{**recorte, "faixa": None})
    faixas = []
    for nome, (lo, hi) in FAIXAS.items():
        f = db.execute(text(base + SQL_FAIXA), {**pf, "lo": lo, "hi": hi}).mappings().one()
        faixas.append(Faixa(faixa=nome, titulos=f["titulos"], empresas=f["empresas"],
                            valor=float(f["valor"])))

    total = float(linha["total_a_receber"])
    inad = float(linha["inadimplente"])
    inad_global = float(safra["inadimplente"])
    safra_global = float(safra["safra_inadimplente"])
    return ResumoDeInadimplencia(
        total_a_receber=total,
        total_vencido=float(linha["total_vencido"]),
        em_atraso=float(linha["em_atraso"]),
        inadimplente=inad,
        inadimplencia_carteira=(inad / total) if total else 0.0,
        recuperado=(1 - inad_global / safra_global) if safra_global else None,
        titulos_vencidos=linha["titulos_vencidos"],
        titulos_inadimplentes=linha["titulos_inadimplentes"],
        empresas_inadimplentes=linha["empresas_inadimplentes"],
        faixas=faixas,
        **{k: int(v) for k, v in cobranca.items()},
    )


# ─────────────────────────────────────────────────────────────── lista

class EmpresaDaLista(BaseModel):
    empresa: str
    nome: str
    documento: Optional[str]
    #: raiz do CNPJ (8 dígitos); nulo para CPF e sem documento
    grupo: Optional[str]
    #: quantos CNPJs da mesma raiz estão devendo, ele incluído (1 sem grupo)
    cnpjs_no_grupo: int
    titulos: int
    valor_devido: float
    valor_inadimplente: float
    valor_possivel_pagamento: float = 0
    maior_atraso: int
    status: Optional[str]
    proxima_data: Optional[date]
    ultimo_contato: Optional[datetime]


class PaginaDeEmpresas(BaseModel):
    itens: List[EmpresaDaLista]
    total: int
    limite: int
    offset: int
    # Empresas da lista filtrada (todas as páginas) já no fim por cobertura total; alimenta o
    # aviso do topo da Cobrança (spec 2026-12-16-quatro-entregas).
    possivel_no_fim: int = 0


# Ordenação por lista fechada: o ORDER BY não aceita bind param. A empresa com todo o
# vencido coberto por possível pagamento vai para o fim em qualquer ordem (pedido do
# Nicholson, spec 2026-12-10-possivel-pagamento-em-cor-design.md); no valor, vale o que
# sobra a cobrar.
COBERTA = "valor_possivel > 0 AND valor_possivel >= valor_vencido"
COBERTA_NO_FIM = f"({COBERTA}), "
ORDENACOES_DE_EMPRESAS = {k: COBERTA_NO_FIM + v for k, v in {
    "valor": "valor_vencido - valor_possivel {d}, empresa",
    "maior_atraso": "maior_atraso {d}, valor_vencido DESC",
    "titulos": "titulos {d}, valor_vencido DESC",
    "nome": "nome {d}, empresa",
    "status": "status {d} NULLS LAST, valor_vencido DESC",
    "proxima_data": "proxima_data {d} NULLS LAST, valor_vencido DESC",
    "ultimo_contato": "ultimo_contato {d} NULLS FIRST, valor_vencido DESC",
}.items()}

SQL_LISTA = f"""
, lista AS (
    SELECT e.*,
           {STATUS_DA_EMPRESA} AS status,
           c.promessa_data      AS proxima_data,
           c.ultimo_contato_em  AS ultimo_contato
    FROM empresas e
    LEFT JOIN tiny.cobranca_ciclos c ON c.empresa = e.empresa AND c.encerrado_em IS NULL
    WHERE (CAST(:incluir_atraso AS boolean) OR e.valor_inadimplente > 0)
      {FILTROS_DE_EMPRESA}
      AND (CAST(:busca AS text) IS NULL
           OR lower(e.nome) LIKE '%' || lower(CAST(:busca AS text)) || '%'
           -- só dígitos (com pontuação) e exatamente 8: é a raiz (o clique no grupo), por prefixo
           OR (CAST(:busca_raiz AS text) IS NOT NULL
               AND EXISTS (SELECT 1 FROM t WHERE t.empresa = e.empresa AND length(t.doc) = 14
                   AND t.doc LIKE CAST(:busca_raiz AS text) || '%'))
           OR (CAST(:busca_raiz AS text) IS NULL
               AND length(regexp_replace(CAST(:busca AS text), '[^0-9]', '', 'g')) >= 3
               AND EXISTS (SELECT 1 FROM t WHERE t.empresa = e.empresa
                   AND t.doc LIKE '%' || regexp_replace(CAST(:busca AS text), '[^0-9]', '', 'g') || '%'))
           OR EXISTS (SELECT 1 FROM t WHERE t.empresa = e.empresa
                   AND lower(t.cliente_nome) LIKE '%' || lower(CAST(:busca AS text)) || '%'))
)
"""


def raiz_da_busca(busca: Optional[str]) -> Optional[str]:
    """Busca só de dígitos (aceita `.`, `/`, `-` e espaço) com exatamente 8: a raiz do CNPJ."""
    texto = (busca or "").strip()
    digitos = re.sub(r"[^0-9]", "", texto)
    return digitos if _SO_DOCUMENTO.fullmatch(texto) and len(digitos) == 8 else None


def pagina_de_empresas(db: Session, hoje: date, *, busca: Optional[str], status: Optional[List[str]],
                       faixa: Optional[str], incluir_atraso: bool, ordenar_por: str, direcao: str,
                       limite: int, offset: int, data_tipo: Optional[str] = None,
                       data_inicio: Optional[date] = None, data_fim: Optional[date] = None,
                       sem_contato: Optional[str] = None) -> PaginaDeEmpresas:
    p = {**params_do_recorte(hoje, status=status, faixa=faixa, data_tipo=data_tipo,
                             data_inicio=data_inicio, data_fim=data_fim, sem_contato=sem_contato),
         "busca": (busca or "").strip() or None, "busca_raiz": raiz_da_busca(busca),
         "incluir_atraso": incluir_atraso}
    contagem = db.execute(text(
        SQL_BASE + SQL_LISTA
        + f"SELECT count(*) AS total, count(*) FILTER (WHERE {COBERTA}) AS possivel_no_fim FROM lista"),
        p).mappings().one()
    # `direcao` entra no ORDER BY, que não aceita bind param: só ASC ou DESC chegam ao SQL.
    d = "DESC" if str(direcao).lower() == "desc" else "ASC"
    ordem = ORDENACOES_DE_EMPRESAS[ordenar_por].format(d=d)
    linhas = db.execute(
        text(SQL_BASE + SQL_LISTA + f"SELECT * FROM lista ORDER BY {ordem} LIMIT :limite OFFSET :offset"),
        {**p, "limite": limite, "offset": offset},
    ).mappings()
    itens = [
        EmpresaDaLista(
            empresa=l["empresa"], nome=l["nome"] or "",
            documento=documento_exibido(l["empresa"]),
            grupo=l["grupo"], cnpjs_no_grupo=l["cnpjs_no_grupo"],
            titulos=l["titulos"], valor_devido=float(l["valor_vencido"]),
            valor_inadimplente=float(l["valor_inadimplente"]), maior_atraso=l["maior_atraso"],
            valor_possivel_pagamento=float(l["valor_possivel"]),
            status=l["status"], proxima_data=l["proxima_data"], ultimo_contato=l["ultimo_contato"],
        )
        for l in linhas
    ]
    return PaginaDeEmpresas(itens=itens, total=contagem["total"], limite=limite, offset=offset,
                           possivel_no_fim=contagem["possivel_no_fim"])


# ─────────────────────────────────────────────────────────────── detalhe

class Ciclo(BaseModel):
    id: int
    status: str
    promessa_data: Optional[date]
    promessa_valor: Optional[float]
    promessa_condicoes: Optional[str]
    aberto_em: datetime
    aberto_por: str
    encerrado_em: Optional[datetime]
    ultimo_contato_em: Optional[datetime]
    #: ciclo da raiz do CNPJ, de antes da cobrança passar a ser por CNPJ
    do_grupo: bool = False


class AnexoDoEvento(BaseModel):
    id: int
    nome_original: str
    tipo: str
    tamanho: int
    enviado_por: str
    enviado_em: datetime


class Evento(BaseModel):
    id: int
    ciclo_id: int
    ocorrido_em: datetime
    registrado_em: datetime
    registrado_por: str
    tipo: str
    canal: Optional[str]
    filial_cnpj: Optional[str]
    status_anterior: Optional[str]
    status_novo: Optional[str]
    promessa_data: Optional[date]
    promessa_valor: Optional[float]
    promessa_condicoes: Optional[str]
    anotacao: Optional[str]
    valor_inadimplente: Optional[float]
    anexos: List[AnexoDoEvento] = []
    #: evento de um ciclo da raiz do CNPJ, de antes da cobrança passar a ser por CNPJ
    do_grupo: bool = False


class DetalheDaEmpresa(BaseModel):
    empresa: str
    nome: str
    documento: Optional[str]
    #: raiz do CNPJ (8 dígitos); nulo para CPF e sem documento
    grupo: Optional[str]
    #: quantos CNPJs da mesma raiz estão devendo, ele incluído (1 sem grupo)
    cnpjs_no_grupo: int
    valor_devido: float
    valor_inadimplente: float
    maior_atraso: int
    telefone: Optional[str]
    email: Optional[str]
    observacao: Optional[str]
    observacao_por: Optional[str]
    observacao_em: Optional[datetime]
    #: a observação mostrada é a da raiz (o CNPJ não tem a própria)
    observacao_do_grupo: bool
    ciclo: Optional[Ciclo]
    ciclos_anteriores: List[Ciclo]
    eventos: List[Evento]


def valores_da_empresa(db: Session, hoje: date, empresa: str) -> Optional[dict]:
    linha = db.execute(
        text(SQL_BASE + "SELECT * FROM empresas WHERE empresa = :empresa"),
        {**params_base(hoje), "empresa": empresa},
    ).mappings().first()
    return dict(linha) if linha else None


def grupo_da_empresa(empresa: str) -> Optional[str]:
    """A raiz do CNPJ (8 dígitos); CPF e sem documento não têm grupo."""
    return empresa[:8] if len(empresa) == 14 and empresa.isdigit() else None


def detalhe_da_empresa(db: Session, hoje: date, empresa: str) -> Optional[DetalheDaEmpresa]:
    grupo = grupo_da_empresa(empresa)
    # `:grupo` nulo (CPF, sem documento) não casa nada: `c.empresa = NULL` nunca é verdade.
    # Os ciclos e eventos do grupo são os da chave antiga (a raiz), de antes da migração 025.
    p = {**params_base(hoje), "empresa": empresa, "grupo": grupo}
    valores = valores_da_empresa(db, hoje, empresa)
    ciclos = [Ciclo(**dict(c)) for c in db.execute(text(
        "SELECT id, status, promessa_data, promessa_valor, promessa_condicoes, aberto_em,"
        " aberto_por, encerrado_em, ultimo_contato_em, empresa <> :empresa AS do_grupo"
        " FROM tiny.cobranca_ciclos"
        " WHERE empresa = :empresa OR empresa = CAST(:grupo AS text) ORDER BY aberto_em DESC"
    ), p).mappings()]
    aberto = next((c for c in ciclos if c.encerrado_em is None and not c.do_grupo), None)
    if valores is None and aberto is None:
        return None

    contato = db.execute(text(SQL_BASE + """
        SELECT cliente_fone, cliente_email FROM t WHERE empresa = :empresa
        ORDER BY emissao DESC, id DESC LIMIT 1
    """), p).mappings().first() or {}
    # a observação do CNPJ vence; sem ela, vale a da raiz (gravar grava sempre no CNPJ)
    obs = db.execute(text(
        "SELECT observacao, alterado_por, alterado_em, empresa <> :empresa AS do_grupo"
        " FROM tiny.cobranca_empresas"
        " WHERE empresa = :empresa OR empresa = CAST(:grupo AS text)"
        " ORDER BY empresa = :empresa DESC LIMIT 1"
    ), p).mappings().first() or {}
    eventos = [Evento(**dict(e)) for e in db.execute(text("""
        SELECT ev.*, c.empresa <> :empresa AS do_grupo FROM tiny.cobranca_eventos ev
        JOIN tiny.cobranca_ciclos c ON c.id = ev.ciclo_id
        WHERE c.empresa = :empresa OR c.empresa = CAST(:grupo AS text)
        ORDER BY ev.ocorrido_em DESC, ev.id DESC
    """), p).mappings()]
    # Os anexos de todos os eventos numa consulta só; apagado não aparece. Sem a tabela (backend
    # implantado antes da migração 014), segue sem anexos: senão o modal dava 500 e o registro de
    # contato gravava e respondia 500 — e a pessoa gravava de novo, em dobro.
    anexos: dict = {}
    tem_anexos = db.execute(text("SELECT to_regclass('tiny.cobranca_anexos') IS NOT NULL")).scalar()
    for a in [] if not tem_anexos else db.execute(text("""
        SELECT a.evento_id, a.id, a.nome_original, a.tipo, a.tamanho, a.enviado_por, a.enviado_em
        FROM tiny.cobranca_anexos a
        JOIN tiny.cobranca_eventos ev ON ev.id = a.evento_id
        JOIN tiny.cobranca_ciclos c ON c.id = ev.ciclo_id
        WHERE (c.empresa = :empresa OR c.empresa = CAST(:grupo AS text)) AND a.apagado_em IS NULL
        ORDER BY a.enviado_em, a.id
    """), p).mappings():
        dados = dict(a)
        anexos.setdefault(dados.pop("evento_id"), []).append(AnexoDoEvento(**dados))
    for e in eventos:
        e.anexos = anexos.get(e.id, [])

    v = valores or {"nome": "", "valor_vencido": 0,
                    "valor_inadimplente": 0, "maior_atraso": 0}
    if not v["nome"]:
        v["nome"] = db.execute(text(SQL_BASE + """
            SELECT cliente_nome FROM t WHERE empresa = :empresa ORDER BY emissao DESC, id DESC LIMIT 1
        """), p).scalar() or empresa
    if valores is not None:
        cnpjs_no_grupo = valores["cnpjs_no_grupo"]
    elif grupo is not None:
        # sem vencido (só o ciclo aberto): conta os outros CNPJs da raiz que estão devendo
        # ele mesmo conta: o campo é sempre >= 1, como na lista
        cnpjs_no_grupo = max(1, db.execute(
            text(SQL_BASE + "SELECT count(*) FROM empresas WHERE grupo = :grupo"), p).scalar_one())
    else:
        cnpjs_no_grupo = 1
    return DetalheDaEmpresa(
        empresa=empresa, nome=v["nome"],
        documento=documento_exibido(empresa),
        grupo=grupo, cnpjs_no_grupo=cnpjs_no_grupo,
        valor_devido=float(v["valor_vencido"]), valor_inadimplente=float(v["valor_inadimplente"]),
        maior_atraso=v["maior_atraso"],
        telefone=contato.get("cliente_fone"), email=contato.get("cliente_email"),
        observacao=obs.get("observacao"), observacao_por=obs.get("alterado_por"),
        observacao_em=obs.get("alterado_em"), observacao_do_grupo=bool(obs.get("do_grupo")),
        ciclo=aberto,
        # o ciclo da raiz ainda aberto (antes da migração 025) também vai para cá: não é deste CNPJ
        ciclos_anteriores=[c for c in ciclos if c is not aberto],
        eventos=eventos,
    )


class TituloDaCobranca(ContaDaTela):
    """Título do modal: o da tela de Contas mais o que a conciliação sabe dele."""
    #: pago no banco (casamento forte), ainda sem baixa no Tiny — a tela mostra riscado
    pago_no_banco_em: Optional[date] = None
    #: casamento provável: segue cobrado, com o aviso "possível pagamento em DD/MM"
    possivel_pagamento_em: Optional[date] = None


def titulos_da_empresa(db: Session, hoje: date, empresa: str) -> List[TituloDaCobranca]:
    """Os títulos em aberto da empresa, vencidos e a vencer, no formato da tela de Contas,
    mais os pagos no banco sem baixa no Tiny (marcados)."""
    p = {**params_base(hoje), "empresa": empresa, "nao_vencem": SITUACOES_QUE_NAO_VENCEM}
    sql = (SQL_BASE + ", banco_da_empresa AS (SELECT id AS b_id, pago_banco_em, possivel_pagamento_em"
           " FROM t WHERE empresa = :empresa AND (em_aberto OR pago_no_banco))"
           " SELECT " + COLUNAS_DA_TELA.format(campo_emissao="data")
           + ", forma_pagamento, portador, bde.pago_banco_em AS pago_no_banco_em,"
           " bde.possivel_pagamento_em FROM tiny.contas_receber"
           " JOIN banco_da_empresa bde ON bde.b_id = contas_receber.id"
           " ORDER BY vencimento, id")
    return [TituloDaCobranca(**dict(l)) for l in db.execute(text(sql), p).mappings()]


# ─────────────────────────────────────────────────────────────── pagos no banco

_RPS_COM_NFSE = re.compile(r"RPS\s*n[ºo°]?\s*\d+.*?\bNF\s*n?[ºo°]?\s*(\d+)", re.I | re.S)
_NF = re.compile(r"\bNF\s*n?[ºo°]?\s*(\d+)", re.I)
_RPS = re.compile(r"\bRPS\s*n?[ºo°]?\s*(\d+)", re.I)


def nota_do_historico(historico: Optional[str]) -> Optional[str]:
    """O número da nota que o financeiro escreve no histórico do título.

    "RPS nº 004089 - Referente a NF 384" → "NFS-e 384" (o RPS virou a NFS-e 384);
    "Ref. a NF nº 7751" e "Referente NF452" → "NF 7751"/"NF 452"; só RPS → "RPS 3913".
    """
    if not historico:
        return None
    for padrao, rotulo in ((_RPS_COM_NFSE, "NFS-e"), (_NF, "NF"), (_RPS, "RPS")):
        achou = padrao.search(historico)
        if achou:
            return f"{rotulo} {achou.group(1).lstrip('0') or '0'}"
    return None


class TituloPagoNoBanco(BaseModel):
    id: int
    cliente: str
    documento: Optional[str]
    numero: Optional[str]
    historico: Optional[str]
    nota: Optional[str]
    vencimento: date
    valor: float
    pago_em: date
    banco: Optional[str]
    # Só a diretoria recebe (gestão financeira); para o financeiro vão nulos.
    criterio: Optional[str] = None
    contraparte: Optional[str] = None
    descricao: Optional[str] = None
    valor_movimento: Optional[float] = None
    # Por que a baixa automática ainda não o pegou (`baixa_tiny.motivos_fora_da_baixa`).
    # É operacional: vai para o financeiro também.
    fora_da_baixa_automatica: Optional[str] = None


class EstadoDaConciliacao(BaseModel):
    atualizada: bool
    rodada_em: Optional[datetime] = None   # só diretoria
    bancos_parados: List[BancoParado] = []  # a Pluggy não os atualiza: a lista pode estar incompleta


class PagosNoBanco(BaseModel):
    titulos: List[TituloPagoNoBanco]
    quantidade: int
    valor: float
    conciliacao: EstadoDaConciliacao
    # Fim da última leitura do contas a receber no Tiny que reconferiu os abertos
    # (botão "Puxar baixas"); nulo se nunca houve. Ver `extrair_contas --so-reconferir`.
    tiny_lido_em: Optional[datetime] = None


# Todos os pagos no banco sem baixa no Tiny, vencidos ou não: é a lista de baixas do
# financeiro, não a de inadimplência — por isso não segue os filtros da aba.
SQL_PAGOS_NO_BANCO = """
SELECT t.id, t.cliente_nome AS cliente, t.cliente_cpf_cnpj AS documento,
       r.nro_documento AS numero, r.historico, t.vencimento, t.valor,
       t.pago_banco_em AS pago_em, i.banco, cas.criterio, mov.contraparte_nome AS contraparte,
       mov.descricao, cas.valor_movimento
  FROM t
  JOIN tiny.contas_receber r ON r.id = t.id
  JOIN operacao.conciliacao_casamentos cas ON cas.lado = 'receber' AND cas.titulo_id = t.id
  JOIN operacao.pluggy_transacoes mov ON mov.transacao_id = cas.transacao_id
  LEFT JOIN operacao.pluggy_itens i ON i.item_id = mov.item_id
 WHERE t.pago_no_banco
 ORDER BY t.pago_banco_em DESC, t.id
"""

_CAMPOS_DA_GESTAO = ("criterio", "contraparte", "descricao", "valor_movimento")


# `fim` e não `resultado`: a reconferência completa vale mesmo se o job falhou depois dela.
SQL_TINY_LIDO_EM = """
SELECT max(fim) FROM operacao.execucoes_job
 WHERE job = 'extrair_contas' AND contagens ? 'receber: reconferida'
"""


def pagos_no_banco(db: Session, hoje: date, *, diretoria: bool) -> PagosNoBanco:
    """O card "Pago no banco, falta baixar no Tiny". O corte por papel é aqui, não na rota:
    o financeiro (operacional) só recebe o que usa para dar a baixa. Decisão de 08/12/2026."""
    linhas = db.execute(text(SQL_BASE + SQL_PAGOS_NO_BANCO), params_base(hoje)).mappings().all()
    titulos = []
    for l in linhas:
        d = dict(l)
        d["nota"] = nota_do_historico(d["historico"])
        if not diretoria:
            d.update({c: None for c in _CAMPOS_DA_GESTAO})
        titulos.append(TituloPagoNoBanco(**d))
    # import aqui: `baixa_tiny` importa deste módulo
    from app.core.baixa_tiny import motivos_fora_da_baixa
    motivos = motivos_fora_da_baixa(db, [t.id for t in titulos])
    for t in titulos:
        t.fora_da_baixa_automatica = motivos.get(t.id)
    rodada_em = db.execute(text(
        "SELECT max(iniciada_em) FROM operacao.conciliacao_rodadas")).scalar()
    atualizada = bool(db.execute(text(
        "SELECT CAST(:r AS timestamptz) >= now() - make_interval(days => CAST(:f AS int))"),
        {"r": rodada_em, "f": FRESCOR_DA_CONCILIACAO_DIAS}).scalar()) if rodada_em else False
    tiny_lido_em = db.execute(text(SQL_TINY_LIDO_EM)).scalar()
    parados = db.execute(SQL_BANCOS_PARADOS, {"dias": DIAS_BANCO_PARADO}).mappings().all()
    return PagosNoBanco(
        titulos=titulos, quantidade=len(titulos), valor=sum(t.valor for t in titulos),
        conciliacao=EstadoDaConciliacao(atualizada=atualizada,
                                        rodada_em=rodada_em if diretoria else None,
                                        bancos_parados=[BancoParado(**p) for p in parados]),
        tiny_lido_em=tiny_lido_em)


# ─────────────────────────────────────────────────────────────── indicadores

class PontoDeTaxa(BaseModel):
    valor: float
    inadimplente: float
    titulos: int
    titulos_inadimplentes: int
    taxa: Optional[float]


class MesDeTaxa(PontoDeTaxa):
    mes: str            # "AAAA-MM"
    em_apuracao: bool


class AnoDeTaxa(PontoDeTaxa):
    ano: int
    ano_corrente: bool


class OpcoesDosFiltros(BaseModel):
    categorias: List[str]
    formas_pagamento: List[str]
    ufs: List[str]


class Indicadores(BaseModel):
    mensal: List[MesDeTaxa]
    anual: List[AnoDeTaxa]
    total: PontoDeTaxa
    desde: Optional[date]
    ultimo_fechado: Optional[MesDeTaxa]
    media_12_meses: Optional[float]
    opcoes: OpcoesDosFiltros


# As opções dos selects saem da base inteira, SEM os filtros: escolher uma categoria não pode
# sumir com as outras do select. Nulo e vazio ficam de fora — a tela acrescenta "Sem …" (`__sem__`).
SQL_OPCOES = """
SELECT array_agg(DISTINCT trim(categoria) ORDER BY trim(categoria)) FILTER (WHERE trim(categoria) <> '')             AS categorias,
       array_agg(DISTINCT trim(forma_pagamento) ORDER BY trim(forma_pagamento)) FILTER (WHERE trim(forma_pagamento) <> '') AS formas_pagamento,
       array_agg(DISTINCT trim(cliente_uf) ORDER BY trim(cliente_uf)) FILTER (WHERE trim(cliente_uf) <> '')           AS ufs
FROM tiny.contas_receber
WHERE excluida_na_origem_em IS NULL
  AND lower(COALESCE(situacao, '')) <> ALL(CAST(:canceladas AS text[]))
"""


SQL_MADUROS = """
, maduros AS (
    SELECT vencimento, valor,
           CASE WHEN em_aberto THEN saldo
                WHEN liquidacao > vencimento + CAST(:carencia AS int) THEN valor
                ELSE 0 END AS inad
    FROM t
    WHERE vencimento + CAST(:carencia AS int) < CAST(:hoje AS date)
)
"""
_SOMAS = ("COALESCE(sum(valor), 0) AS valor, COALESCE(sum(inad), 0) AS inadimplente,"
          " count(*) AS titulos, count(*) FILTER (WHERE inad > 0) AS titulos_inadimplentes")


def _taxa(l) -> dict:
    valor = float(l["valor"])
    inad = float(l["inadimplente"])
    return {"valor": valor, "inadimplente": inad, "titulos": l["titulos"],
            "titulos_inadimplentes": l["titulos_inadimplentes"],
            "taxa": (inad / valor) if valor else None}


def opcoes_dos_filtros(db: Session) -> OpcoesDosFiltros:
    l = db.execute(text(SQL_OPCOES), {"canceladas": SITUACOES_CANCELADAS}).mappings().one()
    # A ordem é a do banco (collation): o `sorted` do Python jogava "Água" e minúsculas para o fim.
    return OpcoesDosFiltros(**{k: list(v or []) for k, v in l.items()})


def indicadores(db: Session, hoje: date, *, mes_inicio: Optional[str] = None, mes_fim: Optional[str] = None,
                categoria: Optional[List[str]] = None, forma_pagamento: Optional[List[str]] = None,
                uf: Optional[List[str]] = None, cliente: Optional[str] = None) -> Indicadores:
    """A taxa de safra no recorte de títulos pedido. Sem período, a série mensal são os últimos
    `MESES_NA_SERIE` meses; com período, são os meses dele, sem teto (o recorte já está nos títulos)."""
    p = params_de_titulos(hoje, mes_inicio=mes_inicio, mes_fim=mes_fim, categoria=categoria,
                          forma_pagamento=forma_pagamento, uf=uf, cliente=cliente)
    if p["tit_ini"] is not None or p["tit_fim"] is not None:
        p["inicio_serie"] = None
    else:
        primeiro = date(hoje.year, hoje.month, 1)
        ano, mes = primeiro.year, primeiro.month - (MESES_NA_SERIE - 1)
        while mes <= 0:
            mes += 12
            ano -= 1
        p["inicio_serie"] = date(ano, mes, 1)
    p["ano_inicial"] = ANO_INICIAL

    mensal = []
    for l in db.execute(text(SQL_BASE + SQL_MADUROS + f"""
        SELECT to_char(vencimento, 'YYYY-MM') AS mes,
               (date_trunc('month', vencimento) + interval '1 month' - interval '1 day'
                + CAST(:carencia AS int) * interval '1 day') >= CAST(:hoje AS date) AS em_apuracao,
               {_SOMAS}
        FROM maduros
        WHERE CAST(:inicio_serie AS date) IS NULL OR vencimento >= CAST(:inicio_serie AS date)
        GROUP BY 1, 2 ORDER BY 1
    """), p).mappings():
        mensal.append(MesDeTaxa(mes=l["mes"], em_apuracao=l["em_apuracao"], **_taxa(l)))

    anual = [AnoDeTaxa(ano=l["ano"], ano_corrente=l["ano"] == hoje.year, **_taxa(l))
             for l in db.execute(text(SQL_BASE + SQL_MADUROS + f"""
        SELECT CAST(EXTRACT(YEAR FROM vencimento) AS int) AS ano, {_SOMAS}
        FROM maduros WHERE EXTRACT(YEAR FROM vencimento) >= :ano_inicial
        GROUP BY 1 ORDER BY 1
    """), p).mappings()]

    tot = db.execute(text(SQL_BASE + SQL_MADUROS + f"SELECT min(vencimento) AS desde, {_SOMAS} FROM maduros"),
                     p).mappings().one()

    fechados = [m for m in mensal if not m.em_apuracao]
    ultimos = fechados[-12:]
    soma_v = sum(m.valor for m in ultimos)
    return Indicadores(
        mensal=mensal, anual=anual, total=PontoDeTaxa(**_taxa(tot)), desde=tot["desde"],
        ultimo_fechado=fechados[-1] if fechados else None,
        media_12_meses=(sum(m.inadimplente for m in ultimos) / soma_v) if soma_v else None,
        opcoes=opcoes_dos_filtros(db),
    )


# ─────────────────────────────────────────────────────────────── fila do dia
# Quem cobrar hoje, por quê. Spec: docs/superpowers/specs/2026-12-08-fila-e-semana-design.md

#: Quantas empresas a fila devolve.
TAMANHO_DA_FILA = 15
#: Sem contato há mais que isto entra no motivo `sem_contato`; quebrada mais velha que isto
#: deixa de ser prioridade (cai no `sem_contato`).
DIAS_SEM_CONTATO = 7
#: Status que só entram na fila pelos motivos de promessa.
STATUS_FORA_DO_SEM_CONTATO = ("promessa", "negociacao", "contestado", "juridico", "perda")
#: Status em que "virou inadimplente" não é novidade a cobrar.
STATUS_FORA_DO_VIROU = ("contestado", "juridico", "perda")

MOTIVOS_DA_FILA = ("promessa_hoje", "promessa_quebrada", "virou_inadimplente", "sem_contato")


def ultimo_dia_util(hoje: date) -> date:
    """O dia útil anterior a `hoje` (seg–sex; feriado não conta — decisão de 08/12/2026)."""
    from datetime import timedelta

    d = hoje - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


class ItemDaFila(BaseModel):
    empresa: str
    nome: str
    documento: Optional[str]
    grupo: Optional[str]
    cnpjs_no_grupo: int
    motivo: str
    explicacao: str
    valor_vencido: float
    valor_inadimplente: float
    titulos: int
    maior_atraso: int
    status: Optional[str]
    promessa_data: Optional[date]
    ultimo_contato: Optional[datetime]
    fone: Optional[str]
    email: Optional[str]


class FilaDoDia(BaseModel):
    dia: date
    itens: List[ItemDaFila]
    total_candidatos: int


SQL_FILA = f"""
, por_empresa AS (
    -- uma passada só em `t` (antes eram duas subconsultas correlatas por empresa)
    SELECT empresa,
           max(atraso) FILTER (WHERE atraso > CAST(:carencia AS int)
               AND atraso - (CAST(:hoje AS date) - CAST(:ultimo_util AS date))
                   <= CAST(:carencia AS int))                         AS virou_com,
           (array_agg(cliente_fone ORDER BY emissao DESC, id DESC))[1]  AS fone,
           (array_agg(cliente_email ORDER BY emissao DESC, id DESC))[1] AS email
    FROM t
    WHERE em_aberto
    GROUP BY empresa
),
candidatos AS (
    SELECT e.*,
           {STATUS_DA_EMPRESA} AS status,
           c.promessa_data, c.ultimo_contato_em AS ultimo_contato,
           pe.virou_com, pe.fone, pe.email
    FROM empresas e
    LEFT JOIN por_empresa pe ON pe.empresa = e.empresa
    LEFT JOIN tiny.cobranca_ciclos c ON c.empresa = e.empresa AND c.encerrado_em IS NULL
),
motivados AS (
    SELECT *,
           CASE
             WHEN status = 'promessa' AND promessa_data = CAST(:hoje AS date) THEN 'promessa_hoje'
             -- `promessa` vencida também: o job que a vira `quebrada` pode não ter rodado hoje
             WHEN status IN ('promessa', 'quebrada') AND promessa_data < CAST(:hoje AS date)
                  AND promessa_data >= CAST(:hoje AS date) - CAST(:dias_sem AS int) THEN 'promessa_quebrada'
             WHEN virou_com IS NOT NULL
                  AND COALESCE(status, '') <> ALL(CAST(:fora_virou AS text[])) THEN 'virou_inadimplente'
             WHEN valor_inadimplente > 0
                  AND COALESCE(status, '') <> ALL(CAST(:fora_sem AS text[]))
                  AND (ultimo_contato IS NULL
                       OR CAST((ultimo_contato AT TIME ZONE 'America/Sao_Paulo') AS date)
                          < CAST(:hoje AS date) - CAST(:dias_sem AS int)) THEN 'sem_contato'
           END AS motivo
    FROM candidatos
)
SELECT *, count(*) OVER () AS total
FROM motivados
WHERE motivo IS NOT NULL
ORDER BY CASE motivo WHEN 'promessa_hoje' THEN 1 WHEN 'promessa_quebrada' THEN 2
                     WHEN 'virou_inadimplente' THEN 3 ELSE 4 END,
         CASE WHEN motivo = 'sem_contato' THEN valor_inadimplente ELSE valor_vencido END DESC,
         empresa
LIMIT CAST(:tamanho AS int)
"""


def _reais(v: float) -> str:
    return "R$ " + f"{v:,.0f}".replace(",", ".")


def _explicacao(l) -> str:
    titulos = f"{l['titulos']} título{'s' if l['titulos'] != 1 else ''}"
    if l["motivo"] == "promessa_hoje":
        return f"prometeu pagar hoje; {_reais(float(l['valor_vencido']))} vencidos em {titulos}"
    if l["motivo"] == "promessa_quebrada":
        return (f"promessa para {l['promessa_data']:%d/%m} venceu sem pagamento; "
                f"{_reais(float(l['valor_vencido']))} vencidos em {titulos}")
    if l["motivo"] == "virou_inadimplente":
        return (f"passou de {CARENCIA_DIAS} dias de atraso desde o último dia útil; "
                f"{_reais(float(l['valor_vencido']))} vencidos em {titulos}, o mais velho com {l['maior_atraso']} dias")
    quando = (f"último contato em {l['ultimo_contato'].astimezone(FUSO_DA_EMPRESA):%d/%m}" if l["ultimo_contato"]
              else "nunca foi contatada")
    return (f"{_reais(float(l['valor_inadimplente']))} inadimplentes em {titulos}, "
            f"{l['maior_atraso']} dias no mais velho; {quando}")


def fila_do_dia(db: Session, hoje: date) -> FilaDoDia:
    p = {**params_base(hoje), "ultimo_util": ultimo_dia_util(hoje), "dias_sem": DIAS_SEM_CONTATO,
         "fora_sem": list(STATUS_FORA_DO_SEM_CONTATO), "fora_virou": list(STATUS_FORA_DO_VIROU),
         "tamanho": TAMANHO_DA_FILA}
    linhas = db.execute(text(SQL_BASE + SQL_FILA), p).mappings().all()
    itens = []
    for l in linhas:
        itens.append(ItemDaFila(
            empresa=l["empresa"], nome=l["nome"] or "",
            documento=documento_exibido(l["empresa"]),
            grupo=l["grupo"], cnpjs_no_grupo=l["cnpjs_no_grupo"],
            motivo=l["motivo"], explicacao=_explicacao(l),
            valor_vencido=float(l["valor_vencido"]), valor_inadimplente=float(l["valor_inadimplente"]),
            titulos=l["titulos"], maior_atraso=l["maior_atraso"], status=l["status"],
            promessa_data=l["promessa_data"], ultimo_contato=l["ultimo_contato"],
            fone=l["fone"], email=l["email"]))
    return FilaDoDia(dia=hoje, itens=itens, total_candidatos=linhas[0]["total"] if linhas else 0)


# ---------------------------------------------------------------------------
# Uso da fila de cobrança: contatos por semana e o retrato de hoje.
# Spec: docs/superpowers/specs/2026-12-16-entregas-5-10-11-design.md (entrega 10)
# ---------------------------------------------------------------------------
class HojeDaCobranca(BaseModel):
    abertas: int
    nunca_contatadas: int
    sem_contato_7_dias: int


class SemanaDaCobranca(BaseModel):
    semana: date          # a segunda-feira
    parcial: bool         # a semana corrente, ainda em andamento
    contatos: int
    empresas_contatadas: int
    promessas: int


class UsoDaCobranca(BaseModel):
    hoje: HojeDaCobranca
    semanas: List[SemanaDaCobranca]


SQL_USO_HOJE = """
SELECT count(*)                                                         AS abertas,
       count(*) FILTER (WHERE ultimo_contato_em IS NULL)                AS nunca_contatadas,
       -- Corte: o início de `hoje` em São Paulo menos 7 dias (fixo em `hoje`, não em now()).
       count(*) FILTER (WHERE ultimo_contato_em
              < (CAST(:hoje AS date)::timestamp AT TIME ZONE 'America/Sao_Paulo') - interval '7 days'
       )                                                                AS sem_contato_7_dias
  FROM tiny.cobranca_ciclos
 WHERE encerrado_em IS NULL
"""

SQL_USO_SEMANAS = """
WITH semanas AS (
    SELECT CAST(generate_series(CAST(:primeira AS date), CAST(:atual AS date), interval '7 days') AS date) AS semana
), contatos AS (
    SELECT CAST(date_trunc('week', e.ocorrido_em AT TIME ZONE 'America/Sao_Paulo') AS date) AS semana,
           e.id, c.empresa, e.promessa_data
      FROM tiny.cobranca_eventos e
      JOIN tiny.cobranca_ciclos c ON c.id = e.ciclo_id
     WHERE e.tipo = 'contato'
)
SELECT s.semana,
       s.semana = CAST(:atual AS date)                                AS parcial,
       count(c.id)                                                    AS contatos,
       count(DISTINCT c.empresa)                                      AS empresas_contatadas,
       count(c.id) FILTER (WHERE c.promessa_data IS NOT NULL)         AS promessas
  FROM semanas s
  LEFT JOIN contatos c ON c.semana = s.semana
 GROUP BY s.semana
 ORDER BY s.semana
"""


def uso_da_cobranca(db: Session, *, semanas: int, hoje: date) -> UsoDaCobranca:
    """Quanto a fila está sendo usada: `semanas` semanas completas mais a corrente (parcial)."""
    atual = hoje - timedelta(days=hoje.weekday())
    p = {"hoje": hoje, "atual": atual, "primeira": atual - timedelta(weeks=semanas)}
    h = db.execute(text(SQL_USO_HOJE), p).mappings().one()
    linhas = db.execute(text(SQL_USO_SEMANAS), p).mappings().all()
    return UsoDaCobranca(hoje=HojeDaCobranca(**h), semanas=[SemanaDaCobranca(**l) for l in linhas])
