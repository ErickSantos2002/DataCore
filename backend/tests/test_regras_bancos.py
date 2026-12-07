"""Regras puras da base bancária (Open Finance). Dados fictícios."""
from app.core.bancos import (
    BANCOS_ESPERADOS,
    banco_do_item,
    classe_do_movimento,
    contraparte,
    disponivel,
    so_digitos,
    soma_aplicacao_automatica,
    tem_regra_de_saldo,
    valor_caixa,
)

CNPJ_EMPRESA = "11.222.333/0001-44"


def _conta(numero, tipo="BANK"):
    return {"type": tipo, "bankData": {"transferNumber": numero}}


def test_banco_do_item():
    assert banco_do_item([_conta("033/0001/000123-4")]) == "Santander"
    assert banco_do_item([_conta("341/0001/000123-4")]) == "Itaú"
    assert banco_do_item([_conta("999/0001/000123-4")]) == "999"
    assert banco_do_item([_conta("033/0001/1", "CREDIT")]) is None
    assert banco_do_item([_conta("033/0001/1", "CREDIT"), _conta("237/1/2")]) == "Bradesco"
    assert banco_do_item([]) is None
    assert BANCOS_ESPERADOS == ["Santander", "Itaú", "Bradesco"]


def test_disponivel():
    assert disponivel("Santander", 100, 50) == 150
    assert disponivel("Itaú", 100, 100) == 100
    # Bradesco: a "aplicação automática" da corrente é a soma das contas, não dinheiro a mais.
    assert disponivel("Bradesco", 100, 150) == 100
    assert disponivel("Caixa", 100, 50) is None
    assert disponivel("Santander", 100, None) == 100
    assert disponivel("Santander", None, None) == 0
    assert tem_regra_de_saldo("Itaú") and tem_regra_de_saldo("Bradesco") and not tem_regra_de_saldo(None)



def test_so_o_santander_soma_a_aplicacao_automatica():
    assert soma_aplicacao_automatica("Santander")
    assert not soma_aplicacao_automatica("Itaú")
    assert not soma_aplicacao_automatica("Bradesco")
    assert not soma_aplicacao_automatica(None)


def test_so_digitos():
    assert so_digitos("12.345.678/0001-90") == "12345678000190"
    assert so_digitos(None) is None


def test_contraparte():
    t = {"type": "CREDIT", "paymentData": {
        "payer": {"documentNumber": {"type": "CNPJ", "value": "12.345.678/0001-90"}, "name": "Cliente X"},
        "receiver": {"documentNumber": {"type": "CNPJ", "value": "99"}, "name": "Outro"}}}
    assert contraparte(t, "BANK") == ("12345678000190", "CNPJ", "Cliente X")
    t["type"] = "DEBIT"
    assert contraparte(t, "BANK") == ("99", "CNPJ", "Outro")
    c = {"type": "DEBIT", "merchant": {"cnpj": "12.345.678/0001-90", "businessName": "Loja", "name": "L"}}
    assert contraparte(c, "CREDIT") == ("12345678000190", "CNPJ", "Loja")
    assert contraparte({"type": "DEBIT"}, "BANK") == (None, None, None)


def test_valor_caixa():
    assert valor_caixa(60.16, "CREDIT") == -60.16
    assert valor_caixa(-25.02, "BANK") == -25.02


def test_classe_do_movimento():
    f = lambda t, d=None: classe_do_movimento(t, d, CNPJ_EMPRESA)
    assert f({"category": "Credit card payment"}) == "fatura_cartao"
    assert f({"operationType": "PAGAMENTO_FATURA"}) == "fatura_cartao"
    assert f({"operationType": "RESGATE_APLIC_FINANCEIRA"}) == "aplicacao"
    assert f({"category": "Fixed income"}) == "aplicacao"
    assert f({}, "11222333000144") == "interno"
    assert f({"description": "PAGAMENTO CARTAO DE CREDITO GETNET-VIS",
              "category": "Entrepreneurial activities", "operationType": "OUTROS"}) == "externo"
