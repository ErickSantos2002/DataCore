"""Conciliação extrato x Tiny: resumo da última rodada, pendências e retiradas do sócio.

Lê `operacao.conciliacao_*` (gravadas pelo job `conciliar_bancos`), o extrato da Pluggy,
os títulos do Tiny e as notas (`silver.vendas`, `tiny.servicos`). Acesso: diretoria
(ids 1, 3 e 4); as três rotas também estão em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`.

O universo é o mesmo do job — movimentos e filtro de títulos vêm de
`app.core.conciliacao_sql`, que o job também usa — então o que aparece como "sem casamento" aqui é o que o
job viu e não casou. Exceção deliberada: a janela da rodada (com a mesma folga) só
limita os títulos `pago`; título aberto entra sempre, por mais antigo. Sem rodada, as
pendências ficam vazias.
"""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import security as acesso
from app.core.conciliacao_sql import (
    DE_ONDE_MOVIMENTOS, FILTRO_JANELA, FILTRO_TITULOS_BASE, FOLGA_DIAS, MOVIMENTO_EXTERNO, documentos_socios,
)
from app.models.database import SessionLocal
from app.services.pluggy_sincronizacao import hoje_em_sao_paulo

router = APIRouter(prefix="/financeiro/conciliacao", tags=["Financeiro — Conciliação"],
                   dependencies=[Depends(acesso.DIRETORIA)])

TAMANHO = 50

Tipo = Literal["recebido_aberto", "pago_aberto", "faturado_nao_recebido", "nota_sem_titulo",
               "entrada_sem_titulo", "saida_sem_titulo", "baixado_sem_movimento"]
