"""Base bancária (Open Finance): posição por banco, saldo diário e extrato unificado.

Lê as tabelas `operacao.pluggy_*`. Acesso: diretoria (ids 1, 3 e 4); as três rotas
também estão em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` (o Midas lê).

Por banco vale um item só: o não removido com `atualizado_na_pluggy` mais recente
(banco reconectado não conta duas vezes). Só Santander e Itaú têm regra de saldo
disponível (`core/bancos.py`); os demais conectados ficam fora dos totais.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import bancos as regra
from app.core import security as acesso
from app.models.database import SessionLocal

router = APIRouter(prefix="/financeiro/bancos", tags=["Financeiro — Bancos"],
                   dependencies=[Depends(acesso.DIRETORIA)])

DESCONHECIDO = "Banco desconhecido"
POR_PAGINA = 50
HORAS_PARA_DESATUALIZAR = 36

# Um item por banco: o mais recente entre os não removidos e com pelo menos uma conta
# (item sem conta, p.ex. com erro de login, não substitui o que tem dados).
_ITENS_ESCOLHIDOS = f"""
    SELECT DISTINCT ON (COALESCE(banco, '{DESCONHECIDO}'))
           item_id, COALESCE(banco, '{DESCONHECIDO}') AS banco, status, erro,
           atualizado_na_pluggy, consentimento_expira
      FROM operacao.pluggy_itens
     WHERE removido_em IS NULL
       AND EXISTS (SELECT 1 FROM operacao.pluggy_contas pc WHERE pc.item_id = pluggy_itens.item_id)
     ORDER BY COALESCE(banco, '{DESCONHECIDO}'), atualizado_na_pluggy DESC NULLS LAST, criado_em DESC
