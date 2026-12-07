"""Regra pura de casamento extrato x títulos do Tiny (app/core/conciliacao.py).

Dados fictícios. Na dúvida, não casa: cada teste afirma a lista exata devolvida.
"""
from datetime import date, timedelta
from decimal import Decimal

from app.core.conciliacao import Movimento, Titulo, centavos, conciliar

D = date(2026, 6, 10)
DOC = "11222333000189"
FILIAL = "11222333000270"
OUTRO = "99888777000166"


def dia(n: int) -> date:
    return D + timedelta(days=n)


def mov(id, data, valor, documento=DOC, lado="receber"):
    return Movimento(id=id, data=data, centavos=valor, documento=documento, lado=lado)


def pago(id, liquidacao, valor, documento=DOC, lado="receber"):
    return Titulo(
        id=id, lado=lado, documento=documento, centavos=valor, situacao="pago",
        emissao=liquidacao - timedelta(days=30), vencimento=liquidacao, liquidacao=liquidacao,
    )


def aberto(id, vencimento, valor, documento=DOC, lado="receber", emissao="padrao"):
    if emissao == "padrao":
        emissao = vencimento - timedelta(days=30)
    return Titulo(
        id=id, lado=lado, documento=documento, centavos=valor, situacao="aberto",
        emissao=emissao, vencimento=vencimento, liquidacao=None,
    )


def pares(casamentos):
    return [(c.transacao_id, c.titulo_id, c.criterio, c.forca) for c in casamentos]


def test_r1_casa_mesmo_documento_valor_e_data():
    r = conciliar([mov("m1", dia(2), 10000)], [pago(1, D, 10000)])
    assert pares(r) == [("m1", 1, "R1", "forte")]
    assert r[0].lado == "receber" and r[0].grupo is None


def test_r1_fora_da_janela_nao_casa():
    assert conciliar([mov("m1", dia(6), 10000)], [pago(1, D, 10000)]) == []


def test_r1_tolera_um_centavo():
    r = conciliar([mov("m1", D, 10001)], [pago(1, D, 10000)])
    assert pares(r) == [("m1", 1, "R1", "forte")]
    assert conciliar([mov("m1", D, 10002)], [pago(1, D, 10000)]) == []


def test_r1r_casa_filial_pela_raiz():
    r = conciliar([mov("m1", D, 10000, documento=DOC)], [pago(1, D, 10000, documento=FILIAL)])
    assert pares(r) == [("m1", 1, "R1R", "forte")]


def test_raiz_exige_quatorze_digitos():
    # CPF (11 dígitos) com os mesmos 8 primeiros não é raiz de CNPJ.
    r = conciliar([mov("m1", D, 10000, documento="11222333000")], [pago(1, D, 10000, documento="11222333444")])
    assert r == []


def test_r1_vem_antes_do_r1r():
    titulos = [pago(1, D, 10000, documento=DOC), pago(2, D, 10000, documento=FILIAL)]
    r = conciliar([mov("m1", D, 10000)], titulos)
    assert pares(r) == [("m1", 1, "R1", "forte")]


def test_r2_soma_de_tres_titulos():
    titulos = [aberto(1, D, 10000), aberto(2, D, 20000), aberto(3, D, 30000)]
    r = conciliar([mov("m1", D, 60000)], titulos)
    assert pares(r) == [
        ("m1", 1, "R2", "forte"),
        ("m1", 2, "R2", "forte"),
        ("m1", 3, "R2", "forte"),
    ]
    assert {c.grupo for c in r} == {1}


def test_r2_grupos_numerados_na_rodada():
    titulos = [
        aberto(1, D, 10000), aberto(2, D, 20000),
        aberto(3, D, 1000, documento=OUTRO), aberto(4, D, 2000, documento=OUTRO),
    ]
    movs = [mov("m1", D, 30000), mov("m2", dia(1), 3000, documento=OUTRO)]
    r = conciliar(movs, titulos)
    assert [(c.transacao_id, c.titulo_id, c.criterio, c.grupo) for c in r] == [
        ("m1", 1, "R2", 1), ("m1", 2, "R2", 1),
        ("m2", 3, "R2", 2), ("m2", 4, "R2", 2),
    ]


def test_r2_duas_combinacoes_empatadas_nao_casa():
    # {50,150} e {60,140}: as duas somam 200 e a soma das distâncias empata.
    titulos = [aberto(1, D, 5000), aberto(2, D, 15000), aberto(3, D, 6000), aberto(4, D, 14000)]
    assert conciliar([mov("m1", D, 20000)], titulos) == []


def test_r2_desempata_pela_menor_soma_de_distancias():
    titulos = [aberto(1, D, 5000), aberto(2, D, 15000), aberto(3, dia(-3), 6000), aberto(4, dia(-3), 14000)]
    r = conciliar([mov("m1", D, 20000)], titulos)
    assert pares(r) == [("m1", 1, "R2", "forte"), ("m1", 2, "R2", "forte")]


def test_r2_titulo_fora_da_janela_nao_entra():
    # título 2 está pago com liquidação 10 dias antes: fora da janela de 5 dias.
    titulos = [aberto(1, D, 10000), pago(2, dia(-10), 20000)]
    assert conciliar([mov("m1", D, 30000)], titulos) == []


def test_r2r_soma_pela_raiz():
    titulos = [aberto(1, D, 10000, documento=FILIAL), aberto(2, D, 20000, documento=FILIAL)]
    r = conciliar([mov("m1", D, 30000)], titulos)
    assert pares(r) == [("m1", 1, "R2R", "forte"), ("m1", 2, "R2R", "forte")]
    assert {c.grupo for c in r} == {1}


