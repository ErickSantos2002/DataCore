"""Nota de produto criada e emitida no Tiny pelo Guardi do HS.OS, sempre depois de um cartão.

Criar e emitir são chamadas separadas: no primeiro cartão a pessoa vê o que pediu; no
segundo, a nota como o Tiny a montou. A linha de `operacao.notas_guardi` muda de estado
ANTES da chamada ao Tiny: é ela que segura o segundo clique, e o que cai sem resposta fica
`desconhecido`, nunca é repetido.
"""
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import security as acesso
from app.core.config import settings
from app.models.database import SessionLocal
from app.models.usuario import Usuario
from app.services import notas_guardi as notas
from app.services.tiny_api import TinyAPI, TinyAPIError, TinyConexaoPerdida

router = APIRouter(prefix="/notas_guardi", tags=["Notas pelo Guardi"])
logger = logging.getLogger("app.notas_guardi")

SEM_RESPOSTA = "O Tiny não respondeu e não sei se foi feito. Confira no Tiny antes de qualquer nova tentativa."


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _conferir_liberacao(usuario: Usuario) -> None:
    if not settings.NOTAS_GUARDI_ATIVO:
        raise HTTPException(503, "A emissão de nota pelo Guardi está desligada.")
    if not acesso.pode_emitir_nota(usuario):
        raise HTTPException(403, "Seu login ainda não foi liberado para emitir nota pelo Guardi.")


def cliente_tiny() -> TinyAPI:
    """Uma tentativa só: quem espera é uma pessoa na tela, não um job."""
    if not settings.TINY_TOKEN:
        raise HTTPException(503, "O DataCore está sem o acesso ao Tiny.")
    return TinyAPI(settings.TINY_TOKEN, espera=0, tentativas=1)


def _montar(db: Session, pedido: notas.PedidoNota) -> dict:
    try:
        return notas.montar(db, pedido, notas.naturezas_configuradas(settings.NOTAS_GUARDI_NATUREZAS),
                            settings.NOTAS_GUARDI_BANCO)
    except notas.NotaInvalida as e:
        raise HTTPException(422, str(e)) from e


def _mudar(db: Session, id_nota: int, estado: str, erro: Optional[str] = None,
           id_tiny: Optional[str] = None, de: Optional[tuple[str, ...]] = None) -> bool:
    """Troca o estado e já grava. Com `de`, só se ainda estiver num deles."""
    r = db.execute(text("""
        UPDATE operacao.notas_guardi
           SET estado = :e, erro = :erro, id_tiny = coalesce(:t, id_tiny), atualizado_em = now()
         WHERE id = :id AND (CAST(:de AS text[]) IS NULL OR estado = ANY(CAST(:de AS text[])))"""),
        {"e": estado, "erro": erro, "t": id_tiny, "id": id_nota, "de": list(de) if de else None})
    db.commit()
    return r.rowcount == 1


def _buscar(db: Session, usuario: Usuario, coluna: str, valor) -> Optional[dict]:
    r = db.execute(text(f"""
        SELECT id, estado, erro, id_tiny, conteudo, usuario_id,
               atualizado_em < now() - interval '5 minutes' AS parada
          FROM operacao.notas_guardi WHERE {coluna} = :v"""), {"v": valor}).mappings().first()
    db.commit()
    if r and r["usuario_id"] != usuario.id:
        raise HTTPException(404, "Nota não encontrada.")
    return dict(r) if r else None


def _ler(api: TinyAPI, linha: dict) -> Optional[dict]:
    """A nota no Tiny, ou None se não deu para ler. Leitura não muda nada: falhar não é grave."""
    try:
        nf = api.obter_nota(linha["id_tiny"])
    except Exception as e:  # noqa: BLE001 - inclui TinySemRegistros e TinyNaoLocalizado
        logger.warning("nota %s: releitura falhou: %s", linha["id"], type(e).__name__)
        return None
    return notas.ver(nf) if nf else None


