"""Conciliação diária: extrato bancário (Pluggy) x contas a receber e a pagar do Tiny.

    python -m app.jobs.conciliar_bancos

Carrega as movimentações externas das contas BANK dos itens escolhidos, os títulos do
Tiny a partir de 60 dias antes do primeiro lançamento, roda a regra pura
(`app.core.conciliacao`) e regrava `operacao.conciliacao_casamentos` numa transação só.
Cada execução deixa uma linha em `conciliacao_rodadas` com a qualidade do casamento.
Código de saída 1 se falhou.
"""

from __future__ import annotations

import json
import logging
import sys
from collections import defaultdict

from sqlalchemy import text

from app.core import bancos
from app.core.conciliacao import Movimento, Titulo, centavos, conciliar
from app.core.conciliacao_sql import (
    DE_ONDE_MOVIMENTOS, FILTRO_JANELA, FILTRO_TITULOS_BASE, FOLGA_DIAS, MOVIMENTO_EXTERNO,
    NATUREZA_DO_MOVIMENTO, documentos_socios,
)
from app.models.database import SessionLocal
from app.services.execucao import registrar_execucao

logger = logging.getLogger("conciliar_bancos")

# Chave da trava (pg_advisory_xact_lock): duas rodadas simultâneas (timer + botão) não
# regravam os casamentos ao mesmo tempo; a segunda espera a primeira terminar.
TRAVA = 20261207

_MOVIMENTOS = f"""
    SELECT t.transacao_id, t.data, t.valor_caixa, t.contraparte_documento, nat.natureza
    {DE_ONDE_MOVIMENTOS}
    {NATUREZA_DO_MOVIMENTO}
     WHERE {MOVIMENTO_EXTERNO}
     ORDER BY t.transacao_id
"""

_TITULOS = """
    SELECT id, :lado AS lado, cliente_cpf_cnpj AS documento, valor, situacao,
           {emissao} AS emissao, vencimento, liquidacao, categoria
      FROM tiny.{tabela}
     WHERE """ + FILTRO_TITULOS_BASE + " AND " + FILTRO_JANELA + """
     ORDER BY id
"""


def _movimentos(db) -> list[Movimento]:
    movimentos = []
    for l in db.execute(text(_MOVIMENTOS)).mappings():
        entrada = l["valor_caixa"] > 0
        movimentos.append(Movimento(
            id=l["transacao_id"], data=l["data"], centavos=abs(centavos(l["valor_caixa"])),
            documento=bancos.so_digitos(l["contraparte_documento"]) or None,
            lado="receber" if entrada else "pagar", natureza=l["natureza"]))
    return movimentos


def _titulos(db, inicio) -> list[Titulo]:
    socios = documentos_socios()
    titulos = []
    for lado, tabela, emissao in (("receber", "contas_receber", "data"),
                                  ("pagar", "contas_pagar", "data_emissao")):
        sql = text(_TITULOS.format(tabela=tabela, emissao=emissao))
        for l in db.execute(sql, {"lado": lado, "socios": socios, "inicio": inicio,
                                  "folga": FOLGA_DIAS}).mappings():
            titulos.append(Titulo(
                id=l["id"], lado=lado, documento=bancos.so_digitos(l["documento"]) or None,
                centavos=centavos(l["valor"]),
                situacao="pago" if (l["situacao"] or "").lower() == "pago" else "aberto",
                emissao=l["emissao"], vencimento=l["vencimento"], liquidacao=l["liquidacao"],
                categoria=l["categoria"]))
    return titulos


