"""Regras puras da base bancária (Open Finance). Dados fictícios."""
from app.core.bancos import (
    BANCOS_ESPERADOS,
    banco_do_item,
    classe_do_movimento,
    contraparte,
    disponivel,
    lista_da_config,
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


def test_sem_documento_e_com_nome_da_empresa_na_descricao_e_interno():
    t = {"description": "TED 033.4021.EMPRESA TESTE S", "type": "CREDIT"}
    assert classe_do_movimento(t, None, CNPJ_EMPRESA, ["EMPRESA TESTE"]) == "interno"


def test_nome_da_empresa_no_pagador_do_pagamento_e_interno():
    t = {"description": "PIX", "type": "CREDIT",
         "paymentData": {"payer": {"name": "Empresa Teste Ltda"}}}
    assert classe_do_movimento(t, None, CNPJ_EMPRESA, ["EMPRESA TESTE"]) == "interno"


def test_nome_vazio_na_lista_nunca_casa():
    t = {"description": "QUALQUER COISA", "type": "DEBIT"}
    assert classe_do_movimento(t, None, CNPJ_EMPRESA, [""]) == "externo"


def test_nome_da_empresa_nao_vale_quando_ha_documento_de_terceiro():
    t = {"description": "PIX EMPRESA TESTE CLIENTE", "type": "CREDIT"}
    assert classe_do_movimento(t, "99888777000166", CNPJ_EMPRESA, ["EMPRESA TESTE"]) == "externo"


def test_documento_de_socio_e_socio():
    t = {"description": "SISPAG FORNECEDORES", "type": "DEBIT"}
    assert classe_do_movimento(t, "12345678909", CNPJ_EMPRESA, [], ["123.456.789-09"]) == "socio"


def test_fatura_continua_antes_de_socio():
    t = {"operationType": "PAGAMENTO_FATURA"}
    assert classe_do_movimento(t, "12345678909", CNPJ_EMPRESA, [], ["12345678909"]) == "fatura_cartao"


def test_lista_da_config():
    assert lista_da_config(" A, ,B ") == ["A", "B"]
    assert lista_da_config("") == []


def test_gastos_cartao_do_bradesco_e_fatura_nao_tarifa():
    """Bradesco debita a fatura do cartão como "GASTOS CARTAO DE CREDITO" com a categoria
    Pluggy "Credit card fees" (R$ 7.206,69 em 12/12/2026): é pagamento de fatura."""
    t = {"category": "Credit card fees", "type": "DEBIT",
         "description": "GASTOS CARTAO DE CREDITO - DOCTO: 3990344"}
    assert classe_do_movimento(t, None, CNPJ_EMPRESA) == "fatura_cartao"


def test_anuidade_do_cartao_continua_tarifa():
    t = {"category": "Credit card fees", "type": "DEBIT",
         "description": "CARTAO CREDITO ANUIDADE - DOCTO: 4740286"}
    assert classe_do_movimento(t, None, CNPJ_EMPRESA) == "externo"