def _acertar_estado(db: Session, linha: dict, vista: Optional[dict]) -> None:
    """O Tiny é quem sabe: acerta a linha pela situação da nota lá."""
    if not vista:
        return
    # Emissão recente pode ainda estar em curso no Tiny: "pendente" lido agora não prova nada,
    # e liberar um segundo envio seria o pior erro daqui. Passados 5 minutos, vale o que ele diz.
    na_duvida = linha["estado"] in ("emitindo", "desconhecido")
    if vista["situacao"] in notas.AUTORIZADAS:
        novo = "emitida"
    elif vista["situacao"] == notas.REJEITADA:
        novo = "rejeitada"
    elif vista["situacao"] == notas.PENDENTE and na_duvida and linha["parada"]:
        novo = "pendente"
    else:
        return
    if novo != linha["estado"]:
        erro = linha["erro"] if novo == "rejeitada" else None
        if _mudar(db, linha["id"], novo, erro, de=(linha["estado"],)):
            linha |= {"estado": novo, "erro": erro}


def _resposta(linha: dict, vista: Optional[dict] = None, link: str = "") -> dict:
    resumo = linha["conteudo"]["resumo"]
    saida = {"id": linha["id"], "estado": linha["estado"], "erro": linha["erro"], "pedido": resumo,
             "nota": vista, "impressao": None, "avisos": [], "impedimentos": [], "link": link}
    if vista:
        saida |= {"impressao": notas.impressao(vista), "avisos": notas.diferencas(resumo, vista)}
        if linha["estado"] in ("pendente", "rejeitada"):
            saida["impedimentos"] = notas.impedimentos(resumo, vista)
    return saida


def _link(api: TinyAPI, linha: dict) -> str:
    try:
        return api.link_da_nota(linha["id_tiny"])
    except Exception:  # noqa: BLE001 - a nota saiu; o PDF se pega depois
        return ""


@router.post("/previa")
def previa(pedido: notas.PedidoNota, usuario: Usuario = Depends(acesso.FINANCEIRO), db: Session = Depends(get_db)):
    """O que o primeiro cartão mostra. Não fala com o Tiny e não grava nada."""
    _conferir_liberacao(usuario)
    feito = _montar(db, pedido)
    return {"resumo": feito["resumo"], "avisos": feito["avisos"]}


@router.post("/")
def criar(nova: notas.NovaNota, usuario: Usuario = Depends(acesso.FINANCEIRO), db: Session = Depends(get_db)):
    _conferir_liberacao(usuario)
    # Repetido: o cartão já criou esta nota (ou está criando). Devolve o que há.
    if linha := _buscar(db, usuario, "pedido", nova.pedido):
        return _resposta(linha, _ler(cliente_tiny(), linha) if linha["id_tiny"] else None)
    feito = _montar(db, nova)
    api = cliente_tiny()
    db.execute(text("""
        INSERT INTO operacao.notas_guardi (pedido, usuario_id, tipo, conteudo)
        VALUES (:p, :u, :t, CAST(:c AS jsonb)) ON CONFLICT (pedido) DO NOTHING RETURNING id"""),
        {"p": nova.pedido, "u": usuario.id, "t": nova.tipo,
         "c": json.dumps(feito, ensure_ascii=False, default=str)})
    db.commit()
    linha = _buscar(db, usuario, "pedido", nova.pedido)
    # Dois pedidos iguais ao mesmo tempo: só um tira a linha de `criando` sem id.
    if not _mudar(db, linha["id"], "desconhecido", SEM_RESPOSTA, de=("criando",)):
        return _resposta(linha)
    linha |= {"estado": "desconhecido", "erro": SEM_RESPOSTA}
    try:
        id_tiny = api.incluir_nota(feito["tiny"])
    except TinyConexaoPerdida as e:
        logger.warning("nota %s: criar sem resposta: %s", linha["id"], e)
        return _resposta(linha)
    except TinyAPIError as e:
        _mudar(db, linha["id"], "falhou", str(e)[:500])
        return _resposta(linha | {"estado": "falhou", "erro": str(e)[:500]})
    _mudar(db, linha["id"], "pendente", None, id_tiny)
    linha |= {"estado": "pendente", "erro": None, "id_tiny": id_tiny}
    logger.info("nota %s criada no Tiny por %s", linha["id"], usuario.username)
    return _resposta(linha, _ler(api, linha))


