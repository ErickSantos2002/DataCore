"""Sincronização completa de um item da Pluggy para o datacore.

`sincronizar_item` lê item, contas, extrato, investimentos e empréstimos e grava tudo
nas tabelas `operacao.pluggy_*`. Quem chama (webhook, job diário) decide o que fazer
com uma falha da Pluggy: a exceção propaga e nada é gravado (rollback fica com o chamador).

O extrato é sempre lido inteiro (janela de 12 meses da Pluggy): são poucas páginas e
assim não existe buraco entre leituras.
"""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import bancos
from app.core.config import settings
from app.services import pluggy

FUSO = ZoneInfo("America/Sao_Paulo")


def hoje_em_sao_paulo() -> date:
    """Dia da foto de saldo. Função própria para os testes poderem fixar a data."""
    return datetime.now(FUSO).date()


def _data(valor) -> date | None:
    """Parte da data de um timestamp ISO da Pluggy."""
    return date.fromisoformat(str(valor)[:10]) if valor else None


def gravar_item(db: Session, item: dict, banco: str | None = None, erro: str | None = None) -> None:
    db.execute(
        text(
            "INSERT INTO operacao.pluggy_itens"
            " (item_id, client_user_id, banco, status, status_execucao, erro,"
            "  atualizado_na_pluggy, proxima_sincronizacao, consentimento_expira)"
            " VALUES (:id, :cliente, :banco, :status, :execucao, :erro,"
            "  :atualizado, :proxima, :consentimento)"
            " ON CONFLICT (item_id) DO UPDATE SET"
            "  client_user_id = COALESCE(EXCLUDED.client_user_id, pluggy_itens.client_user_id),"
            "  banco = COALESCE(EXCLUDED.banco, pluggy_itens.banco),"
            "  status = EXCLUDED.status, status_execucao = EXCLUDED.status_execucao,"
            "  erro = EXCLUDED.erro,"
            "  atualizado_na_pluggy = EXCLUDED.atualizado_na_pluggy,"
            "  proxima_sincronizacao = EXCLUDED.proxima_sincronizacao,"
            "  consentimento_expira = EXCLUDED.consentimento_expira,"
            "  atualizado_em = now(), removido_em = NULL"
        ),
        {
            "id": item["id"],
            "cliente": item.get("clientUserId"),
            "banco": banco,
            "status": item.get("status"),
            "execucao": item.get("executionStatus"),
            "erro": erro,
            "atualizado": item.get("lastUpdatedAt"),
            "proxima": item.get("nextAutoSyncAt"),
            "consentimento": item.get("consentExpiresAt"),
        },
    )


def gravar_erro_do_item(db: Session, item_id: str, mensagem: str) -> None:
    """Guarda a falha da sincronização no item (se ele existir), para a aba mostrar.

    Roda depois do rollback, em transação própria. Item inexistente: não cria nada.
    """
    db.execute(
        text("UPDATE operacao.pluggy_itens SET erro = :erro, atualizado_em = now()"
             " WHERE item_id = :id"),
        {"id": item_id, "erro": mensagem[:500]},
    )
    db.commit()


def _gravar_conta(db: Session, item_id: str, banco: str | None, c: dict) -> None:
    dados_banco = c.get("bankData") or {}
    dados_cartao = c.get("creditData") or {}
    db.execute(
        text(
            "INSERT INTO operacao.pluggy_contas"
            " (conta_id, item_id, nome, tipo, subtipo, numero, saldo, moeda, banco,"
            "  aplicacao_automatica, cheque_especial_limite, cheque_especial_usado,"
            "  cartao_limite, cartao_disponivel, cartao_pagamento_minimo, cartao_vencimento)"
            " VALUES (:id, :item, :nome, :tipo, :subtipo, :numero, :saldo, :moeda, :banco,"
            "  :aplicacao, :ce_limite, :ce_usado, :c_limite, :c_disponivel, :c_minimo, :c_venc)"
            " ON CONFLICT (conta_id) DO UPDATE SET"
            "  item_id = EXCLUDED.item_id, nome = EXCLUDED.nome, tipo = EXCLUDED.tipo,"
            "  subtipo = EXCLUDED.subtipo, numero = EXCLUDED.numero,"
            "  saldo = EXCLUDED.saldo, moeda = EXCLUDED.moeda, banco = EXCLUDED.banco,"
            "  aplicacao_automatica = EXCLUDED.aplicacao_automatica,"
            "  cheque_especial_limite = EXCLUDED.cheque_especial_limite,"
            "  cheque_especial_usado = EXCLUDED.cheque_especial_usado,"
            "  cartao_limite = EXCLUDED.cartao_limite,"
            "  cartao_disponivel = EXCLUDED.cartao_disponivel,"
            "  cartao_pagamento_minimo = EXCLUDED.cartao_pagamento_minimo,"
            "  cartao_vencimento = EXCLUDED.cartao_vencimento, lido_em = now()"
        ),
        {
            "id": c["id"], "item": item_id,
            "nome": c.get("marketingName") or c.get("name") or "",
            "tipo": c.get("type") or "", "subtipo": c.get("subtype"),
            "numero": c.get("number"), "saldo": c.get("balance"),
            "moeda": c.get("currencyCode"), "banco": banco,
            "aplicacao": dados_banco.get("automaticallyInvestedBalance"),
            "ce_limite": dados_banco.get("overdraftContractedLimit"),
            "ce_usado": dados_banco.get("overdraftUsedLimit"),
            "c_limite": dados_cartao.get("creditLimit"),
            "c_disponivel": dados_cartao.get("availableCreditLimit"),
            "c_minimo": dados_cartao.get("minimumPayment"),
            "c_venc": _data(dados_cartao.get("balanceDueDate")),
        },
    )


