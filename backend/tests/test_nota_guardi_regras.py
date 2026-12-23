"""Regras da nota criada pelo Guardi: o padrão que o Financeiro já segue no Tiny.

Medido em 23/12/2026 nas notas de saída autorizadas dos 12 meses anteriores. Sem banco e
sem rede. O que se tranca: a natureza pela UF e pela inscrição, a chave da nota de remessa
conferida pelo dígito, e o texto da observação escrito pelo servidor. Copiado à mão, ele
dizia "ICMS 12%" em nota de Pernambuco que calculava 20,5%.
"""
from datetime import date

import pytest

from app.core import nota_guardi as ng

# Chave inventada, com dígito verificador válido.
CHAVE = "35261212345678000100550010000012341000056780"
CNPJ = "12345678000100"


@pytest.fixture
def chave():
    corpo = CHAVE[:43]
    return corpo + ng.digito_da_chave(corpo)


def test_digito_bate_com_o_exemplo_do_manual_da_nfe():
    """Um valor de fora: testar o cálculo com o próprio cálculo não prova nada."""
    assert ng.digito_da_chave("5206043300991100250655012000000780026730161") == "5"


def test_chave_lida_mesmo_com_espacos_e_pontos(chave):
    com_espaco = " ".join(chave[i:i + 4] for i in range(0, 44, 4))
    lida = ng.ler_chave(com_espaco)
    assert (lida.cnpj, lida.serie, lida.numero, lida.ano, lida.mes) == (CNPJ, 1, 1234, 2026, 12)


def test_chave_com_um_digito_trocado_ou_faltando_e_recusada(chave):
    trocada = chave[:30] + str((int(chave[30]) + 1) % 10) + chave[31:]
    for ruim in (trocada, chave[:-1], chave + "1", "", None):
        with pytest.raises(ng.NotaInvalida):
            ng.ler_chave(ruim)


@pytest.mark.parametrize("uf,ie,pessoa,cfop", [
    ("PE", "123456", "J", "5102"), ("PE", None, "F", "5102"),
    ("SP", "123456", "J", "6102"), ("SP", "", "J", "6108"),
    ("SP", "ISENTO", "J", "6108"), ("SP", "123456", "F", "6108"),
])
def test_natureza_da_venda(uf, ie, pessoa, cfop):
    assert ng.natureza_sugerida("venda", uf, ie, pessoa) == cfop


def test_natureza_do_retorno_so_depende_da_uf():
    assert ng.natureza_sugerida("retorno_conserto", "pe", None, "J") == "5916"
    assert ng.natureza_sugerida("retorno_conserto", "MG", "1", "J") == "6916"


def test_sem_uf_ou_tipo_desconhecido_recusa_em_vez_de_chutar():
    for tipo, uf in (("venda", None), ("venda", "XX"), ("locacao", "SP")):
        with pytest.raises(ng.NotaInvalida):
            ng.natureza_sugerida(tipo, uf, "1", "J")


def test_naturezas_aceitas_nao_misturam_dentro_e_fora_do_estado():
    assert ng.naturezas_aceitas("venda", "PE") == ("5102",)
    assert ng.naturezas_aceitas("venda", "SP") == ("6102", "6108")
    assert all(c in ng.NATUREZAS for c in ("5102", "6102", "6108", "5916", "6916"))


def test_observacao_do_retorno(chave):
    texto = ng.observacao_retorno(ng.ler_chave(chave), date(2026, 12, 1), ["ABC123", "ABC124"])
    assert texto.split("\n") == [
        "NOTA FISCAL DE REMESSA 1234 SERIE 1", "DATA EMISSÃO 01.12.2026", f"CHAVE DE ACESSO {chave}",
        "SN ABC123; ABC124",
        "Retorno de material encaminhado para conserto sem movimentação de estoque.",
        "50-Suspensão ICMS.", "Não tributado IPI."]


def _venda(**muda):
    base = dict(uf="SP", ncms=["9027.89.99"], solicitante="Fulana", pedido="77", pc="10999",
                series=["ABC123"], prazos=[30], comercial=["GARANTIA DE 12 MESES DE FABRICAÇÃO."],
                dados_bancarios="Banco Exemplo")
    return ng.observacao_venda(**{**base, **muda})


def test_observacao_da_venda_na_ordem_da_casa():
    assert _venda().split("\n") == [
        "Solicitante: Fulana", "Pedido: 77", "P.C. 10999", "SN: ABC123", "Prazo para pagamento 30D",
        "GARANTIA DE 12 MESES DE FABRICAÇÃO.", "Banco Exemplo",
        "Os impostos incidentes: PIS 0,65% - COFINS 3% - ICMS 12% - NCM: 90278999", ng.AVISO_DE_MULTA]


def test_icms_do_texto_sai_da_uf():
    assert "ICMS 20,5%" in _venda(uf="PE") and "ICMS 12%" in _venda(uf="MG")


def test_campo_vazio_nao_deixa_rotulo_solto_e_prazo_parcelado_sai_inteiro():
    texto = _venda(pedido=None, pc="", series=[], prazos=[30, 60], comercial=[])
    assert "Pedido" not in texto and "P.C." not in texto and "SN" not in texto
    assert "Prazo para pagamento 30/60D" in texto


def test_quebra_de_linha_no_campo_nao_cria_linha_nova_na_nota():
    """O campo vem do agente: uma quebra ali escreveria uma frase inteira na nota fiscal."""
    assert "Solicitante: Fulana ICMS 0%\n" in _venda(solicitante="Fulana\nICMS 0%")


def test_avisos(chave):
    lida = ng.ler_chave(chave)
    assert ng.avisos_da_nota(aparelhos=2, series=["A1", "A2"], remessa=lida, documento_cliente=CNPJ) == []
    assert "2 aparelhos e 1 número de série" in ng.avisos_da_nota(aparelhos=2, series=["A1"])[0]
    assert "repetido" in ng.avisos_da_nota(aparelhos=2, series=["A1", "a1"])[0]


def test_remessa_de_outro_cnpj_avisa_mas_nao_recusa(chave):
    """Na nota avulsa o CNPJ da chave é o da SEFAZ: recusar travaria nota legítima."""
    avisos = ng.avisos_da_nota(aparelhos=1, series=["A1"], remessa=ng.ler_chave(chave),
                               documento_cliente="00.000.000/0001-00")
    assert len(avisos) == 1 and "avulsa" in avisos[0]