@router.get("/{id_nota}")
def situacao(id_nota: int, usuario: Usuario = Depends(acesso.FINANCEIRO), db: Session = Depends(get_db)):
    """Relê a nota no Tiny e acerta o estado: é assim que um `desconhecido` se resolve."""
    _conferir_liberacao(usuario)
    linha = _buscar(db, usuario, "id", id_nota)
    if not linha:
        raise HTTPException(404, "Nota não encontrada.")
    if not linha["id_tiny"]:
        return _resposta(linha)
    api = cliente_tiny()
    vista = _ler(api, linha)
    _acertar_estado(db, linha, vista)
    return _resposta(linha, vista, _link(api, linha) if linha["estado"] == "emitida" else "")


class Emissao(BaseModel):
    impressao: str


@router.post("/{id_nota}/emitir")
def emitir(id_nota: int, corpo: Emissao, usuario: Usuario = Depends(acesso.FINANCEIRO), db: Session = Depends(get_db)):
    """Manda à SEFAZ a nota que o cartão mostrou, e só ela."""
    _conferir_liberacao(usuario)
    linha = _buscar(db, usuario, "id", id_nota)
    if not linha:
        raise HTTPException(404, "Nota não encontrada.")
    if linha["estado"] not in ("pendente", "rejeitada"):
        if linha["estado"] == "emitida":
            return _resposta(linha)
        raise HTTPException(409, linha["erro"] or f"A nota está {linha['estado']}: confira antes de emitir.")
    api = cliente_tiny()
    vista = _ler(api, linha)
    if not vista:
        raise HTTPException(502, "Não consegui reler a nota no Tiny. Nada foi enviado à SEFAZ.")
    _acertar_estado(db, linha, vista)
    if linha["estado"] == "emitida":
        return _resposta(linha, vista, _link(api, linha))
    if motivos := notas.impedimentos(linha["conteudo"]["resumo"], vista):
        raise HTTPException(409, " ".join(motivos))
    if notas.impressao(vista) != corpo.impressao:
        raise HTTPException(409, "A nota mudou no Tiny depois do cartão. Nada foi enviado: "
                                 "prepare a emissão de novo para conferir como ela está.")
    if not _mudar(db, id_nota, "emitindo", None, de=("pendente", "rejeitada")):
        raise HTTPException(409, "Esta nota já está sendo emitida.")
    linha |= {"estado": "emitindo", "erro": None, "parada": False}
    logger.info("nota %s: emissão pedida por %s", id_nota, usuario.username)
    erro = None
    try:
        api.emitir_nota(linha["id_tiny"])
    except TinyConexaoPerdida as e:
        logger.warning("nota %s: emitir sem resposta: %s", id_nota, e)
        erro = SEM_RESPOSTA
    except TinyAPIError as e:
        erro = str(e)[:500]
    # Quem diz se saiu é a nota relida, não a resposta da emissão.
    estado = "desconhecido" if erro in (None, SEM_RESPOSTA) else "rejeitada"
    _mudar(db, id_nota, estado, erro or SEM_RESPOSTA)
    linha |= {"estado": estado, "erro": erro or SEM_RESPOSTA}
    nova_vista = _ler(api, linha)
    _acertar_estado(db, linha, nova_vista)
    return _resposta(linha, nova_vista, _link(api, linha) if linha["estado"] == "emitida" else "")
