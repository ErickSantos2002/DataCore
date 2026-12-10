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


def mov(id: str, data: date, valor: int, documento: str | None = DOC, lado: str = "receber",
        natureza: str | None = None):
    return Movimento(id=id, data=data, centavos=valor, documento=documento, lado=lado, natureza=natureza)


def pago(id: int, liquidacao: date, valor: int, documento: str | None = DOC, lado: str = "receber",
         categoria: str | None = None):
    return Titulo(
        id=id, lado=lado, documento=documento, centavos=valor, situacao="pago",
        emissao=liquidacao - timedelta(days=30), vencimento=liquidacao, liquidacao=liquidacao,
        categoria=categoria,
    )


_PADRAO = date.min  # sentinela: emissão 30 dias antes do vencimento


def aberto(
    id: int, vencimento: date, valor: int, documento: str | None = DOC,
    lado: str = "receber", emissao: date | None = _PADRAO, categoria: str | None = None,
):
    if emissao == _PADRAO:
        emissao = vencimento - timedelta(days=30)
    return Titulo(
        id=id, lado=lado, documento=documento, centavos=valor, situacao="aberto",
        emissao=emissao, vencimento=vencimento, liquidacao=None, categoria=categoria,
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


def test_r2_mais_de_vinte_candidatos_nao_tenta_soma():
    # {50,150} e {60,140} empatam; o 140 tem o maior id e cairia num corte de 20,
    # deixando só {50,150} e casando forte. Com 21 candidatos, nada casa.
    enchimento = [aberto(i, D, 18100 + i * 100) for i in range(1, 18)]  # 181..197, sem par
    titulos = enchimento + [aberto(50, D, 5000), aberto(51, D, 15000), aberto(52, D, 6000), aberto(99, D, 14000)]
    assert len(titulos) == 21
    assert conciliar([mov("m1", D, 20000)], titulos) == []


def test_r2_ignora_titulo_sem_valor():
    # O título de valor zero geraria uma segunda combinação {1,2,3} empatada.
    titulos = [aberto(1, D, 10000), aberto(2, D, 20000), aberto(3, D, 0)]
    r = conciliar([mov("m1", D, 30000)], titulos)
    assert pares(r) == [("m1", 1, "R2", "forte"), ("m1", 2, "R2", "forte")]
    negativo = [aberto(1, D, 10000), aberto(2, D, 25000), aberto(3, D, -5000)]
    assert conciliar([mov("m1", D, 30000)], negativo) == []


def test_p2_documentos_diferentes_nao_casa():
    m = mov("m1", D, 10000, documento=OUTRO, lado="pagar")
    assert conciliar([m], [pago(1, D, 10000, documento="55444333000122", lado="pagar")]) == []


def test_movimento_com_documento_sem_titulo_no_r1_nao_cai_no_r3():
    assert conciliar([mov("m1", D, 10000, documento=DOC)], [aberto(1, D, 10000, documento=OUTRO)]) == []


def test_titulo_pago_sem_liquidacao_nao_casa():
    t = Titulo(id=1, lado="receber", documento=DOC, centavos=10000, situacao="pago",
               emissao=dia(-10), vencimento=D, liquidacao=None)
    assert conciliar([mov("m1", D, 10000)], [t]) == []
    assert conciliar([mov("m1", D, 10000, documento=None)], [t]) == []
    tp = Titulo(id=1, lado="pagar", documento=None, centavos=10000, situacao="pago",
                emissao=dia(-10), vencimento=D, liquidacao=None)
    assert conciliar([mov("m1", D, 10000, lado="pagar")], [tp]) == []


def test_centavos_arredonda():
    assert centavos(Decimal("10.005")) == 1001
    assert centavos(Decimal("10.004")) == 1000
    assert centavos(10.005) == 1001
    assert centavos(Decimal("0.1") + Decimal("0.2")) == 30
    assert centavos(0) == 0


# ---------- P3 (imposto) e P4 (lote de folha) ----------

def test_p3_casa_imposto_sem_documento_no_titulo():
    m = mov("m1", dia(0), 150000, documento=OUTRO, lado="pagar", natureza="imposto")
    t = pago(1, dia(1), 150000, documento=None, lado="pagar", categoria="7.4 - ICMS")
    assert pares(conciliar([m], [t])) == [("m1", 1, "P3", "forte")]


def test_p3_nao_casa_dois_titulos_iguais_na_mesma_distancia():
    m = mov("m1", dia(0), 150000, documento=None, lado="pagar", natureza="imposto")
    a = pago(1, dia(1), 150000, documento=None, lado="pagar", categoria="8.1 - IRPJ")
    b = pago(2, dia(-1), 150000, documento=None, lado="pagar", categoria="8.3 - CSLL")
    assert conciliar([m], [a, b]) == []  # P2 também exige candidato único


def test_p3_nao_casa_movimento_de_fornecedor_com_titulo_de_imposto():
    m = mov("m1", dia(0), 150000, documento=OUTRO, lado="pagar", natureza="fornecedor")
    t = pago(1, dia(0), 150000, documento=None, lado="pagar", categoria="7.1 - COFINS")
    assert [c.criterio for c in conciliar([m], [t])] == ["P2"]  # segue provável, não P3


def test_p3_nao_casa_titulo_que_nao_e_imposto():
    m = mov("m1", dia(0), 150000, documento=None, lado="pagar", natureza="imposto")
    t = pago(1, dia(0), 150000, documento=None, lado="pagar", categoria="3.7 - Prestador PJ")
    assert [c.criterio for c in conciliar([m], [t])] == ["P2"]


def test_p3_aceita_titulo_aberto_pela_janela_do_p1():
    m = mov("m1", dia(0), 150000, documento=None, lado="pagar", natureza="imposto")
    t = aberto(1, dia(3), 150000, documento=None, lado="pagar", categoria="1.6 - FGTS")
    assert pares(conciliar([m], [t])) == [("m1", 1, "P3", "forte")]


def test_p4_casa_lote_exato_de_salarios():
    m = mov("m1", dia(0), 300000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(i, dia(0), v, documento=f"0000000000{i}", lado="pagar", categoria="1.3 - Salário")
          for i, v in ((1, 100000), (2, 120000), (3, 80000))]
    r = conciliar([m], ts)
    assert [(c.titulo_id, c.criterio, c.forca) for c in r] == [(1, "P4", "forte"), (2, "P4", "forte"), (3, "P4", "forte")]
    assert len({c.grupo for c in r}) == 1 and r[0].grupo is not None


def test_p4_nao_casa_lote_com_diferenca():
    m = mov("m1", dia(0), 300000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 100000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(0), 190000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert [c for c in conciliar([m], ts) if c.criterio == "P4"] == []


def test_p4_nao_pega_salario_ja_casado_por_cpf():
    cpf = "12345678901"
    pix = mov("pix", dia(0), 50000, documento=cpf, lado="pagar", natureza="folha")
    lote = mov("lote", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 50000, documento=cpf, lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(0), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(3, dia(0), 40000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert pares(conciliar([pix, lote], ts)) == [
        ("pix", 1, "P1", "forte"), ("lote", 2, "P4", "forte"), ("lote", 3, "P4", "forte")]


def test_p4_usa_vencimento_do_titulo_aberto():
    m = mov("m1", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    ts = [aberto(1, dia(1), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          aberto(2, dia(1), 40000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert pares(conciliar([m], ts)) == [("m1", 1, "P4", "forte"), ("m1", 2, "P4", "forte")]


def test_p4_ignora_salario_fora_da_janela():
    m = mov("m1", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(2), 40000, documento=None, lado="pagar", categoria="1.3 - Salário")]  # +2 > +1: o lote não fecha
    assert conciliar([m], ts) == []


def test_p4_nao_casa_dois_debitos_de_folha_proximos():
    a = mov("a", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    b = mov("b", dia(3), 50000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"), pago(2, dia(0), 40000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(3, dia(3), 30000, documento=None, lado="pagar", categoria="1.3 - Salário"), pago(4, dia(3), 20000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert conciliar([a, b], ts) == []


def test_p4_ignora_debito_com_documento():
    m = mov("m1", dia(0), 100000, documento="12345678901", lado="pagar", natureza="folha")
    t = pago(1, dia(0), 100000, documento="10987654321", lado="pagar", categoria="1.3 - Salário")
    assert [c for c in conciliar([m], [t]) if c.criterio == "P4"] == []


def test_p4_janela_inclui_menos_dois_e_exclui_menos_tres():
    m = mov("m1", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    dentro = [pago(1, dia(-2), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"), pago(2, dia(-2), 40000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    fora = [pago(3, dia(-3), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"), pago(4, dia(-3), 40000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert pares(conciliar([m], dentro)) == [("m1", 1, "P4", "forte"), ("m1", 2, "P4", "forte")]
    assert conciliar([m], fora) == []


def test_p4_casa_dois_debitos_de_folha_a_quatro_dias():
    a = mov("a", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    b = mov("b", dia(4), 50000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"), pago(2, dia(0), 40000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(3, dia(4), 30000, documento=None, lado="pagar", categoria="1.3 - Salário"), pago(4, dia(4), 20000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    assert pares(conciliar([a, b], ts)) == [
        ("a", 1, "P4", "forte"), ("a", 2, "P4", "forte"), ("b", 3, "P4", "forte"), ("b", 4, "P4", "forte")]


def test_p4_categoria_parecida_nao_e_folha():
    m = mov("m1", dia(0), 100000, documento=None, lado="pagar", natureza="folha")
    ts = [pago(1, dia(0), 60000, documento=None, lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(0), 40000, documento=None, lado="pagar", categoria="1.30 - Outro")]
    assert conciliar([m], ts) == []


def test_p3_nao_casa_dois_debitos_iguais_proximos():
    a = mov("a", dia(0), 150000, documento=None, lado="pagar", natureza="imposto")
    b = mov("b", dia(1), 150000, documento=None, lado="pagar", natureza="imposto")
    t = pago(1, dia(0), 150000, documento=None, lado="pagar", categoria="7.4 - ICMS")
    assert conciliar([a, b], [t]) == []


def test_p4_soma_depois_do_p2_tirar_salario_individual():
    lote = mov("lote", dia(0), 300000, documento=None, lado="pagar", natureza="folha")
    pix = mov("pix", dia(0), 50000, documento=None, lado="pagar", natureza="fornecedor")
    ts = [pago(1, dia(0), 100000, documento="11111111111", lado="pagar", categoria="1.3 - Salário"),
          pago(2, dia(0), 200000, documento="22222222222", lado="pagar", categoria="1.3 - Salário"),
          pago(3, dia(0), 50000, documento=None, lado="pagar", categoria="1.3 - Salário")]
    r = conciliar([lote, pix], ts)
    assert [(c.transacao_id, c.titulo_id, c.criterio, c.forca) for c in r] == [
        ("pix", 3, "P2", "provavel"), ("lote", 1, "P4", "forte"), ("lote", 2, "P4", "forte")]


# ---------- P2 só casa tarifa com título de tarifa bancária (9.3) ----------

def test_p2_casa_tarifa_com_titulo_9_3_de_mesmo_valor_e_data():
    m = mov("m1", dia(0), 4500, documento=None, lado="pagar", natureza="tarifa")
    t = pago(1, dia(0), 4500, documento=None, lado="pagar", categoria="9.3 - Tarifas Bancárias")
    assert pares(conciliar([m], [t])) == [("m1", 1, "P2", "provavel")]


def test_p2_nao_casa_tarifa_com_titulo_de_outra_categoria():
    m = mov("m1", dia(0), 4500, documento=None, lado="pagar", natureza="tarifa")
    t = pago(1, dia(0), 4500, documento=None, lado="pagar", categoria="3.7 - Prestador PJ")
    assert conciliar([m], [t]) == []


def test_p2_nao_casa_tarifa_com_titulo_sem_categoria():
    m = mov("m1", dia(0), 4500, documento=None, lado="pagar", natureza="tarifa")
    t = pago(1, dia(0), 4500, documento=None, lado="pagar")
    assert conciliar([m], [t]) == []


def test_p2_nao_casa_tarifa_com_categoria_9_30():
    m = mov("m1", dia(0), 4500, documento=None, lado="pagar", natureza="tarifa")
    t = pago(1, dia(0), 4500, documento=None, lado="pagar", categoria="9.30 - Outra")
    assert conciliar([m], [t]) == []


def test_p2_segue_casando_saida_de_natureza_outros():
    m = mov("m1", dia(0), 4500, documento=None, lado="pagar", natureza="outros")
    t = pago(1, dia(0), 4500, documento=None, lado="pagar")
    assert pares(conciliar([m], [t])) == [("m1", 1, "P2", "provavel")]
