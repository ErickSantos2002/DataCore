"""Conciliação extrato x Tiny: resumo da última rodada, pendências e retiradas do sócio.

Lê `operacao.conciliacao_*` (gravadas pelo job `conciliar_bancos`), o extrato da Pluggy,
os títulos do Tiny e as notas (`gold.fato_vendas`, `tiny.servicos`).

Acesso (spec 2026-12-15-conciliacao-pagina-propria-design.md): resumo e pendências abrem
ao papel financeiro (`FINANCEIRO`), com corte para quem não é diretoria (ids 1, 3 e 4) —
sem a qualidade da rodada e sem os tipos de movimento sem título, que são extrato bruto
(aporte, retirada). Retiradas do sócio e a baixa no Tiny são só da diretoria; o histórico das baixas
(`/baixas`) abre ao financeiro, sem critério, transação e quem pediu. Cada rota
declara a sua regra (não há dependência no router): o sócio, por id, não pode depender
também de papel, senão a tabela do agente mentiria. Resumo, pendências, baixas, sócio e
qualidade (a série das rodadas, só diretoria) também estão em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE`.

O universo é o mesmo do job — movimentos e filtro de títulos vêm de
`app.core.conciliacao_sql`, que o job também usa — então o que aparece como "sem casamento" aqui é o que o
job viu e não casou. Exceção deliberada: título aberto entra sempre, por mais antigo; o
título `pago` só entra se liquidado a partir de 5 dias antes do primeiro lançamento do
extrato (`FOLGA_PAGO_DIAS`) — pago antes disso não tem como ter movimento no extrato.
Sem rodada, as pendências ficam vazias.

Entrada e saída sem título (spec 2026-12-16-entregas-5-10-11-design.md, entrega 5) usam a
régua da aba Caixa: `gold.banco_sem_tiny` (dbt), que tira só o casamento forte e olha 180
dias. O JOIN em `mov` mantém o universo da conciliação (itens escolhidos, movimento
externo). Linha com casamento provável no gold vem marcada (`forca = 'provavel'`, com o
título provável) e vai para o fim. O item traz o `palpite` do gold (natureza, categoria
sugerida, prioridade, recorrente e se está na lista "Lançar no Tiny" do Financeiro — a
condição é a de `app.core.lancar_no_tiny`). Sem o gold, os dois tipos vêm vazios. O
resumo da diretoria traz `gold_em` (último dbt) e o extra
`saida_sem_titulo_na_lista_do_financeiro`.
"""
import re
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.core import security as acesso
from app.api.endpoints.operacao import PedidoDeAtualizacao
from app.core import baixa_tiny, gold
from app.core.lancar_no_tiny import CONDICAO_DA_LISTA, parametros_da_lista
from app.core.nota_citada import CITADAS_SQL
from app.core.conciliacao_sql import (
    DE_ONDE_MOVIMENTOS, FILTRO_TITULOS_BASE, MOVIMENTO_EXTERNO, documentos_socios,
)
from app.models.database import SessionLocal
from app.services import pedidos_atualizacao
from app.services.pluggy_sincronizacao import hoje_em_sao_paulo

router = APIRouter(prefix="/financeiro/conciliacao", tags=["Financeiro — Conciliação"])

TAMANHO = 50
# "Baixado sem movimento": só pagos liquidados a partir de (janela - 5 dias). O job segue
# com a folga dele (FOLGA_DIAS) para casar; aqui é o que dá para cobrar do extrato.
FOLGA_PAGO_DIAS = 5

Tipo = Literal["recebido_aberto", "pago_aberto", "faturado_nao_recebido", "receber_em_aberto",
               "nota_sem_titulo",
               "entrada_sem_titulo", "saida_sem_titulo", "baixado_sem_movimento"]