def _gravar_foto_do_dia(db: Session, c: dict, dia: date, banco: str | None) -> None:
    saldo = c.get("balance")
    aplicacao = (c.get("bankData") or {}).get("automaticallyInvestedBalance")
    # o disponível sai da mesma regra da aba Bancos; cartão nunca entra (migration 020)
    disponivel = bancos.disponivel(banco, saldo, aplicacao) if c.get("type") == "BANK" else None
    db.execute(
        text(
            "INSERT INTO operacao.pluggy_saldos_diarios"
            " (conta_id, dia, saldo, aplicacao_automatica, disponivel)"
            " VALUES (:conta, :dia, :saldo, :aplicacao, :disponivel)"
            " ON CONFLICT (conta_id, dia) DO UPDATE SET"
            "  saldo = EXCLUDED.saldo, aplicacao_automatica = EXCLUDED.aplicacao_automatica,"
            "  disponivel = EXCLUDED.disponivel, lido_em = now()"
        ),
        {"conta": c["id"], "dia": dia, "saldo": saldo, "aplicacao": aplicacao,
         "disponivel": disponivel},
    )


_SQL_TRANSACAO = text(
    "INSERT INTO operacao.pluggy_transacoes"
    " (transacao_id, conta_id, item_id, data, valor, valor_caixa, tipo, descricao,"
    "  descricao_bruta, categoria, tipo_operacao, metodo, status, contraparte_documento,"
    "  contraparte_tipo_documento, contraparte_nome, classe, fatura_id, payload)"
    " VALUES (:id, :conta, :item, :data, :valor, :caixa, :tipo, :descricao, :bruta,"
    "  :categoria, :operacao, :metodo, :status, :doc, :tipo_doc, :nome, :classe, :fatura,"
    "  CAST(:payload AS jsonb))"
    " ON CONFLICT (transacao_id) DO UPDATE SET"
    "  conta_id = EXCLUDED.conta_id, item_id = EXCLUDED.item_id, data = EXCLUDED.data,"
    "  valor = EXCLUDED.valor, valor_caixa = EXCLUDED.valor_caixa, tipo = EXCLUDED.tipo,"
    "  descricao = EXCLUDED.descricao, descricao_bruta = EXCLUDED.descricao_bruta,"
    "  categoria = EXCLUDED.categoria, tipo_operacao = EXCLUDED.tipo_operacao,"
    "  metodo = EXCLUDED.metodo, status = EXCLUDED.status,"
    "  contraparte_documento = EXCLUDED.contraparte_documento,"
    "  contraparte_tipo_documento = EXCLUDED.contraparte_tipo_documento,"
    "  contraparte_nome = EXCLUDED.contraparte_nome, classe = EXCLUDED.classe,"
    "  fatura_id = EXCLUDED.fatura_id, payload = EXCLUDED.payload, lido_em = now()"
)


def _gravar_extrato(db: Session, item_id: str, conta: dict) -> None:
    tipo_conta = conta.get("type") or ""
    transacoes = pluggy.listar_transacoes(conta["id"])
    nomes_empresa = bancos.lista_da_config(settings.EMPRESA_NOMES_EXTRATO)
    documentos_socios = bancos.lista_da_config(settings.SOCIOS_DOCUMENTOS)
    for t in transacoes:
        documento, tipo_doc, nome = bancos.contraparte(t, tipo_conta)
        db.execute(_SQL_TRANSACAO, {
            "id": t["id"], "conta": conta["id"], "item": item_id,
            "data": _data(t.get("date")), "valor": t["amount"],
            "caixa": bancos.valor_caixa(t["amount"], tipo_conta),
            "tipo": t.get("type"), "descricao": t.get("description"),
            "bruta": t.get("descriptionRaw"), "categoria": t.get("category"),
            "operacao": t.get("operationType"),
            "metodo": (t.get("paymentData") or {}).get("paymentMethod"),
            "status": t.get("status"), "doc": documento, "tipo_doc": tipo_doc, "nome": nome,
            "classe": bancos.classe_do_movimento(
                t, documento, settings.NFSE_CNPJ, nomes_empresa, documentos_socios),
            "fatura": (t.get("creditCardMetadata") or {}).get("billId"),
            "payload": json.dumps(t),
        })
    # Pendente que a Pluggy não devolveu mais virou lançamento efetivado (com outro id) ou sumiu.
    db.execute(
        text("DELETE FROM operacao.pluggy_transacoes"
             " WHERE conta_id = :conta AND status = 'PENDING'"
             "   AND NOT (transacao_id = ANY(:ids))"),
        {"conta": conta["id"], "ids": [t["id"] for t in transacoes]},
    )


