"""Regras puras da base bancária (Open Finance): banco, saldo disponível,
contraparte, sinal de caixa e classe do movimento. Sem banco, sem I/O."""
import re

BANCO_POR_CODIGO = {"033": "Santander", "341": "Itaú", "237": "Bradesco"}
BANCOS_ESPERADOS = ["Santander", "Itaú", "Bradesco"]

_OPERACOES_APLICACAO = {
    "RESGATE_APLIC_FINANCEIRA",
    "RENDIMENTO_APLIC_FINANCEIRA",
    "APLICACAO_FINANCEIRA",
}
_CATEGORIAS_APLICACAO = {
    "Fixed income",
    "Variable income",
    "Investments",
    "Proceeds interests and dividends",
    "Mutual funds",
}


def banco_do_item(contas: list[dict]) -> str | None:
    """Banco do item pelo primeiro transferNumber de conta BANK."""
    for conta in contas:
        if conta.get("type") != "BANK":
            continue
        numero = (conta.get("bankData") or {}).get("transferNumber")
        if not numero:
            continue
        codigo = str(numero)[:3]
        return BANCO_POR_CODIGO.get(codigo, codigo)
    return None


def tem_regra_de_saldo(banco: str | None) -> bool:
    return banco in ("Santander", "Itaú", "Bradesco")


def soma_aplicacao_automatica(banco: str | None) -> bool:
    """Se a aplicação automática é dinheiro a mais, fora do saldo (só no Santander).

    No Itaú ela repete o saldo e no Bradesco é o total corrente + poupança: lá o valor
    existe, mas já está no saldo das contas.
    """
    return banco == "Santander"


def disponivel(banco: str | None, saldo: float | None, aplicacao_automatica: float | None) -> float | None:
    """Santander: saldo + aplicação automática. Itaú e Bradesco: só saldo. Outro: None.

    No Bradesco, a aplicação automática da corrente vem com o total das contas
    (corrente + poupança), conferido no Meu Pluggy em 07/12/2026: somá-la dobraria.
    """
    if soma_aplicacao_automatica(banco):
        return (saldo or 0) + (aplicacao_automatica or 0)
    if banco in ("Itaú", "Bradesco"):
        return saldo or 0
    return None


def so_digitos(doc: str | None) -> str | None:
    if doc is None:
        return None
    return re.sub(r"\D", "", str(doc))


def contraparte(transacao: dict, tipo_conta: str) -> tuple[str | None, str | None, str | None]:
    """(documento, tipo_documento, nome). CREDIT usa o pagador, DEBIT o recebedor;
    sem paymentData cai para o merchant."""
    pagamento = transacao.get("paymentData") or {}
    lado = pagamento.get("payer") if transacao.get("type") == "CREDIT" else pagamento.get("receiver")
    if lado:
        doc = lado.get("documentNumber") or {}
        return so_digitos(doc.get("value")) or None, doc.get("type"), lado.get("name")
    comerciante = transacao.get("merchant") or {}
    if comerciante.get("cnpj"):
        nome = comerciante.get("businessName") or comerciante.get("name")
        return so_digitos(comerciante["cnpj"]), "CNPJ", nome
    return None, None, comerciante.get("businessName") or comerciante.get("name")


def valor_caixa(amount: float, tipo_conta: str) -> float:
    return -amount if tipo_conta == "CREDIT" else amount


def lista_da_config(valor: str) -> list[str]:
    """Lista separada por vírgula vinda da config: tira espaços e itens vazios."""
    return [x.strip() for x in (valor or "").split(",") if x.strip()]


def _nomes_do_movimento(transacao: dict) -> list[str]:
    pagamento = transacao.get("paymentData") or {}
    lado = pagamento.get("payer") if transacao.get("type") == "CREDIT" else pagamento.get("receiver")
    textos = [transacao.get("description"), (lado or {}).get("name")]
    return [str(x).casefold() for x in textos if x]


def classe_do_movimento(
    transacao: dict,
    documento_contraparte: str | None,
    cnpj_empresa: str,
    nomes_empresa: list[str] = (),
    documentos_socios: list[str] = (),
) -> str:
    if transacao.get("operationType") == "PAGAMENTO_FATURA" or transacao.get("category") == "Credit card payment":
        return "fatura_cartao"
    # Bradesco: a fatura do cartão debitada em conta vem como "GASTOS CARTAO DE CREDITO"
    # com a categoria "Credit card fees" — virava tarifa no caixa e na DRE pelo banco.
    # A anuidade ("CARTAO CREDITO ANUIDADE") tem a mesma categoria e é tarifa de verdade.
    if (transacao.get("category") == "Credit card fees"
            and "gastos cartao" in str(transacao.get("description") or "").casefold()):
        return "fatura_cartao"
    if transacao.get("operationType") in _OPERACOES_APLICACAO or transacao.get("category") in _CATEGORIAS_APLICACAO:
        return "aplicacao"
    if documento_contraparte:
        if documento_contraparte == so_digitos(cnpj_empresa):
            return "interno"
        if documento_contraparte in {so_digitos(d) for d in documentos_socios if so_digitos(d)}:
            return "socio"
        return "externo"
    textos = _nomes_do_movimento(transacao)
    for nome in nomes_empresa:
        nome = nome.strip().casefold()
        if nome and any(nome in t for t in textos):
            return "interno"
    return "externo"