TIPOS: tuple[str, ...] = Tipo.__args__
# Extrato bruto (inclui aporte e retirada): só a diretoria vê.
TIPOS_DA_DIRETORIA = frozenset({"entrada_sem_titulo", "saida_sem_titulo"})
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
               nro_documento AS numero, vencimento, liquidacao, valor, situacao,
               lower(COALESCE(situacao, '')) = 'pago' AS pago
          FROM tiny.{tabela}
         WHERE {FILTRO_TITULOS_BASE}
           -- título aberto antigo continua pendência, por mais velho que seja; o pago só
           -- conta se liquidado desde (janela - 5 dias); sem liquidação, vale o vencimento
           AND (lower(COALESCE(situacao, '')) <> 'pago'
                OR COALESCE(liquidacao, vencimento) >= CAST(:inicio AS date) - :folga_pago)"""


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


GOLD_SEM_TINY = "gold.banco_sem_tiny"


def _sem_titulo_do_gold(lado: str, tabela: str) -> str:
    """Movimento sem conta firme no Tiny, pela régua do gold. O título provável (se o
    gold achou um) vem nos campos `t_*`."""
    return f"""
        SELECT tp.id AS t_id, CASE WHEN tp.id IS NOT NULL THEN '{lado}' END AS t_lado,
               tp.cliente_nome::text AS t_nome, tp.cliente_cpf_cnpj::text AS t_documento,
               tp.nro_documento::text AS t_numero, tp.vencimento AS t_vencimento,
               tp.valor AS t_valor, tp.situacao::text AS t_situacao, {_M},
               CASE WHEN b.casamento_provavel_titulo_id IS NOT NULL THEN 'provavel' END AS forca,
               b.casamento_provavel_criterio::text AS criterio,
               NULL::boolean AS vencido, b.valor AS ordem,
               b.natureza::text AS b_natureza, b.categoria_sugerida::text AS b_categoria_sugerida,
               b.categoria_sugerida_peso AS b_categoria_sugerida_peso,
               b.prioridade::text AS b_prioridade, b.recorrente AS b_recorrente,
               COALESCE(b.lado = 'pagar' AND {CONDICAO_DA_LISTA}, false) AS b_na_lista
          FROM {GOLD_SEM_TINY} b
          JOIN mov ON mov.transacao_id = b.transacao_id
          LEFT JOIN tiny.{tabela} tp ON tp.id = b.casamento_provavel_titulo_id
         WHERE b.lado = '{lado}'
           -- O gold é montado depois da rodada: se ela já casou o movimento com força
           -- 'forte' e o gold ainda não viu, ele não pode aparecer como sem título (a
           -- própria página se contradiria: casado numa lista, sem título na outra).
           AND NOT EXISTS (SELECT 1 FROM cas
                            WHERE cas.transacao_id = b.transacao_id AND cas.forca = 'forte')"""


# Gold ausente: o Postgres recusa a consulta que cita tabela inexistente já no parse, então
# troca-se por uma vazia do mesmo formato.
_SEM_TITULO_VAZIO = f"""
        SELECT {_T_NULO}, {_M_NULO}, {_SEM_CASAMENTO}, NULL::boolean AS vencido,
               NULL::numeric AS ordem, NULL::text AS b_natureza,
               NULL::text AS b_categoria_sugerida, NULL::numeric AS b_categoria_sugerida_peso,
               NULL::text AS b_prioridade, NULL::boolean AS b_recorrente,
               NULL::boolean AS b_na_lista
         WHERE false"""


# Nota sem título: o número da NF-e (ou o RPS da NFS-e) não aparece no `historico` de
# nenhum título a receber vivo ("Ref. a NF nº 000123"). `(\d+)` guloso equivale a
# "número seguido de não dígito ou fim": NF nº 1245 não cita a 124. Zeros à esquerda
# saem dos dois lados. Emissão a partir da janela da rodada.
# NF-e: `gold.fato_vendas` (tabela, mesma régua de venda da `silver.vendas`, que é view
# e custa ~10 s). O grão é o item: a nota é a soma de `valor_nota_rateado` (somar o
# rateio devolve exatamente o valor da nota), e o cliente vem de `gold.dim_cliente`.
# NFS-e: cancelada pela seed (`silver.nfse_cancelada_curada`, notas antigas) ou pela
# bronze — seed primeiro, como no `stg_servicos` do dbt. Sem `número_do_rps` não há
# como achar o título: fica fora da lista e só é contada no resumo (`nfse_sem_rps`).
_RPS = """regexp_replace(ltrim(s."número_do_rps"::text, '0'), '\\.0*$', '')"""
# Mesma conversão do macro `texto_para_numero` do dbt: os pontos só são milhar se há vírgula.
_VALOR_SERVICO = """CASE
            WHEN nullif(btrim(s."valor_dos_serviços"), '') IS NULL THEN 0
            WHEN btrim(s."valor_dos_serviços") LIKE '%,%'
                THEN replace(replace(btrim(s."valor_dos_serviços"), '.', ''), ',', '.')::numeric
            ELSE btrim(s."valor_dos_serviços")::numeric END"""
_NFSE_VIVA_NA_JANELA = """NOT COALESCE(
                 (SELECT cc.cancelada FROM silver.nfse_cancelada_curada cc WHERE cc.id = s.id),
                 s.cancelada, false)
             AND s."data_da_emissão_nfs_e_dsr_e" >= CAST(:inicio AS date)"""
_NOTA_SEM_TITULO = f"""
        SELECT * FROM (
          WITH citadas AS ({CITADAS_SQL}),
          nfe AS (
            SELECT f.numero_nota, min(f.data_venda) AS data_emissao,
                   sum(f.valor_nota_rateado) AS valor, min(f.sk_cliente) AS sk_cliente
              FROM gold.fato_vendas f
             WHERE f.data_venda >= CAST(:inicio AS date)
               AND NOT EXISTS (SELECT 1 FROM citadas
                                WHERE tipo = 'NF' AND n = ltrim(f.numero_nota, '0'))
             GROUP BY f.numero_nota)
          SELECT NULL::bigint AS t_id, 'nfe'::text AS t_lado, d.nome::text AS t_nome,
                 d.documento::text AS t_documento, nfe.numero_nota::text AS t_numero,
                 nfe.data_emissao AS t_vencimento, nfe.valor::numeric AS t_valor,
                 NULL::text AS t_situacao, {_M_NULO}, {_SEM_CASAMENTO},
                 NULL::boolean AS vencido, nfe.valor::numeric AS ordem
            FROM nfe
            LEFT JOIN gold.dim_cliente d ON d.sk_cliente = nfe.sk_cliente
          UNION ALL
          SELECT NULL::bigint, 'nfse', s."razão_social_do_tomador"::text,
                 s."cpf_cnpj_do_tomador"::text, {_RPS}, s."data_da_emissão_nfs_e_dsr_e",
                 {_VALOR_SERVICO}, NULL::text, {_M_NULO}, {_SEM_CASAMENTO},
                 NULL::boolean, {_VALOR_SERVICO}
            FROM tiny.servicos s
           WHERE {_NFSE_VIVA_NA_JANELA}
             AND s."número_do_rps" IS NOT NULL
             AND NOT EXISTS (SELECT 1 FROM citadas WHERE tipo = 'RPS' AND n = {_RPS})
        ) notas"""

# NFS-e sem RPS (não dá para procurar o título): só informativo no resumo.
_NFSE_SEM_RPS = f"""
        SELECT {_VALOR_SERVICO} AS ordem
          FROM tiny.servicos s
         WHERE {_NFSE_VIVA_NA_JANELA} AND s."número_do_rps" IS NULL"""

_FATURADO_NAO_RECEBIDO = f"""
        SELECT {_T}, {_M_NULO}, {_SEM_CASAMENTO}, tit.vencimento < :hoje AS vencido,
               tit.valor AS ordem
          FROM tit
         WHERE tit.lado = 'receber' AND NOT tit.pago AND {_SEM_CAS_DO_TITULO}"""

CONSULTAS = {
    "recebido_aberto": _casado_aberto("receber"),
    "pago_aberto": _casado_aberto("pagar"),
    "faturado_nao_recebido": _FATURADO_NAO_RECEBIDO,
    # Pedido do Nicholson (10/12/2026): todo título a receber aberto no Tiny numa lista só
    # — o não achado no banco para cobrar, o achado (forte ou provável) para baixar.
    # São as duas listas acima juntas; a ordem é a de `pendencias`.
    "receber_em_aberto": f"""{_FATURADO_NAO_RECEBIDO}
        UNION ALL
        SELECT * FROM ({_casado_aberto("receber")}) achados""",
    "nota_sem_titulo": _NOTA_SEM_TITULO,
    "entrada_sem_titulo": _sem_titulo_do_gold("receber", "contas_receber"),
    "saida_sem_titulo": _sem_titulo_do_gold("pagar", "contas_pagar"),
    "baixado_sem_movimento": f"""
        SELECT {_T}, {_M_NULO}, {_SEM_CASAMENTO}, NULL::boolean AS vencido,
               tit.valor AS ordem, tit.liquidacao AS t_liquidacao
          FROM tit
         WHERE tit.pago AND {_SEM_CAS_DO_TITULO}""",
}


# Data que `de`/`ate` filtram: a do movimento quando há movimento, senão o vencimento
# (emissão, na nota); no baixado sem movimento, a liquidação.
DATA_DO_FILTRO = {"baixado_sem_movimento": "x.t_liquidacao"}
DATA_PADRAO = "COALESCE(x.m_data, x.t_vencimento)"


def _f(v):
    return None if v is None else float(v)


def _ultima_rodada(db):
    return db.execute(text(
        "SELECT iniciada_em, janela_inicio, qualidade FROM operacao.conciliacao_rodadas"
        " ORDER BY id DESC LIMIT 1")).mappings().first()


def _params(rodada) -> dict:
    return {"socios": documentos_socios(), "inicio": rodada["janela_inicio"],
            "folga_pago": FOLGA_PAGO_DIAS, "hoje": hoje_em_sao_paulo(), **parametros_da_lista()}


def _consultas(db) -> dict:
    """`CONSULTAS`, com os tipos do gold vazios se a tabela não existe (decidido a cada
    pedido: o dbt pode recriá-la)."""
    if gold.existe(db, GOLD_SEM_TINY):
        return CONSULTAS
    return {**CONSULTAS, **{t: _SEM_TITULO_VAZIO for t in TIPOS_DA_DIRETORIA}}


def _texto(sql: str):
    # a condição da lista do Financeiro usa `IN :naturezas_lista` (expanding)
    if ":naturezas_lista" in sql:
        return text(sql).bindparams(bindparam("naturezas_lista", expanding=True))
    return text(sql)


def _contagem(db, sql: str, p: dict, onde: str = "TRUE") -> dict:
    l = db.execute(_texto(f"{_BASE} SELECT count(*) AS q, COALESCE(sum(ordem), 0) AS v"
                          f" FROM ({sql}) x WHERE {onde}"), p).mappings().one()
    return {"quantidade": l["q"], "valor": float(l["v"])}


EXTRAS = ("faturado_nao_recebido_vencido", "nfse_sem_rps")
# Só a diretoria: quantas saídas sem título estão na lista "Lançar no Tiny" do Financeiro.
EXTRA_DA_LISTA = "saida_sem_titulo_na_lista_do_financeiro"


def _eh_diretoria(usuario) -> bool:
    return usuario.id in acesso.DIRETORIA_IDS


@router.get("/resumo")
def resumo(usuario=Depends(acesso.FINANCEIRO), db: Session = Depends(get_db)):
    """Fora da diretoria: `rodada` só com `iniciada_em`, sem os tipos da diretoria, sem o
    extra da lista do Financeiro e sem `gold_em`."""
    diretoria = _eh_diretoria(usuario)
    tipos = [t for t in TIPOS if diretoria or t not in TIPOS_DA_DIRETORIA]
    extras = (*EXTRAS, EXTRA_DA_LISTA) if diretoria else EXTRAS
    rodada = _ultima_rodada(db)
    zero = {"quantidade": 0, "valor": 0.0}
    bancos = [l[0] for l in db.execute(text(
        "SELECT DISTINCT banco FROM operacao.itens_escolhidos ORDER BY banco"))]
    # o gold é montado 3× ao dia: o movimento mais novo que o último build só entra no seguinte
    do_gold = {"gold_em": gold.dbt_em(db)} if diretoria else {}
    if rodada is None:
        return {"rodada": None, "bancos": bancos, **do_gold,
                "pendencias": {t: dict(zero) for t in (*tipos, *extras)}}
    p = _params(rodada)
    consultas = _consultas(db)
    pendencias = {t: _contagem(db, consultas[t], p) for t in tipos}
    # extra para o card separar vencido de a vencer
    pendencias["faturado_nao_recebido_vencido"] = _contagem(
        db, consultas["faturado_nao_recebido"], p, "x.vencido")
    # informativo: NFS-e sem RPS, fora da lista de nota sem título
    pendencias["nfse_sem_rps"] = _contagem(db, _NFSE_SEM_RPS, p)
    if diretoria:
        pendencias[EXTRA_DA_LISTA] = _contagem(db, consultas["saida_sem_titulo"], p, "x.b_na_lista")
    rodada = dict(rodada) if diretoria else {"iniciada_em": rodada["iniciada_em"]}
    return {"rodada": rodada, "bancos": bancos, **do_gold, "pendencias": pendencias}


def _item(l) -> dict:
    titulo = None
    if l["t_lado"] is not None:
        titulo = {"id": l["t_id"], "lado": l["t_lado"], "nome": l["t_nome"],
                  "documento": l["t_documento"], "numero": l["t_numero"],
                  "vencimento": l["t_vencimento"], "valor": _f(l["t_valor"]),
                  "situacao": l["t_situacao"],
                  # só o baixado sem movimento traz a liquidação (é por ela que filtra)
                  "liquidacao": l.get("t_liquidacao")}
    movimento = None
    if l["m_id"] is not None:
        movimento = {"transacao_id": l["m_id"], "data": l["m_data"], "banco": l["m_banco"],
                     "descricao": l["m_descricao"], "contraparte": l["m_contraparte"],
                     "valor": _f(l["m_valor"])}
    palpite = None
    if "b_natureza" in l:  # só os tipos sem título, que leem o gold
        palpite = {"natureza": l["b_natureza"], "categoria_sugerida": l["b_categoria_sugerida"],
                   "categoria_sugerida_peso": _f(l["b_categoria_sugerida_peso"]),
                   "prioridade": l["b_prioridade"], "recorrente": bool(l["b_recorrente"]),
                   "na_lista_do_financeiro": bool(l["b_na_lista"])}
    return {"titulo": titulo, "movimento": movimento, "forca": l["forca"],
            "criterio": l["criterio"], "vencido": l["vencido"], "palpite": palpite}


@router.get("/pendencias")
def pendencias(
    tipo: Tipo,
    banco: Optional[str] = Query(None, max_length=60),
    de: Optional[date] = None,
    ate: Optional[date] = None,
    busca: Optional[str] = Query(None, max_length=120),
    pagina: int = Query(1, ge=1),
    usuario=Depends(acesso.FINANCEIRO),
    db: Session = Depends(get_db),
):
    if tipo in TIPOS_DA_DIRETORIA and not _eh_diretoria(usuario):
        raise HTTPException(status_code=403, detail="Acesso restrito.")
    vazio = {"itens": [], "total": 0, "pagina": pagina, "tamanho": TAMANHO}
    rodada = _ultima_rodada(db)
    if rodada is None:
        return vazio
    p = _params(rodada)
    filtros = ["TRUE"]
    if banco and tipo in COM_MOVIMENTO:
        filtros.append("x.m_banco = :banco"); p["banco"] = banco
    data = DATA_DO_FILTRO.get(tipo, DATA_PADRAO)
    if de:
        filtros.append(f"{data} >= :de"); p["de"] = de
    if ate:
        filtros.append(f"{data} <= :ate"); p["ate"] = ate
    if busca:
        campos = ("x.t_nome", "x.t_documento", "x.t_numero", "x.m_descricao", "x.m_contraparte")
        condicoes = [f"{c} ILIKE :busca ESCAPE '\\'" for c in campos]
        # % e _ digitados são literais, não curingas
        literal = busca.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        p["busca"] = f"%{literal}%"
        digitos = re.sub(r"\D", "", busca)
        if len(digitos) >= 5 and re.fullmatch(r"[\d./\-\s]+", busca):
            # documento digitado sem máscara acha o gravado com máscara (e vice-versa)
            condicoes.append("regexp_replace(COALESCE(x.t_documento, ''), '\\D', '', 'g') LIKE :digitos")
            p["digitos"] = f"%{digitos}%"
        filtros.append("(" + " OR ".join(condicoes) + ")")
    onde = " AND ".join(filtros)
    sql = _consultas(db)[tipo]
    total = _contagem(db, sql, p, onde)["quantidade"]
    linhas = db.execute(_texto(
        f"{_BASE} SELECT * FROM ({sql}) x WHERE {onde}"
        # o provável (bateu, falta conferir) vai para o fim; cada grupo do maior valor ao menor
        # (spec 2026-12-10-possivel-pagamento-em-cor-design.md). Só os casados têm forca:
        # o NULL (não achado no banco) vem antes do forte, o que põe o que cobrar em cima
        # no a receber em aberto.
        " ORDER BY x.forca = 'provavel' NULLS FIRST, x.ordem DESC NULLS LAST,"
        " x.t_lado, x.t_numero, x.t_id, x.m_id"
        " LIMIT :lim OFFSET :off"),
        {**p, "lim": TAMANHO, "off": (pagina - 1) * TAMANHO}).mappings().all()
    return {**vazio, "itens": [_item(l) for l in linhas], "total": total}


@router.get("/socio", dependencies=[Depends(acesso.DIRETORIA)])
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


# --- Confiabilidade da conciliação e da baixa (diretoria) ---------------------------
# Entrega 7 do plano de 15/12/2026: a qualidade de cada rodada (o `qualidade` que o job
# grava) e o resultado das tentativas de baixa por semana de São Paulo. É o registro que
# um dia pode justificar a baixa sem botão — por isso fica com a diretoria.

class LadoDaRodada(BaseModel):
    casados: int
    movimentos: int
    valor: float
    valor_casado: float


class QualidadeDaRodada(BaseModel):
    iniciada_em: datetime
    receber: Optional[LadoDaRodada] = None
    pagar: Optional[LadoDaRodada] = None


class BaixasDaSemana(BaseModel):
    semana: date  # segunda-feira, no calendário de São Paulo
    baixado: int = 0
    ja_pago_no_tiny: int = 0
    divergente: int = 0
    erro: int = 0


class QualidadeAoLongoDoTempo(BaseModel):
    rodadas: list[QualidadeDaRodada]
    baixas: list[BaixasDaSemana]


def _lado_da_rodada(qualidade: Optional[dict], lado: str) -> Optional[LadoDaRodada]:
    q = (qualidade or {}).get(lado)
    if not isinstance(q, dict):
        return None
    try:
        return LadoDaRodada(casados=q["casados"], movimentos=q["movimentos"],
                            valor=q["valor"], valor_casado=q["valor_casado"])
    except (KeyError, TypeError, ValueError):
        return None


@router.get("/qualidade", response_model=QualidadeAoLongoDoTempo,
            dependencies=[Depends(acesso.DIRETORIA)])
def qualidade(semanas: int = Query(12, ge=1, le=52), db: Session = Depends(get_db)):
    """A série das últimas `semanas`: uma linha por rodada e uma por semana com baixa."""
    p = {"semanas": semanas}
    rodadas = [
        QualidadeDaRodada(iniciada_em=l["iniciada_em"],
                          receber=_lado_da_rodada(l["qualidade"], "receber"),
                          pagar=_lado_da_rodada(l["qualidade"], "pagar"))
        for l in db.execute(text(
            "SELECT iniciada_em, qualidade FROM operacao.conciliacao_rodadas"
            " WHERE iniciada_em >= now() - make_interval(weeks => CAST(:semanas AS int))"
            " ORDER BY iniciada_em"), p).mappings()]
    baixas: dict[date, BaixasDaSemana] = {}
    for l in db.execute(text("""
        SELECT CAST(date_trunc('week', criado_em AT TIME ZONE 'America/Sao_Paulo') AS date) AS semana,
               resultado, count(*) AS n
          FROM operacao.baixas_tiny
         WHERE criado_em >= now() - make_interval(weeks => CAST(:semanas AS int))
         GROUP BY 1, 2 ORDER BY 1"""), p).mappings():
        semana = baixas.setdefault(l["semana"], BaixasDaSemana(semana=l["semana"]))
        if l["resultado"] in BaixasDaSemana.model_fields:
            setattr(semana, l["resultado"], l["n"])
    return QualidadeAoLongoDoTempo(rodadas=rodadas, baixas=list(baixas.values()))


# --- Histórico da baixa automática ------------------------------------------------
# Leitura de `operacao.baixas_tiny` (spec 2026-12-15-plano-sistema-open-finance.md,
# Entrega 2). O financeiro vê o que precisa para resolver no Tiny; critério, transação
# e quem pediu ficam com a diretoria, como no resumo.

ResultadoDaBaixa = Literal["baixado", "ja_pago_no_tiny", "divergente", "erro", "a_resolver"]
CAMPOS_DA_DIRETORIA_NA_BAIXA = ("criterio", "transacao_id", "pedido_por")
# Dia da tentativa em São Paulo: é por ele que o período filtra. `data_baixa` é a data do
# movimento no banco (o pagamento), que o job manda ao Tiny como data da baixa.
_DIA_DA_TENTATIVA = "(b.criado_em AT TIME ZONE 'America/Sao_Paulo')::date"
# O que pede ação manual no Tiny é decidido por título, não por tentativa: a tabela tem
# uma linha por tentativa, e o título pode ter dado erro e sido baixado depois.
#  - só `erro` pede ação: é o "não sei o que aconteceu" do job (Tiny recusou, releitura
#    falhou, resposta perdida duas vezes — "conferir no Tiny"). `divergente` não: é a
#    revalidação do job funcionando (pago à mão, valor editado, deixou de ser elegível,
#    conta sem nome do Tiny), e o próprio job diz que não pede ação de ninguém
#    (`app/jobs/baixar_receber.py`, fim do `main`). `ja_pago_no_tiny`: alguém já baixou.
#  - só a tentativa mais recente do título conta, e só se nenhuma tentativa dele terminou
#    em `baixado` ou `ja_pago_no_tiny`. As antigas seguem no histórico, sem destaque.
_PRECISA_ACAO = """(b.resultado = 'erro'
        AND NOT EXISTS (SELECT 1 FROM operacao.baixas_tiny o
                         WHERE o.titulo_id = b.titulo_id
                           AND (o.criado_em, o.id) > (b.criado_em, b.id))
        AND NOT EXISTS (SELECT 1 FROM operacao.baixas_tiny o
                         WHERE o.titulo_id = b.titulo_id
                           AND o.resultado IN ('baixado', 'ja_pago_no_tiny')))"""


@router.get("/baixas")
def baixas(
    de: Optional[date] = None,
    ate: Optional[date] = None,
    resultado: Optional[ResultadoDaBaixa] = None,
    pagina: int = Query(1, ge=1),
    usuario=Depends(acesso.FINANCEIRO),
    db: Session = Depends(get_db),
):
    """Tentativas de baixa no Tiny: as que pedem ação manual (`precisa_acao`, ver
    `_PRECISA_ACAO`) em cima, depois da tentativa mais recente para a mais antiga. `de` e
    `ate` filtram o dia da tentativa (São Paulo). `a_resolver` conta os **títulos** que
    pedem ação no período, ignorando o filtro de resultado."""
    periodo, p = ["TRUE"], {}
    if de:
        periodo.append(f"{_DIA_DA_TENTATIVA} >= :de"); p["de"] = de
    if ate:
        periodo.append(f"{_DIA_DA_TENTATIVA} <= :ate"); p["ate"] = ate
    filtros = list(periodo)
    if resultado == "a_resolver":
        filtros.append(_PRECISA_ACAO)
    elif resultado:
        filtros.append("b.resultado = :resultado"); p["resultado"] = resultado
    onde, onde_periodo = " AND ".join(filtros), " AND ".join(periodo)
    contagem = db.execute(text(f"""
        SELECT count(*) FILTER (WHERE {onde}) AS total,
               count(DISTINCT b.titulo_id) FILTER (WHERE {onde_periodo} AND {_PRECISA_ACAO})
                   AS a_resolver
          FROM operacao.baixas_tiny b"""), p).mappings().one()
    linhas = db.execute(text(f"""
        SELECT b.id, b.titulo_id, c.cliente_nome AS cliente, c.nro_documento AS numero,
               b.valor, b.data_baixa, b.criado_em AS tentado_em, b.conta_destino,
               b.resultado, b.detalhe, b.criterio, b.transacao_id, b.pedido_por,
               {_PRECISA_ACAO} AS precisa_acao
          FROM operacao.baixas_tiny b
          LEFT JOIN tiny.contas_receber c ON c.id = b.titulo_id
         WHERE {onde}
         ORDER BY precisa_acao DESC, b.criado_em DESC, b.id DESC
         LIMIT :lim OFFSET :off"""),
        {**p, "lim": TAMANHO, "off": (pagina - 1) * TAMANHO}).mappings().all()
    diretoria = _eh_diretoria(usuario)
    itens = []
    for l in linhas:
        item = {**l, "valor": _f(l["valor"])}
        if not diretoria:
            for campo in CAMPOS_DA_DIRETORIA_NA_BAIXA:
                del item[campo]
        itens.append(item)
    return {"itens": itens, "total": contagem["total"], "a_resolver": contagem["a_resolver"],
            "pagina": pagina, "tamanho": TAMANHO}


# --- Baixa automática no Tiny -------------------------------------------------------
# Prévia, pedido na fila e acompanhamento. Quem baixa é o job da VPS; aqui só se lê e se
# grava o pedido. Fora de ROTAS_DO_AGENTE de propósito: o agente não manda baixar título.

class ItemDaBaixa(BaseModel):
    titulo_id: int
    nome: Optional[str] = None
    documento: Optional[str] = None
    numero: Optional[str] = None
    vencimento: Optional[date] = None
    valor: float
    data_movimento: date
    banco: str
    criterio: str
    conta_destino: Optional[str] = None


class PreviaDaBaixa(BaseModel):
    itens: list[ItemDaBaixa]
    total: dict
    sem_conta: list[ItemDaBaixa]


class PedidoDaBaixa(PedidoDeAtualizacao):
    parametros: Optional[dict] = None


class PedidoDeBaixa(BaseModel):
    # Cada título custa ~2 chamadas ao Tiny de ~3,3 s: 150 títulos ≈ 17 min, folga sob o
    # ABANDONO de 1 h da fila. Com 500 (~55 min+) a tela daria como abandonado um pedido vivo.
    titulos: list[int] = Field(min_length=1, max_length=150)

    @field_validator("titulos")
    @classmethod
    def _sem_repetidos(cls, v):
        if len(set(v)) != len(v):
            raise ValueError("ids repetidos")
        return v


class ProblemaDaBaixa(BaseModel):
    titulo_id: int
    nome: Optional[str] = None
    numero: Optional[str] = None
    valor: float
    resultado: str
    detalhe: Optional[str] = None


class AcompanhamentoDaBaixa(BaseModel):
    pedido: PedidoDaBaixa
    resumo: Optional[dict] = None
    problemas: list[ProblemaDaBaixa]


def _item_da_baixa(e) -> ItemDaBaixa:
    return ItemDaBaixa(**{c: getattr(e, c) for c in ItemDaBaixa.model_fields}
                       | {"valor": float(e.valor)})


@router.get("/baixar-no-tiny", response_model=PreviaDaBaixa,
            dependencies=[Depends(acesso.DIRETORIA)])
def previa_da_baixa(db: Session = Depends(get_db)):
    """Títulos a receber que podem ser baixados no Tiny agora; `sem_conta` são os que só
    faltam a conta do Tiny no mapa."""
    todos = [_item_da_baixa(e) for e in baixa_tiny.elegiveis(db)]
    itens = [i for i in todos if i.conta_destino]
    return PreviaDaBaixa(
        itens=itens,
        total={"quantidade": len(itens), "valor": round(sum(i.valor for i in itens), 2)},
        sem_conta=[i for i in todos if not i.conta_destino])


@router.post("/baixar-no-tiny", response_model=PedidoDaBaixa, status_code=202)
def pedir_baixa(corpo: PedidoDeBaixa, usuario=Depends(acesso.DIRETORIA),
                db: Session = Depends(get_db)):
    """Põe na fila a baixa dos títulos escolhidos. Id que não está mais na prévia → 409
    (a lista mudou desde que a tela abriu); pedido aberto → 409 com ele no corpo."""
    atuais = {e.titulo_id for e in baixa_tiny.elegiveis(db) if e.conta_destino}
    fora = [i for i in corpo.titulos if i not in atuais]
    if fora:
        raise HTTPException(status_code=409, detail={
            "mensagem": "Alguns títulos não estão mais elegíveis para baixa.", "fora": fora})
    try:
        pedido = pedidos_atualizacao.pedir(db, usuario.username, tipo="baixar_receber",
                                           parametros={"titulos": corpo.titulos})
    except pedidos_atualizacao.PedidoEmAndamento as aberto:
        raise HTTPException(status_code=409, detail={
            "mensagem": "Já existe uma baixa em andamento.",
            "pedido": PedidoDaBaixa(**aberto.pedido).model_dump(mode="json")
            if aberto.pedido else None,
        })
    return pedido


@router.get("/baixar-no-tiny/pedido", response_model=Optional[AcompanhamentoDaBaixa],
            dependencies=[Depends(acesso.DIRETORIA)])
def acompanhar_baixa(db: Session = Depends(get_db)):
    """O pedido de baixa mais recente, com o resumo por resultado e as linhas que não
    foram `baixado`; `null` se nunca houve pedido."""
    pedido = pedidos_atualizacao.ultimo(db, tipo="baixar_receber")
    if pedido is None:
        return None
    linhas = db.execute(text("""
        SELECT b.titulo_id, c.cliente_nome AS nome, c.nro_documento AS numero,
               b.valor, b.resultado, b.detalhe
          FROM operacao.baixas_tiny b
          LEFT JOIN tiny.contas_receber c ON c.id = b.titulo_id
         WHERE b.pedido_id = :p ORDER BY b.id"""), {"p": pedido["id"]}).mappings().all()
    resumo = None
    if linhas:
        resumo = {k: 0 for k in ("baixado", "ja_pago_no_tiny", "divergente", "erro")}
        for l in linhas:
            resumo[l["resultado"]] += 1
    return AcompanhamentoDaBaixa(
        pedido=PedidoDaBaixa(**pedido), resumo=resumo,
        problemas=[ProblemaDaBaixa(**{**l, "valor": float(l["valor"])})
                   for l in linhas if l["resultado"] != "baixado"])