def _gravar_investimento(db: Session, item_id: str, i: dict) -> None:
    db.execute(
        text(
            "INSERT INTO operacao.pluggy_investimentos"
            " (investimento_id, item_id, tipo, subtipo, nome, emissor, saldo, taxa, tipo_taxa,"
            "  vencimento, data_posicao, payload)"
            " VALUES (:id, :item, :tipo, :subtipo, :nome, :emissor, :saldo, :taxa, :tipo_taxa,"
            "  :vencimento, :posicao, CAST(:payload AS jsonb))"
            " ON CONFLICT (investimento_id) DO UPDATE SET"
            "  item_id = EXCLUDED.item_id, tipo = EXCLUDED.tipo, subtipo = EXCLUDED.subtipo,"
            "  nome = EXCLUDED.nome, emissor = EXCLUDED.emissor, saldo = EXCLUDED.saldo,"
            "  taxa = EXCLUDED.taxa, tipo_taxa = EXCLUDED.tipo_taxa,"
            "  vencimento = EXCLUDED.vencimento, data_posicao = EXCLUDED.data_posicao,"
            "  payload = EXCLUDED.payload, lido_em = now()"
        ),
        {"id": i["id"], "item": item_id, "tipo": i.get("type"), "subtipo": i.get("subtype"),
         "nome": i.get("name"), "emissor": i.get("issuer"), "saldo": i.get("balance"),
         "taxa": i.get("rate") if i.get("rate") is not None else i.get("fixedAnnualRate"),
         "tipo_taxa": i.get("rateType"),
         "vencimento": _data(i.get("dueDate")), "posicao": _data(i.get("date")),
         "payload": json.dumps(i)},
    )


def _gravar_emprestimo(db: Session, item_id: str, e: dict) -> None:
    db.execute(
        text(
            "INSERT INTO operacao.pluggy_emprestimos"
            " (emprestimo_id, item_id, produto, valor_contratado, saldo_devedor,"
            "  parcelas_total, parcelas_pagas, vencimento_final, payload)"
            " VALUES (:id, :item, :produto, :contratado, :devedor, :total, :pagas,"
            "  :vencimento, CAST(:payload AS jsonb))"
            " ON CONFLICT (emprestimo_id) DO UPDATE SET"
            "  item_id = EXCLUDED.item_id, produto = EXCLUDED.produto,"
            "  valor_contratado = EXCLUDED.valor_contratado,"
            "  saldo_devedor = EXCLUDED.saldo_devedor, parcelas_total = EXCLUDED.parcelas_total,"
            "  parcelas_pagas = EXCLUDED.parcelas_pagas,"
            "  vencimento_final = EXCLUDED.vencimento_final,"
            "  payload = EXCLUDED.payload, lido_em = now()"
        ),
        {"id": e["id"], "item": item_id,
         "produto": e.get("productName") or e.get("type"),
         "contratado": e.get("contractAmount"),
         "devedor": (e.get("payments") or {}).get("contractOutstandingBalance"),
         "total": (e.get("installments") or {}).get("totalNumberOfInstallments"),
         "pagas": (e.get("installments") or {}).get("paidInstallments"),
         "vencimento": _data(e.get("dueDate")), "payload": json.dumps(e)},
    )


def sincronizar_item(db: Session, item_id: str) -> None:
    """Lê tudo do item na Pluggy e grava. Faz commit no fim; exceção da Pluggy propaga."""
    item = pluggy.buscar_item(item_id)
    contas = pluggy.listar_contas(item_id)
    investimentos = pluggy.listar_investimentos(item_id)
    emprestimos = pluggy.listar_emprestimos(item_id)
    banco = bancos.banco_do_item(contas)
    dia = hoje_em_sao_paulo()

    gravar_item(db, item, banco=banco)
    for c in contas:
        _gravar_conta(db, item_id, banco, c)
        _gravar_foto_do_dia(db, c, dia, banco)
    for c in contas:
        _gravar_extrato(db, item_id, c)
    for i in investimentos:
        _gravar_investimento(db, item_id, i)
    for e in emprestimos:
        _gravar_emprestimo(db, item_id, e)
    db.commit()
