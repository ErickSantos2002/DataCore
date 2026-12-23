"""Regras da nota de produto criada pelo Guardi (HS.OS). Puro: sem config, banco ou rede.

O padrão é o que o Financeiro já segue no Tiny, medido em 23/12/2026 nas notas de saída
autorizadas dos 12 meses anteriores. Retorno de conserto e venda são 92% delas; os outros
tipos ficam fora de propósito.

Quem escreve a observação é o servidor, nunca o agente: copiada à mão, ela dizia
"ICMS 12%" em nota de Pernambuco que calculava 20,5%.
Spec: HS.OS, `docs/superpowers/specs/2026-12-23-emitir-nota-pelo-guardi-design.md`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Optional, Sequence

UF_DA_EMPRESA = "PE"
UFS = frozenset("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split())

# O texto é o do cadastro do Tiny, letra por letra (inclusive o "recebido recebido" da 5916).
# A 6108 e a 5916 chegam cortadas na cópia do DataCore: a lista guarda o que se tem.
NATUREZAS = {
    "5102": "CFOP 5102 - Venda de mercadoria adquirida ou recebida de terceiros",
    "6102": "CFOP 6102 - Venda de mercadoria adquirida ou recebida de terceiros",
    "6108": "CFOP 6108 - Venda de mercadoria adquirida ou recebida de terceiros, destinada a",
    "5916": "CFOP 5916 - Retorno de mercadoria ou bem recebido recebido para conserto ou repa",
    "6916": "CFOP 6916 - Retorno de mercadoria ou bem recebido para conserto ou reparo",
}
_ACEITAS = {("venda", True): ("5102",), ("venda", False): ("6102", "6108"),
            ("retorno_conserto", True): ("5916",), ("retorno_conserto", False): ("6916",)}

AVISO_DE_MULTA = ("*O não pagamento da NF após o vencimento pode gerar multa de até 2% e juros de cerca "
                  "de 1% ao mês, conforme prática comum de mercado.*")
TEXTO_DO_RETORNO = ("Retorno de material encaminhado para conserto sem movimentação de estoque.",
                    "50-Suspensão ICMS.", "Não tributado IPI.")


class NotaInvalida(ValueError):
    """O pedido não vira nota; a mensagem vai para o agente explicar à pessoa."""


@dataclass(frozen=True)
class ChaveNota:
    chave: str
    ano: int
    mes: int
    cnpj: str
    modelo: str
    serie: int
    numero: int


def _digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def _linha(valor) -> str:
    """Uma linha só: o campo vem do agente e não pode abrir linha nova na nota."""
    return " ".join(str(valor or "").split())


def digito_da_chave(corpo: str) -> str:
    """Dígito verificador da chave de acesso: módulo 11, pesos 2 a 9 da direita."""
    soma = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(corpo)))
    resto = soma % 11
    return "0" if resto < 2 else str(11 - resto)


def ler_chave(texto: Optional[str]) -> ChaveNota:
    chave = _digitos(texto)
    if len(chave) != 44:
        raise NotaInvalida(f"a chave de acesso tem 44 números; veio com {len(chave)}")
    if digito_da_chave(chave[:43]) != chave[43]:
        raise NotaInvalida("a chave de acesso não confere: algum número está errado")
    return ChaveNota(chave=chave, ano=2000 + int(chave[2:4]), mes=int(chave[4:6]), cnpj=chave[6:20],
                     modelo=chave[20:22], serie=int(chave[22:25]), numero=int(chave[25:34]))


def _uf(uf: Optional[str]) -> str:
    limpa = str(uf or "").strip().upper()
    if limpa not in UFS:
        raise NotaInvalida("o cliente está sem estado (UF) no cadastro")
    return limpa


def naturezas_aceitas(tipo: str, uf: Optional[str]) -> tuple[str, ...]:
    chave = (tipo, _uf(uf) == UF_DA_EMPRESA)
    if chave not in _ACEITAS:
        raise NotaInvalida("tipo de nota ainda não liberado: só retorno de conserto e venda")
    return _ACEITAS[chave]


def natureza_sugerida(tipo: str, uf: Optional[str], ie: Optional[str], pessoa: Optional[str]) -> str:
    """O CFOP que a casa costuma usar. É sugestão: a pessoa pode trocar por outro dos aceitos."""
    aceitas = naturezas_aceitas(tipo, uf)
    contribuinte = bool(_digitos(ie)) and str(pessoa or "").strip().upper() != "F"
    return aceitas[0] if len(aceitas) == 1 or contribuinte else aceitas[1]


def observacao_retorno(remessa: ChaveNota, emissao: date, series: Sequence[str]) -> str:
    linhas = [f"NOTA FISCAL DE REMESSA {remessa.numero} SERIE {remessa.serie}",
              f"DATA EMISSÃO {emissao:%d.%m.%Y}", f"CHAVE DE ACESSO {remessa.chave}"]
    if series:
        linhas.append("SN " + "; ".join(_linha(s) for s in series))
    return "\n".join([*linhas, *TEXTO_DO_RETORNO])


def observacao_venda(*, uf: str, ncms: Sequence[str], solicitante: Optional[str] = None,
                     pedido: Optional[str] = None, pc: Optional[str] = None, series: Sequence[str] = (),
                     prazos: Sequence[int] = (), comercial: Sequence[str] = (),
                     dados_bancarios: Optional[str] = None) -> str:
    """Na ordem que a casa usa. Campo vazio não deixa o rótulo sozinho na nota."""
    icms = "20,5%" if _uf(uf) == UF_DA_EMPRESA else "12%"
    ncm = ", ".join(dict.fromkeys(_digitos(n) for n in ncms if _digitos(n)))
    linhas = [
        f"Solicitante: {_linha(solicitante)}" if _linha(solicitante) else "",
        f"Pedido: {_linha(pedido)}" if _linha(pedido) else "",
        f"P.C. {_linha(pc)}" if _linha(pc) else "",
        "SN: " + "; ".join(_linha(s) for s in series) if series else "",
        "Prazo para pagamento " + "/".join(str(int(p)) for p in prazos) + "D" if prazos else "",
        *(_linha(c) for c in comercial),
        _linha(dados_bancarios),
        f"Os impostos incidentes: PIS 0,65% - COFINS 3% - ICMS {icms}" + (f" - NCM: {ncm}" if ncm else ""),
        AVISO_DE_MULTA,
    ]
    return "\n".join(linha for linha in linhas if linha)


def avisos_da_nota(*, aparelhos: int, series: Sequence[str], remessa: Optional[ChaveNota] = None,
                   documento_cliente: Optional[str] = None) -> list[str]:
    """O que a pessoa precisa ler antes do clique. Aviso não trava."""
    avisos = []
    limpas = [_linha(s).upper() for s in series]
    if aparelhos != len(limpas):
        a = "aparelho" if aparelhos == 1 else "aparelhos"
        n = "número" if len(limpas) == 1 else "números"
        avisos.append(f"São {aparelhos} {a} e {len(limpas)} {n} de série.")
    if len(set(limpas)) < len(limpas):
        avisos.append("Há número de série repetido.")
    if remessa and _digitos(documento_cliente) != remessa.cnpj:
        avisos.append("A nota de remessa é de outro CNPJ. Pode ser nota avulsa ou de outra filial: confira.")
    return avisos
