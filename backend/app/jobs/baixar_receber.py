"""Baixa no Tiny das contas a receber casadas com o extrato (botão da aba Conciliação).

    python -m app.jobs.baixar_receber --pedido 42

Atende um pedido `baixar_receber` da fila (`operacao.pedidos_atualizacao`), cujos
`parametros` trazem os títulos marcados na tela. Quem pega e fecha o pedido, e depois
roda `extrair_contas --so-reconferir`, é o `deploy/atender-baixar-receber.sh`.

Uma baixa no Tiny não se desfaz pela API, e uma baixa dupla vira recebimento em dobro no
caixa. Por isso, para cada título:

1. a elegibilidade é **recalculada** (`elegiveis` com os ids do pedido): entre a prévia e
   o job o título pode ter sido pago, editado ou recasado;
2. o título é **relido no Tiny** logo antes do POST: o banco é a foto da última carga, e
   alguém pode ter dado a baixa à mão no Tiny nesse meio-tempo;
3. resposta perdida no POST (timeout, rede) **não** é repetida às cegas: relê, e só tenta
   de novo se o Tiny ainda mostrar a conta aberta.

Cada tentativa vira uma linha em `operacao.baixas_tiny`, gravada e commitada título a
título: se o job morrer no meio, o que já foi baixado está registrado. O índice único
parcial da 024 é a última trava contra duas linhas `baixado` do mesmo título.

Códigos de saída: 0 só `baixado`/`ja_pago_no_tiny`; 4 algum `divergente` ou `erro` (o
pedido fecha como sucesso com aviso); 1 sem token ou pedido sem títulos.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from decimal import Decimal
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.baixa_tiny import Elegivel, elegiveis
from app.core.config import settings
from app.models.database import SessionLocal, engine
from app.services import pedidos_atualizacao
from app.services.execucao import registrar_execucao
from app.services.tiny_api import (TinyAPI, TinyConexaoPerdida, TinyJaPago,
                                   TinyNaoLocalizado, historico_da_baixa)
from app.services.tiny_contas import _num, _txt

logger = logging.getLogger("baixar_receber")

RESULTADOS = ("baixado", "ja_pago_no_tiny", "divergente", "erro")

# Como o extrator grava a situação da conta (`tiny_contas.normalizar_conta`). Em 15/12 o
# banco tinha só aberto, pago, parcial e cancelada; `recebido` entra por precaução, porque
# o dbt já o trata como pago (`caixa_semanal_backtest`) e tratá-lo como "outra situação"
# só daria um `divergente` a mais, nunca uma baixa.
SITUACOES_PAGAS = ("pago", "recebido")

# Chave do `pg_try_advisory_lock` que impede duas execuções ao mesmo tempo. Sem ela, o
# timer e uma execução manual (ou dois pedidos sobrepostos) releem `aberto` os dois e
# mandam dois POSTs: o índice único da 024 barra a segunda LINHA, não a segunda baixa no
# Tiny. Número fixo e arbitrário, usado só por este job.
TRAVA = 626_178_697

# `TinyAPI._get` manda o token na query string, e o texto das exceções do `requests`
# traz a URL inteira. O `detalhe` vai para a tela e o log para o journal: sem isto, o
# token do Tiny apareceria para quem abre a aba Conciliação.
_TOKEN_NA_URL = re.compile(r"token=[^&\s]+")


def _sem_token(texto: str) -> str:
    texto = _TOKEN_NA_URL.sub("token=***", texto)
    if settings.TINY_TOKEN:
        texto = texto.replace(settings.TINY_TOKEN, "***")
    return texto


class PedidoSemTitulos(ValueError):
    """O pedido não existe ou não traz `{"titulos": [...]}`: não há o que baixar."""


def _ids_do_pedido(db: Session, pedido_id: int) -> list[int]:
    params = pedidos_atualizacao.parametros(db, pedido_id)
    titulos = params.get("titulos") if isinstance(params, dict) else None
    if not isinstance(titulos, list) or not titulos:
        raise PedidoSemTitulos(f"pedido {pedido_id} sem títulos em `parametros`")
    # sem repetição: o mesmo id duas vezes na lista seria um segundo POST para a
    # mesma conta (o segundo cairia como divergente, mas não há por que arriscar)
    return list(dict.fromkeys(int(i) for i in titulos))


def _pedido_por(db: Session, pedido_id: int) -> Optional[str]:
    return db.execute(text("SELECT pedido_por FROM operacao.pedidos_atualizacao"
                           " WHERE id = :id"), {"id": pedido_id}).scalar()


class _Gravador:
    """Grava cada tentativa em `operacao.baixas_tiny` e conta o resultado."""

    def __init__(self, db: Session, pedido_id: int, pedido_por: Optional[str]):
        self.db = db
        self.pedido_id = pedido_id
        self.pedido_por = pedido_por
        self.contagens = {r: 0 for r in RESULTADOS}

    def __call__(self, resultado: str, titulo_id: int, id_tiny: str, valor: Decimal,
                 detalhe: str, e: Optional[Elegivel] = None) -> None:
        detalhe = _sem_token(detalhe)
        nivel = logging.INFO if resultado in ("baixado", "ja_pago_no_tiny") else logging.WARNING
        logger.log(nivel, "  título %-8s %-16s %s", titulo_id, resultado, detalhe)
        try:
            self.db.execute(text(
                "INSERT INTO operacao.baixas_tiny (pedido_id, titulo_id, id_tiny, transacao_id,"
                " criterio, valor, data_baixa, conta_destino, resultado, detalhe, pedido_por)"
                " VALUES (:pedido, :titulo, :id_tiny, :transacao, :criterio, :valor, :data,"
                " :destino, :resultado, :detalhe, :por)"),
                {"pedido": self.pedido_id, "titulo": titulo_id, "id_tiny": id_tiny,
                 "transacao": e.transacao_id if e else None,
                 "criterio": e.criterio if e else None, "valor": valor,
                 "data": e.data_movimento if e else None,
                 "destino": e.conta_destino if e else None, "resultado": resultado,
                 "detalhe": detalhe, "por": self.pedido_por})
            self.db.commit()
        except Exception:                                      # noqa: BLE001
            # Não derruba os outros títulos. Se a linha perdida for um `baixado`, a
            # próxima rodada não baixa de novo: a releitura no Tiny vê a conta paga.
            # Conta como `erro`, não como o resultado: a contagem nunca pode dizer
            # `baixado` sem a linha que o prova (o caso real é o índice único barrando
            # uma linha que outra execução já gravou).
            self.db.rollback()
            logger.exception("  ! título %s: não consegui gravar o resultado %s",
                             titulo_id, resultado)
            self.contagens["erro"] += 1
            return
        self.contagens[resultado] += 1


def _fora_da_lista(db: Session, titulo_id: int) -> tuple[str, Decimal, str]:
    """id_tiny, valor e motivo de um id do pedido que não é mais elegível.

    A linha em `baixas_tiny` exige id_tiny e valor; um id que nem existe no banco (pedido
    forjado ou título apagado) entra com id_tiny vazio e valor 0, com o motivo no detalhe.
    """
    linha = db.execute(text(
        "SELECT r.id_tiny::text AS id_tiny, r.valor,"
        "       EXISTS (SELECT 1 FROM operacao.baixas_tiny b"
        "                WHERE b.titulo_id = r.id AND b.resultado = 'baixado') AS baixado"
        "  FROM tiny.contas_receber r WHERE r.id = :i"), {"i": titulo_id}).mappings().first()
    motivo = "deixou de ser elegível desde a prévia"
    if linha is None:
        return "", Decimal(0), f"{motivo} (título não existe no DataCore)"
    if linha["baixado"]:
        return linha["id_tiny"], linha["valor"], f"{motivo} (já baixado pelo DataCore)"
    return linha["id_tiny"], linha["valor"] or Decimal(0), motivo


def _situacao_no_tiny(api, id_tiny: str) -> tuple[str, Optional[Decimal]]:
    """Situação (minúscula) e valor como o `obter` devolve, lidos como o extrator lê."""
    conta = api.obter_conta("receber", id_tiny)
    return (_txt(conta.get("situacao")) or "").lower(), _num(conta.get("valor"))


def _baixar(api, e: Elegivel, gravar: _Gravador) -> None:
    """Relê, confere e baixa um título; sempre grava exatamente um resultado."""
    reg = lambda resultado, detalhe: gravar(resultado, e.titulo_id, e.id_tiny, e.valor,  # noqa: E731
                                            detalhe, e)
    try:
        situacao, valor = _situacao_no_tiny(api, e.id_tiny)
    except TinyNaoLocalizado as erro:
        reg("divergente", f"conta não localizada no Tiny: {erro}")
        return
    except Exception as erro:                                  # noqa: BLE001
        # sem a releitura não há baixa: o banco pode estar velho
        reg("erro", f"não consegui reler a conta no Tiny antes da baixa: {erro}")
        return

    if situacao in SITUACOES_PAGAS:
        reg("ja_pago_no_tiny", f"o Tiny já mostrava a conta como {situacao}")
        return
    if situacao != "aberto":
        reg("divergente", f"situação no Tiny é '{situacao or 'vazia'}', não aberto")
        return
    if valor != e.valor:
        reg("divergente", f"valor no Tiny {valor} difere do DataCore {e.valor}")
        return

    historico = historico_da_baixa(e.historico, e.data_movimento)
    for tentativa in (1, 2):
        try:
            api.baixar_conta_receber(e.id_tiny, e.data_movimento, e.valor,
                                     e.conta_destino, historico)
        except TinyJaPago as erro:
            # na 2ª tentativa isso pode ser a 1ª baixa chegando atrasada; o registro diz
            reg("ja_pago_no_tiny", str(erro) if tentativa == 1
                else f"{erro} (após resposta perdida na 1ª tentativa)")
            return
        except TinyConexaoPerdida as erro:
            if tentativa == 2:
                # Duas respostas perdidas: não há terceira. A próxima rodada relê antes
                # de tentar, então este `erro` não vira baixa dupla.
                reg("erro", f"resultado desconhecido após 2 tentativas; conferir no Tiny: {erro}")
                return
            # A baixa pode ter acontecido. Repetir o POST sem olhar é o que causaria
            # o recebimento em dobro: relê e decide.
            try:
                situacao, _ = _situacao_no_tiny(api, e.id_tiny)
            except Exception as erro_leitura:                  # noqa: BLE001
                reg("erro", f"resultado desconhecido ({erro}); releitura falhou: {erro_leitura}")
                return
            if situacao in SITUACOES_PAGAS:
                reg("baixado", f"resposta perdida, confirmado relendo ({erro})")
                return
            if situacao != "aberto":
                reg("erro", f"resultado desconhecido ({erro}); Tiny mostra '{situacao}'")
                return
            continue                                           # aberta: tenta mais uma vez
        except Exception as erro:                              # noqa: BLE001
            # TinyAPIError (o Tiny recusou) ou qualquer outra falha
            reg("erro", str(erro) or type(erro).__name__)
            return
        reg("baixado", "baixado" if tentativa == 1 else "baixado na 2ª tentativa")
        return


def processar(db: Session, api, pedido_id: int, pedido_por: Optional[str]) -> dict[str, int]:
    """Baixa os títulos do pedido; devolve as contagens por resultado."""
    ids = _ids_do_pedido(db, pedido_id)
    por_id = {e.titulo_id: e for e in elegiveis(db, ids)}
    db.commit()  # não segurar a transação da leitura durante as chamadas ao Tiny
    gravar = _Gravador(db, pedido_id, pedido_por)
    logger.info("== Pedido %s: %d título(s), %d ainda elegível(is) ==",
                pedido_id, len(ids), len(por_id))

    for titulo_id in ids:
        e = por_id.get(titulo_id)
        if e is None:
            id_tiny, valor, motivo = _fora_da_lista(db, titulo_id)
            db.commit()
            gravar("divergente", titulo_id, id_tiny, valor, motivo)
            continue
        if not e.conta_destino:
            gravar("divergente", e.titulo_id, e.id_tiny, e.valor,
                   "conta sem nome do Tiny configurado", e)
            continue
        _baixar(api, e, gravar)
    return gravar.contagens


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Baixa no Tiny o a receber casado (um pedido).")
    p.add_argument("--pedido", type=int, required=True)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s",
                        datefmt="%H:%M:%S", stream=sys.stdout)

    if not settings.TINY_TOKEN:
        logger.error("TINY_TOKEN não configurado — defina no .env ou no ambiente.")
        return 1

    with registrar_execucao("baixar_receber",
                            " ".join(argv if argv is not None else sys.argv[1:])) as registro:
        # A trava mora numa conexão própria, aberta do começo ao fim: a da sessão volta
        # ao pool a cada commit (um por título) e a trava de sessão do Postgres iria junto.
        with engine.connect() as trava:
            if not trava.execute(text("SELECT pg_try_advisory_lock(:k)"),
                                 {"k": TRAVA}).scalar():
                logger.error("outra execução de baixar_receber está rodando; nada feito")
                registro.detalhe = "outra execução de baixar_receber estava rodando"
                registro.falhou = True
                return 1
            # A trava de sessão sobrevive ao commit; fechar a transação evita deixar a
            # conexão "idle in transaction" o job inteiro (e cair por timeout, soltando a trava).
            trava.commit()
            db = SessionLocal()
            try:
                contagens = processar(db, TinyAPI(settings.TINY_TOKEN), args.pedido,
                                      _pedido_por(db, args.pedido))
            except PedidoSemTitulos as erro:
                logger.error("%s", erro)
                registro.detalhe = str(erro)
                registro.falhou = True
                return 1
            finally:
                db.close()
                trava.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": TRAVA})
                trava.commit()
        registro.contagens = contagens
        # `divergente` é a revalidação funcionando (pago à mão, valor editado), não falha
        # do job; `erro` é. Marcar divergente como falha acenderia o alarme da tela de
        # Importações por coisa que não pede ação de ninguém.
        registro.erros = contagens["erro"]
        registro.falhou = bool(contagens["erro"])
        logger.info("== Resumo: %s ==", contagens)
        return 4 if contagens["divergente"] or contagens["erro"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