def _qualidade(movimentos: list[Movimento], casamentos) -> dict:
    por_id = {m.id: m for m in movimentos}
    resultado = {}
    for lado in ("receber", "pagar"):
        dos_movimentos = [m for m in movimentos if m.lado == lado]
        casados: set[str] = set()
        por_criterio: dict[str, set[str]] = defaultdict(set)
        for c in casamentos:
            if c.lado == lado:
                casados.add(c.transacao_id)
                por_criterio[c.criterio].add(c.transacao_id)
        resultado[lado] = {
            "movimentos": len(dos_movimentos),
            "valor": sum(m.centavos for m in dos_movimentos) / 100,
            "casados": len(casados),
            "valor_casado": sum(por_id[i].centavos for i in casados) / 100,
            "por_criterio": {
                crit: {"qtd": len(ids), "valor": sum(por_id[i].centavos for i in ids) / 100}
                for crit, ids in sorted(por_criterio.items())},
        }
    return resultado


def conciliar_agora(db) -> int:
    """Carrega, casa e grava numa transação só. Devolve o id da rodada."""
    # primeira coisa da transação: a trava vale até o commit/rollback
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": TRAVA})
    movimentos = _movimentos(db)
    inicio = min((m.data for m in movimentos), default=None)
    titulos = _titulos(db, inicio) if inicio else []
    casamentos = conciliar(movimentos, titulos) if movimentos else []
    por_id = {m.id: m for m in movimentos}
    por_titulo = {(t.lado, t.id): t for t in titulos}
    try:
        db.execute(text("DELETE FROM operacao.conciliacao_casamentos"))
        rodada = db.execute(text(
            "INSERT INTO operacao.conciliacao_rodadas (janela_inicio, qualidade)"
            " VALUES (:j, CAST(:q AS jsonb)) RETURNING id"),
            {"j": inicio, "q": json.dumps(_qualidade(movimentos, casamentos))}).scalar_one()
        for c in casamentos:
            db.execute(text(
                "INSERT INTO operacao.conciliacao_casamentos (rodada_id, transacao_id, lado,"
                " titulo_id, forca, criterio, grupo, valor_movimento, valor_titulo)"
                " VALUES (:r, :t, :l, :ti, :f, :c, :g, :vm, :vt)"),
                {"r": rodada, "t": c.transacao_id, "l": c.lado, "ti": c.titulo_id,
                 "f": c.forca, "c": c.criterio, "g": c.grupo,
                 "vm": por_id[c.transacao_id].centavos / 100,
                 "vt": por_titulo[(c.lado, c.titulo_id)].centavos / 100})
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info("rodada %d: %d movimento(s), %d casamento(s)", rodada, len(movimentos), len(casamentos))
    return rodada


def _sincronizar_cobranca(registro) -> dict:
    """Acerta os ciclos da Inadimplência com a rodada nova: quem pagou no banco fecha no
    mesmo dia, sem esperar a próxima carga de contas. Falha aqui NÃO derruba a rodada (já
    gravada); fica no detalhe da execução, como no `extrair_contas`."""
    try:
        # importado aqui dentro: erro de import da cobrança nunca derruba a conciliação
        from app.core.inadimplencia import hoje_na_empresa
        from app.services import cobranca

        with SessionLocal() as db:
            try:
                mudancas = cobranca.sincronizar(db, hoje_na_empresa())
                db.commit()
            except Exception:
                db.rollback()
                raise
        return {f"cobrança: {acao}": n for acao, n in mudancas.items()}
    except Exception as erro:                                  # noqa: BLE001
        logger.exception("sincronização da cobrança falhou")
        registro.detalhe = f"Sincronização da cobrança falhou: {erro}"
        return {"cobrança: falhou": 1}


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s",
                        datefmt="%H:%M:%S", stream=sys.stdout)
    with registrar_execucao("conciliar_bancos", " ".join(argv if argv is not None else sys.argv[1:])) as registro:
        try:
            with SessionLocal() as db:
                rodada = conciliar_agora(db)
            registro.contagens = {"rodada": rodada, **_sincronizar_cobranca(registro)}
            return 0
        except Exception as erro:                              # noqa: BLE001
            logger.error("conciliação falhou: %s", erro)
            registro.falhou = True
            registro.erros = 1
            return 1


if __name__ == "__main__":
    sys.exit(main())