def test_r3_sem_documento_e_unico_casa_provavel():
    r = conciliar([mov("m1", dia(1), 10000, documento=None)], [aberto(1, D, 10000)])
    assert pares(r) == [("m1", 1, "R3", "provavel")]


def test_r3_fora_de_cinco_dias_nao_casa():
    assert conciliar([mov("m1", dia(6), 10000, documento=None)], [aberto(1, D, 10000)]) == []


def test_r3_dois_titulos_candidatos_nao_casa():
    titulos = [aberto(1, D, 10000), aberto(2, dia(1), 10000, documento=OUTRO)]
    assert conciliar([mov("m1", D, 10000, documento=None)], titulos) == []


def test_r3_dois_movimentos_para_um_titulo_nao_casa():
    movs = [mov("m1", D, 10000, documento=None), mov("m2", dia(1), 10000, documento=None)]
    assert conciliar(movs, [aberto(1, D, 10000)]) == []


def test_dois_pagamentos_iguais_casam_um_com_cada():
    titulos = [aberto(1, D, 10000), aberto(2, dia(7), 10000)]
    movs = [mov("m1", D, 10000), mov("m2", dia(7), 10000)]
    r = conciliar(movs, titulos)
    assert pares(r) == [("m1", 1, "R1", "forte"), ("m2", 2, "R1", "forte")]


def test_empate_de_distancia_nao_casa():
    titulos = [pago(1, D, 10000), pago(2, dia(4), 10000)]
    assert conciliar([mov("m1", dia(2), 10000)], titulos) == []


def test_empate_do_lado_do_titulo_nao_casa():
    movs = [mov("m1", dia(-2), 10000), mov("m2", dia(2), 10000)]
    assert conciliar(movs, [pago(1, D, 10000)]) == []


def test_p1_casa_saida_com_titulo_a_pagar():
    r = conciliar([mov("m1", dia(3), 10000, lado="pagar")], [aberto(1, D, 10000, lado="pagar")])
    assert pares(r) == [("m1", 1, "P1", "forte")]
    assert r[0].lado == "pagar"


def test_p1_aberto_janela_menos_cinco_mais_trinta():
    tit = [aberto(1, D, 10000, lado="pagar")]
    assert pares(conciliar([mov("m1", dia(30), 10000, lado="pagar")], tit)) == [("m1", 1, "P1", "forte")]
    assert pares(conciliar([mov("m1", dia(-5), 10000, lado="pagar")], tit)) == [("m1", 1, "P1", "forte")]
    assert conciliar([mov("m1", dia(31), 10000, lado="pagar")], tit) == []
    assert conciliar([mov("m1", dia(-6), 10000, lado="pagar")], tit) == []


def test_p1r_casa_pela_raiz():
    r = conciliar([mov("m1", D, 10000, lado="pagar")], [pago(1, D, 10000, documento=FILIAL, lado="pagar")])
    assert pares(r) == [("m1", 1, "P1R", "forte")]


def test_p2_ignora_documento_e_exige_unico():
    m = mov("m1", dia(2), 10000, documento=OUTRO, lado="pagar")
    r = conciliar([m], [pago(1, D, 10000, documento=None, lado="pagar")])
    assert pares(r) == [("m1", 1, "P2", "provavel")]
    dois = [pago(1, D, 10000, documento=None, lado="pagar"), pago(2, dia(1), 10000, documento=None, lado="pagar")]
    assert conciliar([m], dois) == []
    # P2 tem janela de 3 dias.
    assert conciliar([mov("m1", dia(4), 10000, documento=None, lado="pagar")],
                     [pago(1, D, 10000, documento=None, lado="pagar")]) == []


def test_entrada_nunca_casa_com_titulo_a_pagar():
    assert conciliar([mov("m1", D, 10000)], [pago(1, D, 10000, lado="pagar")]) == []
    assert conciliar([mov("m1", D, 10000, lado="pagar")], [pago(1, D, 10000)]) == []


def test_aberto_receber_aceita_ate_60_dias_depois_do_vencimento():
    tit = [aberto(1, D, 10000, emissao=dia(-10))]
    assert pares(conciliar([mov("m1", dia(60), 10000)], tit)) == [("m1", 1, "R1", "forte")]
    assert conciliar([mov("m1", dia(61), 10000)], tit) == []
    assert conciliar([mov("m1", dia(-11), 10000)], tit) == []
    sem_emissao = [aberto(1, D, 10000, emissao=None)]
    assert pares(conciliar([mov("m1", dia(-200), 10000)], sem_emissao)) == [("m1", 1, "R1", "forte")]


def test_parcial_conta_como_aberto():
    t = Titulo(id=1, lado="receber", documento=DOC, centavos=10000, situacao="parcial",
               emissao=dia(-10), vencimento=D, liquidacao=dia(-100))
    assert pares(conciliar([mov("m1", dia(40), 10000)], [t])) == [("m1", 1, "R1", "forte")]


def test_ordem_dos_passos_na_saida():
    titulos = [
        pago(1, D, 10000, documento=None, lado="pagar"),
        aberto(2, D, 5000, documento=None),
        pago(3, D, 7000),
    ]
    movs = [
        mov("a", D, 10000, documento=None, lado="pagar"),
        mov("b", D, 5000, documento=None),
        mov("c", D, 7000),
    ]
    assert [c.criterio for c in conciliar(movs, titulos)] == ["R1", "R3", "P2"]


def test_centavos_arredonda():
    assert centavos(Decimal("10.005")) == 1001
    assert centavos(Decimal("10.004")) == 1000
    assert centavos(10.005) == 1001
    assert centavos(Decimal("0.1") + Decimal("0.2")) == 30
    assert centavos(0) == 0