"""


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _f(v):
    return None if v is None else float(v)


def _soma_ou_none(contas, campo):
    """Soma dos não nulos; None só se nenhuma conta tem o campo (um 0 real continua 0)."""
    valores = [float(c[campo]) for c in contas if c[campo] is not None]
    return sum(valores) if valores else None


@router.get("")
def posicao(db: Session = Depends(get_db)):
    itens = db.execute(text(_ITENS_ESCOLHIDOS)).mappings().all()
    ids = [i["item_id"] for i in itens]
    chave_do_item = {i["item_id"]: i["banco"] for i in itens}

    contas = db.execute(text(f"""
        SELECT c.item_id, c.tipo, c.saldo, c.aplicacao_automatica, c.cheque_especial_limite,
               c.cheque_especial_usado, c.cartao_limite
          FROM operacao.pluggy_contas c
          JOIN operacao.pluggy_itens i ON i.item_id = c.item_id
         WHERE c.item_id = ANY(:ids)"""), {"ids": ids}).mappings().all()
    invest = db.execute(text("""
        SELECT item_id, tipo, subtipo, nome, emissor, saldo, taxa, vencimento
          FROM operacao.pluggy_investimentos
         WHERE item_id = ANY(:ids) AND saldo > 0 ORDER BY saldo DESC"""), {"ids": ids}).mappings().all()
    empr = db.execute(text("""
        SELECT item_id, produto, valor_contratado, saldo_devedor, parcelas_total, parcelas_pagas,
               vencimento_final
          FROM operacao.pluggy_emprestimos WHERE item_id = ANY(:ids)
         ORDER BY saldo_devedor DESC NULLS LAST"""), {"ids": ids}).mappings().all()

    por_item = {i["banco"]: i for i in itens}
    nomes = list(regra.BANCOS_ESPERADOS) + sorted(b for b in por_item if b not in regra.BANCOS_ESPERADOS)
    agora = datetime.now(timezone.utc)
    saida = []
    for nome in nomes:
        item = por_item.get(nome)
        if item is None:
            saida.append({
                "banco": nome, "conectado": False, "status": None, "erro": None,
                "atualizado_na_pluggy": None, "desatualizado": False,
                "consentimento_expira": None,
                "regra_confirmada": regra.tem_regra_de_saldo(nome), "conta_corrente": None,
                "aplicacao_automatica": None, "aplicacao_entra_no_disponivel": False,
                "disponivel": None, "investido": None,
                "cheque_especial_limite": None, "cheque_especial_usado": None,
                "cartao_fatura": None, "cartao_limite": None, "total": None})
            continue
        bank = [c for c in contas if c["item_id"] == item["item_id"] and c["tipo"] == "BANK"]
        card = [c for c in contas if c["item_id"] == item["item_id"] and c["tipo"] == "CREDIT"]
        corrente = sum(float(c["saldo"] or 0) for c in bank)
        aplic = sum(float(c["aplicacao_automatica"] or 0) for c in bank)
        # sem conta corrente, ou com saldo não lido, o disponível é desconhecido (não 0)
        leu_saldo = bool(bank) and all(c["saldo"] is not None for c in bank)
        disp = regra.disponivel(nome, corrente, aplic) if leu_saldo else None
        investido = sum(float(i["saldo"] or 0) for i in invest if i["item_id"] == item["item_id"])
        fatura = sum(float(c["saldo"] or 0) for c in card) if card else None
        atualizado = item["atualizado_na_pluggy"]
        desatualizado = (item["status"] != "UPDATED" or atualizado is None
                         or atualizado < agora - timedelta(hours=HORAS_PARA_DESATUALIZAR))
        com_regra = regra.tem_regra_de_saldo(nome)
        saida.append({
            "banco": nome, "conectado": True, "status": item["status"], "erro": item["erro"],
            "atualizado_na_pluggy": atualizado, "desatualizado": desatualizado,
            "consentimento_expira": item["consentimento_expira"],
            "regra_confirmada": com_regra,
            "conta_corrente": corrente, "aplicacao_automatica": aplic,
            "aplicacao_entra_no_disponivel": regra.soma_aplicacao_automatica(nome),
            "disponivel": disp,
            "investido": investido,
            "cheque_especial_limite": _soma_ou_none(bank, "cheque_especial_limite"),
            "cheque_especial_usado": _soma_ou_none(bank, "cheque_especial_usado"),
            "cartao_fatura": fatura,
            "cartao_limite": _soma_ou_none(card, "cartao_limite"),
            "total": disp + investido - (fatura or 0) if disp is not None else None})

    somados = [b for b in saida if b["conectado"] and b["total"] is not None]
    totais = {
        "disponivel": sum(b["disponivel"] for b in somados),
        "investido": sum(b["investido"] for b in somados),
        "faturas": sum(b["cartao_fatura"] or 0 for b in somados),
        "posicao_liquida": sum(b["total"] for b in somados),
        "bancos_fora_do_total": [b["banco"] for b in saida if b["conectado"] and b["total"] is None],
    }
    # o mais velho entre os conectados: um banco parado não se esconde atrás de outro em dia
    conectados = [b for b in saida if b["conectado"]]
    datas = [b["atualizado_na_pluggy"] for b in conectados if b["atualizado_na_pluggy"]]
    return {
        "atualizado_em": min(datas) if datas else None,
        "totais": totais,
        "bancos": saida,
        "investimentos": [
            {"banco": chave_do_item[i["item_id"]], "nome": i["nome"], "tipo": i["tipo"],
             "subtipo": i["subtipo"], "emissor": i["emissor"], "saldo": _f(i["saldo"]),
             "taxa": _f(i["taxa"]), "vencimento": i["vencimento"]} for i in invest],
        "emprestimos": [
            {"banco": chave_do_item[e["item_id"]], "produto": e["produto"],
             "valor_contratado": _f(e["valor_contratado"]), "saldo_devedor": _f(e["saldo_devedor"]),
             "parcelas_total": e["parcelas_total"], "parcelas_pagas": e["parcelas_pagas"],
             "vencimento_final": e["vencimento_final"]} for e in empr],
    }


@router.get("/saldo-diario")
def saldo_diario(dias: int = Query(90, ge=1, le=400), db: Session = Depends(get_db)):
    linhas = db.execute(text(f"""
        WITH escolhidos AS ({_ITENS_ESCOLHIDOS})
        SELECT s.dia, COALESCE(c.banco, e.banco) AS banco,
               CASE WHEN bool_or(s.saldo IS NULL) THEN NULL ELSE SUM(s.saldo) END AS saldo, SUM(COALESCE(s.aplicacao_automatica, 0)) AS aplic
          FROM operacao.pluggy_saldos_diarios s
          JOIN operacao.pluggy_contas c ON c.conta_id = s.conta_id AND c.tipo = 'BANK'
          JOIN escolhidos e ON e.item_id = c.item_id
         WHERE s.dia >= (now() AT TIME ZONE 'America/Sao_Paulo')::date - :dias
         GROUP BY s.dia, COALESCE(c.banco, e.banco)
         ORDER BY s.dia"""), {"dias": dias}).mappings().all()
    esperados = {i["banco"] for i in db.execute(text(_ITENS_ESCOLHIDOS)).mappings()
                 if regra.tem_regra_de_saldo(i["banco"])}
    por_dia: dict = {}
    for l in linhas:
        do_dia = por_dia.setdefault(l["dia"], {})
        if l["saldo"] is None:
            continue  # saldo não lido: o banco some do dia (e o total vira nulo)
        valor = regra.disponivel(l["banco"], float(l["saldo"]), float(l["aplic"]))
        if valor is None:
            continue
        do_dia[l["banco"]] = valor
    # banco com regra sem linha no dia: o total ficaria incompleto, então vai nulo
    return [{"dia": d, "bancos": b, "total": sum(b.values()) if esperados <= set(b) else None}
            for d, b in sorted(por_dia.items())]


@router.get("/extrato")
def extrato(
    banco: Optional[str] = Query(None, max_length=60),
    de: Optional[date] = None,
    ate: Optional[date] = None,
    sentido: Optional[str] = Query(None, pattern="^(entrada|saida)$"),
    classe: Optional[str] = Query(None, max_length=30),
    busca: Optional[str] = Query(None, max_length=120),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    filtros, p = ["TRUE"], {}
    if banco:
        filtros.append("COALESCE(c.banco, e.banco) = :banco"); p["banco"] = banco
    if de:
        filtros.append("t.data >= :de"); p["de"] = de
    if ate:
        filtros.append("t.data <= :ate"); p["ate"] = ate
    if sentido == "entrada":
        filtros.append("t.valor_caixa > 0")
    elif sentido == "saida":
        filtros.append("t.valor_caixa < 0")
    if classe:
        filtros.append("t.classe = :classe"); p["classe"] = classe
    if busca:
        filtros.append("(t.descricao ILIKE :busca OR t.contraparte_nome ILIKE :busca)")
        p["busca"] = f"%{busca}%"
    # só os itens escolhidos: banco reconectado não duplica lançamento
    de_onde = f"""FROM operacao.pluggy_transacoes t
                 JOIN operacao.pluggy_contas c ON c.conta_id = t.conta_id
                 JOIN ({_ITENS_ESCOLHIDOS}) e ON e.item_id = c.item_id
                WHERE """ + " AND ".join(filtros)
    total = db.execute(text("SELECT count(*) " + de_onde), p).scalar_one()
    linhas = db.execute(text(f"""
        SELECT t.data, COALESCE(c.banco, e.banco) AS banco, c.tipo AS tipo_conta,
               t.descricao, t.contraparte_nome, t.contraparte_documento, t.categoria, t.classe,
               t.valor_caixa, t.status
        {de_onde} ORDER BY t.data DESC, t.transacao_id DESC LIMIT :lim OFFSET :off"""),
        {**p, "lim": POR_PAGINA, "off": (pagina - 1) * POR_PAGINA}).mappings().all()
    return {"total": total, "pagina": pagina, "por_pagina": POR_PAGINA,
            "itens": [{**l, "valor_caixa": _f(l["valor_caixa"])} for l in linhas]}
