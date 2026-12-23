"""Nota criada pelo Guardi: do pedido ao corpo do Tiny, e do Tiny de volta ao cartão.

Três cuidados saíram da documentação da API v2 (lida em 23/12/2026):
- `atualizar_cliente` tem padrão S: sem o N, criar a nota reescreveria o cadastro do cliente.
- Natureza que o Tiny não reconhece é trocada pela padrão, sem erro. Por isso vai o **id**
  da natureza, da configuração, e a nota relida é conferida.
- `obs` aparece com limite de 100 caracteres, e as notas da casa passam disso. Se cortar, a
  releitura mostra.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import nota_guardi as regras
from app.core.nota_guardi import NotaInvalida
from app.services.tiny_notas import normalizar_cliente, normalizar_itens, normalizar_nota

CENTAVO = Decimal("0.01")
NCM_APARELHO = "90278999"
# Blocos comerciais que a casa repete, já com a grafia certa. O resto vai em `complemento`.
COMERCIAIS = {
    "garantia_fabricacao": "GARANTIA DE 12 MESES DE FABRICAÇÃO.",
    "garantia_calibracao": "GARANTIA DE 12 MESES DE CALIBRAÇÃO.",
    "incluso_calibracao": "INCLUSO: Calibração e Certificado.",
    "incluso_calibracao_frete": "INCLUSO: Calibração, Certificado e Frete.",
    "incluso_plataforma": "INCLUSO: Plataforma, Calibração, Certificado e Frete.",
}
Serie = Annotated[str, Field(min_length=1, max_length=40)]


class ItemPedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    produto_id: int
    quantidade: int = Field(ge=1, le=999)
    # No retorno é obrigatório: vem da nota de remessa, nunca do catálogo.
    valor_unitario: Optional[Decimal] = Field(None, gt=0, le=Decimal("9999999"), decimal_places=2)


class PedidoNota(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tipo: Literal["retorno_conserto", "venda"]
    cliente_id: int
    itens: list[ItemPedido] = Field(min_length=1, max_length=20)
    series: list[Serie] = Field(default_factory=list, max_length=200)
    natureza: Optional[str] = None
    # retorno de conserto
    remessa_chave: Optional[str] = None
    remessa_emissao: Optional[date] = None
    # venda
    frete: Optional[Literal["R", "D", "S"]] = None
    forma_pagamento: Optional[Literal["boleto", "pix", "credito"]] = None
    prazos: list[Annotated[int, Field(ge=0, le=365)]] = Field(default_factory=list, max_length=12)
    vendedor: Optional[str] = Field(None, max_length=60)
    solicitante: Optional[str] = Field(None, max_length=80)
    pedido_cliente: Optional[str] = Field(None, max_length=50)
    pc: Optional[str] = Field(None, max_length=30)
    comercial: list[Literal[tuple(COMERCIAIS)]] = Field(default_factory=list, max_length=5)
    complemento: Optional[str] = Field(None, max_length=300)


class NovaNota(PedidoNota):
    pedido: UUID


def _dinheiro(valor: Decimal) -> str:
    return str(valor.quantize(CENTAVO, rounding=ROUND_HALF_UP))


def reais(valor: Decimal) -> str:
    return "R$ " + f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def naturezas_configuradas(bruto: Optional[str]) -> dict[str, int]:
    """`{"6102": id no Tiny}`. Torta ou vazia = nenhuma: a nota é recusada, não chutada."""
    try:
        lido = json.loads(bruto or "{}")
        return {str(k): int(v) for k, v in lido.items() if str(k) in regras.NATUREZAS}
    except (ValueError, TypeError, AttributeError):
        return {}


def parcelas(total: Decimal, prazos: list[int], forma: str) -> list[dict]:
    """Partes iguais; os centavos que sobram vão na última."""
    parte = (total / len(prazos)).quantize(CENTAVO, rounding="ROUND_DOWN")
    valores = [parte] * (len(prazos) - 1) + [total - parte * (len(prazos) - 1)]
    return [{"parcela": {"dias": str(d), "valor": _dinheiro(v), "forma_pagamento": forma}}
            for d, v in zip(prazos, valores)]


def _linha(db: Session, sql: str, **p) -> Optional[dict]:
    r = db.execute(text(sql), p).mappings().first()
    return dict(r) if r else None


def _vendedor(db: Session, nome: str) -> dict:
    achados = db.execute(text("""
        SELECT id_vendedor, max(nome_vendedor) AS nome FROM tiny.notas_fiscais
         WHERE id_vendedor IS NOT NULL AND id_vendedor NOT IN ('', '0')
           AND data_emissao >= current_date - 365
           AND strpos(lower(nome_vendedor), lower(:n)) > 0
         GROUP BY 1 ORDER BY 2"""), {"n": nome.strip()}).mappings().all()
    if len(achados) != 1:
        nomes = ", ".join(a["nome"] for a in achados[:6])
        raise NotaInvalida(f"há mais de um vendedor com esse nome: {nomes}" if achados
                           else "não achei esse vendedor nas notas do último ano")
    return dict(achados[0])


def _itens(db: Session, p: PedidoNota) -> tuple[list[dict], list[str]]:
    itens, avisos = [], []
    for i in p.itens:
        prod = _linha(db, "SELECT id, nome, codigo, unidade, preco, situacao FROM tiny.estoque WHERE id = :id",
                      id=i.produto_id)
        if not prod or prod["situacao"] == "I":
            raise NotaInvalida(f"o produto {i.produto_id} não está ativo no cadastro")
        ncm = db.execute(text("""
            SELECT i.ncm FROM tiny.itens_nota i JOIN tiny.notas_fiscais n ON n.id = i.id_nota
             WHERE i.id_produto::text = :id AND coalesce(i.ncm, '') <> ''
             ORDER BY n.data_emissao DESC NULLS LAST, n.id DESC LIMIT 1"""), {"id": str(prod["id"])}).scalar()
        preco = Decimal(str(prod["preco"] or 0))
        valor = i.valor_unitario
        if valor is None:
            if p.tipo == "retorno_conserto":
                raise NotaInvalida(f"falta o valor de {prod['nome']}: no retorno é o da nota de remessa")
            if preco <= 0:
                raise NotaInvalida(f"{prod['nome']} está sem preço no cadastro: informe o valor")
            valor = preco
        elif p.tipo == "venda" and preco > 0 and valor != preco:
            avisos.append(f"{prod['nome']}: {reais(valor)} é diferente do cadastro ({reais(preco)}).")
        if not ncm:
            avisos.append(f"{prod['nome']}: não achei o NCM em nota anterior. Confira no cartão de emitir.")
        itens.append({"produto_id": prod["id"], "codigo": str(prod["codigo"] or ""), "descricao": prod["nome"],
                      "unidade": prod["unidade"] or "UN", "ncm": ncm or "", "quantidade": i.quantidade,
                      "valor": valor, "total": (valor * i.quantidade).quantize(CENTAVO)})
    return itens, avisos


def montar(db: Session, p: PedidoNota, naturezas: dict[str, int], banco: str = "",
           hoje: Optional[date] = None) -> dict:
    """O pedido resolvido contra o cadastro: `tiny` (corpo da API) e `resumo` (o cartão)."""
    cli = _linha(db, "SELECT * FROM tiny.clientes WHERE id = :id", id=p.cliente_id)
    if not cli:
        raise NotaInvalida("não achei esse cliente no cadastro")
    aceitas = regras.naturezas_aceitas(p.tipo, cli["uf"])
    sugerida = regras.natureza_sugerida(p.tipo, cli["uf"], cli["ie"], cli["tipo_pessoa"])
    cfop = p.natureza or sugerida
    if cfop not in aceitas:
        raise NotaInvalida(f"para este cliente a natureza é {' ou '.join(aceitas)}")
    if cfop not in naturezas:
        raise NotaInvalida(f"a natureza {cfop} ainda não foi configurada no DataCore")
    itens, avisos = _itens(db, p)
    total = sum((i["total"] for i in itens), Decimal(0))
    if cfop != sugerida:
        avisos.append(f"Natureza {cfop}: para este cliente a casa costuma usar {sugerida}.")

    corpo: dict[str, Any] = {"tipo": "S", "id_natureza_operacao": naturezas[cfop]}
    remessa, vendedor, prazos = None, None, []
    if p.tipo == "retorno_conserto":
        if not p.remessa_chave or not p.remessa_emissao:
            raise NotaInvalida("falta a chave de acesso ou a data da nota de remessa do cliente")
        remessa = regras.ler_chave(p.remessa_chave)
        if (p.remessa_emissao.year, p.remessa_emissao.month) != (remessa.ano, remessa.mes):
            raise NotaInvalida("a data da nota de remessa não bate com o mês que está na chave: "
                               f"{remessa.mes:02d}/{remessa.ano}")
        if p.remessa_emissao > (hoje or date.today()):
            raise NotaInvalida("a data da nota de remessa está no futuro")
        frete = "S"
        obs = regras.observacao_retorno(remessa, p.remessa_emissao, p.series)
    else:
        if not p.frete:
            raise NotaInvalida("falta dizer o frete: R (nós), D (cliente) ou S (sem frete)")
        if not p.forma_pagamento or not p.vendedor:
            raise NotaInvalida("falta a forma de pagamento ou o vendedor")
        if p.forma_pagamento == "boleto" and not p.prazos:
            raise NotaInvalida("falta o prazo do boleto, em dias")
        prazos = sorted(p.prazos) or [0]
        vendedor = _vendedor(db, p.vendedor)
        frete = p.frete
        obs = regras.observacao_venda(
            uf=cli["uf"], ncms=[i["ncm"] for i in itens], solicitante=p.solicitante, pedido=p.pedido_cliente,
            pc=p.pc, series=p.series, prazos=[] if prazos == [0] else prazos,
            comercial=[*(COMERCIAIS[c] for c in p.comercial), *([p.complemento] if p.complemento else [])],
            dados_bancarios=banco)
        corpo |= {"forma_pagamento": p.forma_pagamento, "id_vendedor": vendedor["id_vendedor"],
                  "parcelas": parcelas(total, prazos, p.forma_pagamento)}
        if not banco.strip():
            avisos.append("Os dados bancários não estão configurados e não vão na observação.")
    aparelhos = sum(i["quantidade"] for i in itens if re.sub(r"\D", "", i["ncm"]) == NCM_APARELHO)
    avisos += regras.avisos_da_nota(aparelhos=aparelhos, series=p.series, remessa=remessa,
                                    documento_cliente=cli["cpf_cnpj"])
    cliente = {c: str(cli[c]) for c in ("nome", "tipo_pessoa", "cpf_cnpj", "ie", "endereco", "numero",
                                        "complemento", "bairro", "cep", "cidade", "uf", "fone", "email")
               if cli[c] not in (None, "")}
    corpo |= {
        "cliente": {**cliente, "atualizar_cliente": "N"},
        "itens": [{"item": {"id_produto": i["produto_id"], "codigo": i["codigo"], "descricao": i["descricao"],
                            "unidade": i["unidade"], "ncm": i["ncm"], "quantidade": str(i["quantidade"]),
                            "valor_unitario": _dinheiro(i["valor"]), "tipo": "P"}} for i in itens],
        "frete_por_conta": frete, "obs": obs}
    resumo = {
        "tipo": p.tipo, "cliente": cli["nome"], "documento": cli["cpf_cnpj"], "uf": cli["uf"],
        "natureza": cfop, "natureza_texto": regras.NATUREZAS[cfop], "frete": frete,
        "itens": [{"descricao": i["descricao"], "quantidade": i["quantidade"],
                   "valor_unitario": _dinheiro(i["valor"]), "total": _dinheiro(i["total"])} for i in itens],
        "total": _dinheiro(total), "forma_pagamento": p.forma_pagamento if p.tipo == "venda" else None,
        "prazos": prazos, "vendedor": vendedor["nome"] if vendedor else None, "observacao": obs}
    return {"tiny": corpo, "resumo": resumo, "avisos": avisos}


# ------------------------------------------------------------------ a nota como está no Tiny

PENDENTE, ENVIADA, REJEITADA, AUTORIZADAS = "1", "4", "5", {"6", "7"}


def _texto(valor: Optional[Decimal]) -> str:
    return _dinheiro(valor or Decimal(0))


def ver(nf: dict) -> dict:
    """A nota relida do Tiny, com o que a pessoa precisa conferir antes da SEFAZ."""
    n, cli = normalizar_nota(nf), normalizar_cliente(nf) or {}
    return {
        "numero": n["numero"], "serie": n["serie"], "situacao": n["situacao"],
        "situacao_texto": n["descricao_situacao"], "chave": n["chave_acesso"],
        "cliente": cli.get("nome"), "documento": cli.get("cpf_cnpj"), "natureza_texto": n["natureza_operacao"],
        "frete": n["frete_por_conta"], "observacao": n["observacoes"] or "",
        "itens": [{"descricao": i["descricao"], "ncm": i["ncm"], "cfop": i["cfop"],
                   "quantidade": f"{(i['quantidade'] or Decimal(0)).normalize():f}",
                   "valor_unitario": _texto(i["valor_unitario"]), "total": _texto(i["valor_total"])}
                  for i in normalizar_itens(nf)],
        "valor_produtos": _texto(n["valor_produtos"]), "valor_icms": _texto(n["valor_icms"]),
        "valor_ipi": _texto(n["valor_ipi"]), "valor_frete": _texto(n["valor_frete"]),
        "valor_desconto": _texto(n["valor_desconto"]), "total": _texto(n["valor_nota"]),
        "condicao_pagamento": n["condicao_pagamento"], "forma_pagamento": n["forma_pagamento"]}


def impressao(vista: dict) -> str:
    """Resumo do que o cartão mostrou. A situação fica fora: muda sozinha."""
    fixo = {k: v for k, v in vista.items() if k not in ("situacao", "situacao_texto", "chave")}
    return hashlib.sha256(json.dumps(fixo, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _so_digitos(valor: Any) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def cfop_da(vista: dict) -> str:
    achado = re.search(r"\b[1-7]\d{3}\b", vista["natureza_texto"] or "")
    return achado.group() if achado else ""


def impedimentos(resumo: dict, vista: dict) -> list[str]:
    """O que proíbe emitir, mesmo com a pessoa confirmando."""
    motivos = []
    if _so_digitos(vista["documento"]) != _so_digitos(resumo["documento"]):
        motivos.append("O cliente da nota no Tiny não é o que você pediu.")
    if cfop_da(vista) not in regras.naturezas_aceitas(resumo["tipo"], resumo["uf"]):
        motivos.append(f"A natureza no Tiny ficou \"{vista['natureza_texto'] or 'vazia'}\", "
                       "que não serve para esta nota.")
    if vista["situacao"] not in (PENDENTE, REJEITADA):
        motivos.append(f"A nota não está pendente no Tiny ({vista['situacao_texto'] or vista['situacao']}).")
    return motivos


def diferencas(resumo: dict, vista: dict) -> list[str]:
    """Pedido × Tiny. Avisa e não trava: a pessoa pode ter corrigido a nota lá."""
    avisos = []
    if cfop_da(vista) != resumo["natureza"]:
        avisos.append(f"Você pediu a natureza {resumo['natureza']} e a nota está com {cfop_da(vista) or 'outra'}.")
    pedidos = sorted((str(i["quantidade"]), i["valor_unitario"]) for i in resumo["itens"])
    if pedidos != sorted((i["quantidade"], i["valor_unitario"]) for i in vista["itens"]):
        avisos.append("Os itens da nota estão diferentes do que você pediu.")
    if Decimal(vista["total"]) != Decimal(resumo["total"]):
        avisos.append(f"O total é {reais(Decimal(vista['total']))}, e os itens que você pediu somam "
                      f"{reais(Decimal(resumo['total']))}.")
    if vista["observacao"].split() != resumo["observacao"].split():
        avisos.append("A observação da nota está diferente do texto montado. Confira se não foi cortada.")
    return avisos
