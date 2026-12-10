"""Regra pura de casamento extrato bancário x títulos do Tiny. Sem banco, sem I/O.

Princípio: um casamento errado apresentado como certo é a pior falha possível.
Na dúvida, não casa.

Passos, nesta ordem (cada um só vê o que ficou sem par nos anteriores):
- entradas x títulos a receber: R1, R1R, R2, R2R (fortes), R3 (provável);
- saídas x títulos a pagar: P1, P1R, P3 (imposto, só com um candidato de cada lado) (fortes), P2 (provável),
  P4 (lote de folha, forte; depois do P2, que tira os salários pagos por PIX).

A saída segue a ordem dos passos; dentro de cada passo, por
(transacao_id, titulo_id). Spec: docs/superpowers/specs/2026-12-07-conciliacao-design.md.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations

TOLERANCIA_CENTAVOS = 1
MAX_CANDIDATOS_SOMA = 20
TAMANHOS_SOMA = range(2, 7)  # de 2 a 6 títulos
PREFIXOS_IMPOSTO = ("7.", "8.", "1.6", "6.7")  # categorias de título de imposto
PREFIXO_FOLHA = "1.3"  # categoria de título de salário
JANELA_FOLHA = (-2, 1)  # dias da referência do título em relação ao débito do lote
DISTANCIA_FOLHA_PROXIMA = 3  # dois débitos de folha a até 3 dias: ambíguo, não casa
NATUREZA_IMPOSTO = "imposto"
NATUREZA_FOLHA = "folha"
NATUREZA_TARIFA = "tarifa"
PREFIXO_TARIFA = "9.3"  # categoria de título de tarifa bancária


@dataclass(frozen=True)
class Movimento:
    id: str
    data: date
    centavos: int  # sempre positivo
    documento: str | None  # só dígitos
    lado: str  # "receber" (entrada) | "pagar" (saída)
    natureza: str | None = None  # "imposto", "folha", "tarifa"... (só o lado pagar usa)


@dataclass(frozen=True)
class Titulo:
    id: int
    lado: str
    documento: str | None
    centavos: int
    situacao: str  # "pago" ou outro (= aberto)
    emissao: date | None
    vencimento: date
    liquidacao: date | None
    categoria: str | None = None  # categoria do Tiny, ex.: "7.4 - ICMS"


@dataclass(frozen=True)
class Casamento:
    transacao_id: str
    lado: str
    titulo_id: int
    forca: str  # "forte" | "provavel"
    criterio: str  # R1 R1R R2 R2R R3 P1 P1R P3 P2 P4
    grupo: int | None  # mesmo número para os títulos de um R2/R2R/P4


def centavos(valor) -> int:
    """Decimal/float/int em reais -> centavos inteiros, meio para cima."""
    if not isinstance(valor, Decimal):
        valor = Decimal(str(valor))
    return int((valor * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# ---------- janelas ----------

def _distancia(m: Movimento, t: Titulo) -> int | None:
    """Dias entre o movimento e a data de referência do título; None se não há
    referência (pago sem liquidação), e aí o título não é candidato."""
    referencia = t.liquidacao if t.situacao == "pago" else t.vencimento
    if referencia is None:
        return None
    return abs((m.data - referencia).days)


def _janela_receber(m: Movimento, t: Titulo) -> bool:
    """R1, R1R, R2, R2R."""
    if t.situacao == "pago":
        return t.liquidacao is not None and abs((m.data - t.liquidacao).days) <= 5
    if t.emissao is not None and m.data < t.emissao:
        return False
    return (m.data - t.vencimento).days <= 60


def _janela_cinco_dias(m: Movimento, t: Titulo) -> bool:
    """R3."""
    return _janela_fixa(m, t, 5)


def _janela_p1(m: Movimento, t: Titulo) -> bool:
    if t.situacao == "pago":
        return t.liquidacao is not None and abs((m.data - t.liquidacao).days) <= 5
    return -5 <= (m.data - t.vencimento).days <= 30


def _janela_tres_dias(m: Movimento, t: Titulo) -> bool:
    """P2."""
    return _janela_fixa(m, t, 3)


def _janela_fixa(m: Movimento, t: Titulo, dias: int) -> bool:
    if t.situacao == "pago":
        return t.liquidacao is not None and abs((m.data - t.liquidacao).days) <= dias
    return abs((m.data - t.vencimento).days) <= dias


# ---------- documento ----------

def _doc_igual(m: Movimento, t: Titulo) -> bool:
    return bool(m.documento) and m.documento == t.documento


def _doc_raiz(m: Movimento, t: Titulo) -> bool:
    a, b = m.documento or "", t.documento or ""
    return len(a) == 14 and len(b) == 14 and a != b and a[:8] == b[:8]


def _sem_doc(m: Movimento, t: Titulo) -> bool:
    return not m.documento


def _doc_nao_conflita(m: Movimento, t: Titulo) -> bool:
    """P2: documento não pesa, mas dois documentos diferentes desmentem o par."""
    return not (m.documento and t.documento and m.documento != t.documento)


def _p2_doc(m: Movimento, t: Titulo) -> bool:
    """P2: tarifa bancária só casa com título de tarifa bancária (9.3), que o Financeiro
    lança uma a uma; com título de outra categoria, valor e data iguais são coincidência."""
    if m.natureza == NATUREZA_TARIFA and not _categoria_tem_prefixo(t.categoria, PREFIXO_TARIFA):
        return False
    return _doc_nao_conflita(m, t)


def _categoria_tem_prefixo(categoria: str | None, prefixos) -> bool:
    """Casa pelo código da categoria (o trecho antes do primeiro espaço): código igual
    ao prefixo ou filho dele ("1.3" casa "1.3" e "1.3.1", não "1.30"). Prefixo que já
    termina em ponto ("7.") vale como início de código."""
    codigo = (categoria or "").split(" ")[0]
    if isinstance(prefixos, str):
        prefixos = (prefixos,)
    return any(
        codigo.startswith(p) if p.endswith(".") else codigo == p or codigo.startswith(p + ".")
        for p in prefixos
    )


def _referencia(t: Titulo) -> date | None:
    return t.liquidacao if t.situacao == "pago" else t.vencimento


def _eh_imposto(m: Movimento, t: Titulo) -> bool:
    return m.natureza == NATUREZA_IMPOSTO and _categoria_tem_prefixo(t.categoria, PREFIXOS_IMPOSTO)


def _imposto_sem_conflito(m: Movimento, t: Titulo) -> bool:
    """P3: movimento de imposto x título de categoria de imposto, sem documento conflitante."""
    return _eh_imposto(m, t) and _doc_nao_conflita(m, t)


def _valor_igual(a: int, b: int) -> bool:
    return abs(a - b) <= TOLERANCIA_CENTAVOS


# ---------- atribuição ----------

def _candidatos(movs, tits, doc_ok, janela_ok):
    """Pares (movimento, título, distância) com documento, valor e janela ok."""
    return [
        (m, t, _distancia(m, t))
        for m in movs
        for t in tits
        if doc_ok(m, t)
        and _valor_igual(m.centavos, t.centavos)
        and _distancia(m, t) is not None
        and janela_ok(m, t)
    ]


def _um_para_um_forte(movs, tits, doc_ok, janela_ok):
    """Casa o par quando cada lado é o único candidato de menor distância do outro.
    Repete até não mudar: um par casado sai e pode desfazer empates restantes."""
    pares = _candidatos(movs, tits, doc_ok, janela_ok)
    casados = []
    while True:
        melhor_do_mov = _melhor_unico(pares, chave=lambda p: p[0].id, outro=lambda p: p[1].id)
        melhor_do_tit = _melhor_unico(pares, chave=lambda p: p[1].id, outro=lambda p: p[0].id)
        novos = [
            (m_id, t_id)
            for m_id, t_id in melhor_do_mov.items()
            if t_id is not None and melhor_do_tit.get(t_id) == m_id
        ]
        if not novos:
            return casados
        casados.extend(novos)
        usados_m = {m for m, _ in novos}
        usados_t = {t for _, t in novos}
        pares = [p for p in pares if p[0].id not in usados_m and p[1].id not in usados_t]


def _melhor_unico(pares, chave, outro):
    """chave -> id do outro lado de menor distância, ou None se a menor empata."""
    por_chave = defaultdict(list)
    for p in pares:
        por_chave[chave(p)].append(p)
    resultado = {}
    for k, lista in por_chave.items():
        menor = min(p[2] for p in lista)
        no_menor = {outro(p) for p in lista if p[2] == menor}
        resultado[k] = next(iter(no_menor)) if len(no_menor) == 1 else None
    return resultado


def _provavel_unico(movs, tits, doc_ok, janela_ok):
    """Casa só se o movimento tem um único título candidato e vice-versa."""
    pares = _candidatos(movs, tits, doc_ok, janela_ok)
    por_mov, por_tit = defaultdict(set), defaultdict(set)
    for m, t, _ in pares:
        por_mov[m.id].add(t.id)
        por_tit[t.id].add(m.id)
    return [
        (m_id, next(iter(ts)))
        for m_id, ts in por_mov.items()
        if len(ts) == 1 and por_tit[next(iter(ts))] == {m_id}
    ]


def _soma(movs, tits, doc_ok, janela_ok):
    """Um movimento paga de 2 a 6 títulos: a soma tem que bater. Com mais de
    MAX_CANDIDATOS_SOMA candidatos na janela, o movimento fica sem soma.
    Devolve [(mov_id, [tit_id, ...])] na ordem (data, id) dos movimentos."""
    livres = {t.id: t for t in tits}
    casados = []
    for m in sorted(movs, key=lambda x: (x.data, x.id)):
        cands = [
            t for t in livres.values()
            if doc_ok(m, t)
            and 0 < t.centavos < m.centavos
            and _distancia(m, t) is not None
            and janela_ok(m, t)
        ]
        if len(cands) > MAX_CANDIDATOS_SOMA:
            continue  # cortar a lista poderia esconder um empate: não tenta
        cands.sort(key=lambda t: (_distancia(m, t), t.id))
        achadas = []  # (soma das distâncias, ids)
        for n in TAMANHOS_SOMA:
            for combo in combinations(cands, n):
                if _valor_igual(sum(t.centavos for t in combo), m.centavos):
                    achadas.append((sum(_distancia(m, t) for t in combo), [t.id for t in combo]))
        if not achadas:
            continue
        achadas.sort(key=lambda a: a[0])
        if len(achadas) > 1 and achadas[0][0] == achadas[1][0]:
            continue  # empate: não casa
        ids = sorted(achadas[0][1])
        casados.append((m.id, ids))
        for t_id in ids:
            del livres[t_id]
    return casados


def _lote_de_folha(movs, tits):
    """Um débito de folha paga vários salários de uma vez: a soma de todos os títulos
    de salário na janela tem que bater. Dois débitos de folha a até
    DISTANCIA_FOLHA_PROXIMA dias dividiriam os mesmos salários: ficam os dois sem par.
    Só entra débito sem documento: débito com CPF é pagamento individual, não lote.
    Devolve [(mov_id, [tit_id, ...])] na ordem (data, id) dos movimentos."""
    folha = sorted(
        (m for m in movs if m.natureza == NATUREZA_FOLHA and not m.documento),
        key=lambda x: (x.data, x.id),
    )
    livres = {
        t.id: t for t in tits
        if _categoria_tem_prefixo(t.categoria, PREFIXO_FOLHA) and _referencia(t) is not None
    }
    casados = []
    for m in folha:
        if any(o.id != m.id and abs((o.data - m.data).days) <= DISTANCIA_FOLHA_PROXIMA for o in folha):
            continue
        cands = [
            t for t in livres.values()
            if JANELA_FOLHA[0] <= (_referencia(t) - m.data).days <= JANELA_FOLHA[1]
        ]
        if cands and _valor_igual(sum(t.centavos for t in cands), m.centavos):
            ids = sorted(t.id for t in cands)
            casados.append((m.id, ids))
            for t_id in ids:
                del livres[t_id]
    return casados


# ---------- orquestração ----------

_PASSOS = [
    # (critério, lado, força, modo, documento, janela)
    ("R1", "receber", "forte", "um", _doc_igual, _janela_receber),
    ("R1R", "receber", "forte", "um", _doc_raiz, _janela_receber),
    ("R2", "receber", "forte", "soma", _doc_igual, _janela_receber),
    ("R2R", "receber", "forte", "soma", _doc_raiz, _janela_receber),
    ("R3", "receber", "provavel", "unico", _sem_doc, _janela_cinco_dias),
    ("P1", "pagar", "forte", "um", _doc_igual, _janela_p1),
    ("P1R", "pagar", "forte", "um", _doc_raiz, _janela_p1),
    ("P3", "pagar", "forte", "unico", _imposto_sem_conflito, _janela_p1),
    ("P2", "pagar", "provavel", "unico", _p2_doc, _janela_tres_dias),
    ("P4", "pagar", "forte", "lote", None, None),
]


def conciliar(movimentos: list[Movimento], titulos: list[Titulo]) -> list[Casamento]:
    resultado: list[Casamento] = []
    usados_m: set[str] = set()
    usados_t: set[tuple[str, int]] = set()  # (lado, id): ids de tabelas diferentes podem coincidir
    grupo = 0
    for criterio, lado, forca, modo, doc_ok, janela_ok in _PASSOS:
        movs = [m for m in movimentos if m.lado == lado and m.id not in usados_m]
        tits = [t for t in titulos if t.lado == lado and (lado, t.id) not in usados_t]
        if modo in ("soma", "lote"):
            novos = []
            grupos = _soma(movs, tits, doc_ok, janela_ok) if modo == "soma" else _lote_de_folha(movs, tits)
            for m_id, ids in grupos:
                grupo += 1
                novos.extend((m_id, t_id, grupo) for t_id in ids)
        else:
            atribuir = _um_para_um_forte if modo == "um" else _provavel_unico
            novos = [(m_id, t_id, None) for m_id, t_id in atribuir(movs, tits, doc_ok, janela_ok)]
        for m_id, t_id, g in sorted(novos, key=lambda x: (x[0], x[1])):
            usados_m.add(m_id)
            usados_t.add((lado, t_id))
            resultado.append(Casamento(m_id, lado, t_id, forca, criterio, g))
    return resultado