TIPOS: tuple[str, ...] = Tipo.__args__
# Só estes têm movimento: nos outros o filtro de banco não se aplica.
COM_MOVIMENTO = {"recebido_aberto", "pago_aberto", "entrada_sem_titulo", "saida_sem_titulo"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _titulos_de(lado: str, tabela: str) -> str:
    return f"""
        SELECT '{lado}'::text AS lado, id, cliente_nome AS nome, cliente_cpf_cnpj AS documento,
               nro_documento AS numero, vencimento, valor, situacao,
               lower(COALESCE(situacao, '')) = 'pago' AS pago
          FROM tiny.{tabela}
         WHERE {FILTRO_TITULOS_BASE}
           -- a janela do job só limita os pagos (baixado sem movimento); título aberto
           -- antigo continua pendência, por mais velho que seja
           AND (lower(COALESCE(situacao, '')) <> 'pago' OR {FILTRO_JANELA})"""


# Base de toda consulta. "Aberto" é tudo que não é `pago` (parcial incluído), como no job.
_BASE = f"""
WITH tit AS ({_titulos_de('receber', 'contas_receber')}
             UNION ALL {_titulos_de('pagar', 'contas_pagar')}),
     mov AS (SELECT t.transacao_id, t.data, e.banco, t.descricao, t.contraparte_nome,
                    t.valor_caixa
             {DE_ONDE_MOVIMENTOS}
              WHERE {MOVIMENTO_EXTERNO}),
     cas AS (SELECT transacao_id, lado, titulo_id, forca, criterio
               FROM operacao.conciliacao_casamentos)
"""

_T = """tit.id AS t_id, tit.lado AS t_lado, tit.nome::text AS t_nome,
        tit.documento::text AS t_documento, tit.numero::text AS t_numero,
        tit.vencimento AS t_vencimento, tit.valor AS t_valor, tit.situacao::text AS t_situacao"""
_T_NULO = """NULL::bigint AS t_id, NULL::text AS t_lado, NULL::text AS t_nome,
        NULL::text AS t_documento, NULL::text AS t_numero, NULL::date AS t_vencimento,
        NULL::numeric AS t_valor, NULL::text AS t_situacao"""
_M = """mov.transacao_id AS m_id, mov.data AS m_data, mov.banco::text AS m_banco,
        mov.descricao::text AS m_descricao, mov.contraparte_nome::text AS m_contraparte,
        mov.valor_caixa AS m_valor"""
_M_NULO = """NULL::text AS m_id, NULL::date AS m_data, NULL::text AS m_banco,
        NULL::text AS m_descricao, NULL::text AS m_contraparte, NULL::numeric AS m_valor"""
_SEM_CASAMENTO = "NULL::text AS forca, NULL::text AS criterio"
_SEM_CAS_DO_TITULO = "NOT EXISTS (SELECT 1 FROM cas WHERE cas.lado = tit.lado AND cas.titulo_id = tit.id)"
_SEM_CAS_DO_MOV = "NOT EXISTS (SELECT 1 FROM cas WHERE cas.transacao_id = mov.transacao_id)"


def _casado_aberto(lado: str) -> str:
    return f"""
        SELECT {_T}, {_M}, cas.forca, cas.criterio, NULL::boolean AS vencido, tit.valor AS ordem
          FROM tit
          JOIN cas ON cas.lado = tit.lado AND cas.titulo_id = tit.id
          -- LEFT: o movimento casado pode ter saído do universo depois da rodada (item
          -- removido, banco reconectado, reclassificado); o título segue casado e o
          -- item vem com `movimento: null` até o job rodar de novo.
          LEFT JOIN mov ON mov.transacao_id = cas.transacao_id
         WHERE tit.lado = '{lado}' AND NOT tit.pago"""


def _movimento_sem_titulo(sinal: str) -> str:
    return f"""
        SELECT {_T_NULO}, {_M}, {_SEM_CASAMENTO}, NULL::boolean AS vencido,
               abs(mov.valor_caixa) AS ordem
          FROM mov
         WHERE mov.valor_caixa {sinal} 0 AND {_SEM_CAS_DO_MOV}"""


# Nota sem título: o número da NF-e (ou o RPS da NFS-e) não aparece no `historico` de
# nenhum título a receber vivo ("Ref. a NF nº 000123"). `(\d+)` guloso equivale a
# "número seguido de não dígito ou fim": NF nº 1245 não cita a 124. Zeros à esquerda
# saem dos dois lados. Emissão a partir da janela da rodada.
_RPS = """regexp_replace(ltrim(s."número_do_rps"::text, '0'), '\\.0*$', '')"""
# Mesma conversão do macro `texto_para_numero` do dbt: os pontos só são milhar se há vírgula.
_VALOR_SERVICO = """CASE
            WHEN nullif(btrim(s."valor_dos_serviços"), '') IS NULL THEN 0
            WHEN btrim(s."valor_dos_serviços") LIKE '%,%'
                THEN replace(replace(btrim(s."valor_dos_serviços"), '.', ''), ',', '.')::numeric
            ELSE btrim(s."valor_dos_serviços")::numeric END"""
_NOTA_SEM_TITULO = f"""
        SELECT * FROM (
          WITH citadas AS (
            SELECT DISTINCT m[1] AS tipo, ltrim(m[2], '0') AS n
              FROM tiny.contas_receber r,
                   regexp_matches(r.historico, '(NF|RPS) nº (\\d+)', 'g') m
             WHERE r.excluida_na_origem_em IS NULL
               AND COALESCE(lower(r.situacao), '') <> 'cancelada'),
          nfe AS (
            SELECT DISTINCT ON (v.numero_nota) v.numero_nota, v.data_emissao,
                   v.valor_nota_cheio, c.nome, c.cpf_cnpj
              FROM silver.vendas v
              LEFT JOIN tiny.clientes c ON c.id = v.id_cliente
             WHERE v.data_emissao >= CAST(:inicio AS date)
               AND NOT EXISTS (SELECT 1 FROM citadas
                                WHERE tipo = 'NF' AND n = ltrim(v.numero_nota, '0'))
             ORDER BY v.numero_nota, v.data_emissao)
          SELECT NULL::bigint AS t_id, 'nfe'::text AS t_lado, nome::text AS t_nome,
                 cpf_cnpj::text AS t_documento, numero_nota::text AS t_numero,
                 data_emissao AS t_vencimento, valor_nota_cheio::numeric AS t_valor,
                 NULL::text AS t_situacao, {_M_NULO}, {_SEM_CASAMENTO},
                 NULL::boolean AS vencido, valor_nota_cheio::numeric AS ordem
            FROM nfe
          UNION ALL
          SELECT NULL::bigint, 'nfse', s."razão_social_do_tomador"::text,
                 s."cpf_cnpj_do_tomador"::text, {_RPS}, s."data_da_emissão_nfs_e_dsr_e",
                 {_VALOR_SERVICO}, NULL::text, {_M_NULO}, {_SEM_CASAMENTO},
                 NULL::boolean, {_VALOR_SERVICO}
            FROM tiny.servicos s
           WHERE NOT COALESCE(s.cancelada, false)
             AND s."data_da_emissão_nfs_e_dsr_e" >= CAST(:inicio AS date)
             AND NOT EXISTS (SELECT 1 FROM citadas WHERE tipo = 'RPS' AND n = {_RPS})
        ) notas"""

CONSULTAS = {
    "recebido_aberto": _casado_aberto("receber"),
    "pago_aberto": _casado_aberto("pagar"),
    "faturado_nao_recebido": f"""
        SELECT {_T}, {_M_NULO}, {_SEM_CASAMENTO}, tit.vencimento < :hoje AS vencido,
               tit.valor AS ordem
          FROM tit
         WHERE tit.lado = 'receber' AND NOT tit.pago AND {_SEM_CAS_DO_TITULO}""",
    "nota_sem_titulo": _NOTA_SEM_TITULO,
    "entrada_sem_titulo": _movimento_sem_titulo(">"),
    "saida_sem_titulo": _movimento_sem_titulo("<"),
    "baixado_sem_movimento": f"""
        SELECT {_T}, {_M_NULO}, {_SEM_CASAMENTO}, NULL::boolean AS vencido,
               tit.valor AS ordem
          FROM tit
         WHERE tit.pago AND {_SEM_CAS_DO_TITULO}""",
}


def _f(v):
    return None if v is None else float(v)


def _ultima_rodada(db):
    return db.execute(text(
        "SELECT iniciada_em, janela_inicio, qualidade FROM operacao.conciliacao_rodadas"
        " ORDER BY id DESC LIMIT 1")).mappings().first()


def _params(rodada) -> dict:
    return {"socios": documentos_socios(), "inicio": rodada["janela_inicio"],
            "folga": FOLGA_DIAS, "hoje": hoje_em_sao_paulo()}


def _contagem(db, sql: str, p: dict, onde: str = "TRUE") -> dict:
    l = db.execute(text(f"{_BASE} SELECT count(*) AS q, COALESCE(sum(ordem), 0) AS v"
                        f" FROM ({sql}) x WHERE {onde}"), p).mappings().one()
    return {"quantidade": l["q"], "valor": float(l["v"])}


@router.get("/resumo")
def resumo(db: Session = Depends(get_db)):
    rodada = _ultima_rodada(db)
    zero = {"quantidade": 0, "valor": 0.0}
    if rodada is None:
        return {"rodada": None,
                "pendencias": {t: dict(zero) for t in (*TIPOS, "faturado_nao_recebido_vencido")}}
    p = _params(rodada)
    pendencias = {t: _contagem(db, CONSULTAS[t], p) for t in TIPOS}
    # extra para o card separar vencido de a vencer
    pendencias["faturado_nao_recebido_vencido"] = _contagem(
        db, CONSULTAS["faturado_nao_recebido"], p, "x.vencido")
    return {"rodada": dict(rodada), "pendencias": pendencias}


def _item(l) -> dict:
    titulo = None
    if l["t_lado"] is not None:
        titulo = {"id": l["t_id"], "lado": l["t_lado"], "nome": l["t_nome"],
                  "documento": l["t_documento"], "numero": l["t_numero"],
                  "vencimento": l["t_vencimento"], "valor": _f(l["t_valor"]),
                  "situacao": l["t_situacao"]}
    movimento = None
    if l["m_id"] is not None:
        movimento = {"transacao_id": l["m_id"], "data": l["m_data"], "banco": l["m_banco"],
                     "descricao": l["m_descricao"], "contraparte": l["m_contraparte"],
                     "valor": _f(l["m_valor"])}
    return {"titulo": titulo, "movimento": movimento, "forca": l["forca"],
            "criterio": l["criterio"], "vencido": l["vencido"]}


@router.get("/pendencias")
def pendencias(
    tipo: Tipo,
    banco: Optional[str] = Query(None, max_length=60),
    de: Optional[date] = None,
    ate: Optional[date] = None,
    busca: Optional[str] = Query(None, max_length=120),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    vazio = {"itens": [], "total": 0, "pagina": pagina, "tamanho": TAMANHO}
    rodada = _ultima_rodada(db)
    if rodada is None:
        return vazio
    p = _params(rodada)
    filtros = ["TRUE"]
    if banco and tipo in COM_MOVIMENTO:
        filtros.append("x.m_banco = :banco"); p["banco"] = banco
    # pela data do movimento quando há movimento, senão pelo vencimento (emissão, na nota)
    if de:
        filtros.append("COALESCE(x.m_data, x.t_vencimento) >= :de"); p["de"] = de
    if ate:
        filtros.append("COALESCE(x.m_data, x.t_vencimento) <= :ate"); p["ate"] = ate
    if busca:
        filtros.append("(x.t_nome ILIKE :busca ESCAPE '\\' OR x.m_descricao ILIKE :busca ESCAPE '\\'"
                       " OR x.m_contraparte ILIKE :busca ESCAPE '\\')")
        # % e _ digitados são literais, não curingas
        literal = busca.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        p["busca"] = f"%{literal}%"
    onde = " AND ".join(filtros)
    total = _contagem(db, CONSULTAS[tipo], p, onde)["quantidade"]
    linhas = db.execute(text(
        f"{_BASE} SELECT * FROM ({CONSULTAS[tipo]}) x WHERE {onde}"
        " ORDER BY x.ordem DESC NULLS LAST, x.t_lado, x.t_numero, x.t_id, x.m_id"
        " LIMIT :lim OFFSET :off"),
        {**p, "lim": TAMANHO, "off": (pagina - 1) * TAMANHO}).mappings().all()
    return {**vazio, "itens": [_item(l) for l in linhas], "total": total}


@router.get("/socio")
def socio(de: Optional[date] = None, ate: Optional[date] = None, db: Session = Depends(get_db)):
    """Retiradas do sócio: saídas da classe `socio` nas contas BANK dos itens escolhidos."""
    filtros, p = ["t.classe = 'socio'", "t.valor_caixa < 0"], {}
    if de:
        filtros.append("t.data >= :de"); p["de"] = de
    if ate:
        filtros.append("t.data <= :ate"); p["ate"] = ate
    linhas = db.execute(text(f"""
        SELECT t.transacao_id, t.data, e.banco, t.descricao, t.contraparte_nome, t.valor_caixa
        {DE_ONDE_MOVIMENTOS}
         WHERE {' AND '.join(filtros)}
         ORDER BY t.data DESC, t.transacao_id DESC"""), p).mappings().all()
    itens = [{"transacao_id": l["transacao_id"], "data": l["data"], "banco": l["banco"],
              "descricao": l["descricao"], "contraparte": l["contraparte_nome"],
              "valor": _f(l["valor_caixa"])} for l in linhas]
    return {"total": -sum(i["valor"] for i in itens), "itens": itens}
