"""O que a Calculadora de Comissão preenche sozinha para um mês.

## Por que existe

A calculadora nasceu toda digitada: o Financeiro montava uma planilha das notas do mês,
somava por vendedor e canal e copiava os números para a tela. Este endpoint entrega
essas somas prontas. A tela continua deixando editar tudo, porque nota faturada no nome
do vendedor errado acontece, e corrigir à mão é parte do fechamento.

## De onde vem cada número

- **Vendas por vendedor e canal:** `valor_produtos` (só a mercadoria, o mesmo valor que a
  tela de Vendedores soma) das notas que `gold.fato_vendas` considera venda, agrupado por
  `nome_vendedor` e pelo `tipo` da nota.
- **O canal (`tipo`) vem da bronze, `tiny.notas_fiscais.tipo`,** e não da silver. É lá que
  a tela de Vendedores grava a classificação (`PATCH /notas_fiscais/{id}/tipo`). A silver
  só recebe a curadoria quando alguém exporta a seed, e ler dela faria a nota recém
  classificada continuar aparecendo como "sem canal" até o próximo dbt.
- **Sem canal:** nota de venda sem `tipo`. Vem separada, por vendedor, para o Financeiro
  ver o que ainda falta os vendedores classificarem, em vez de o valor sumir da conta.
- **Faturamento da empresa (base do rateio):** só NF-e, `SUM(valor_nota_rateado)` de
  `gold.fato_vendas`. É o mesmo número da série "Vendas" do Gerenciamento Financeiro
  (`/faturamento/mensal`, coluna `produto`).
- **Faturamento de serviços:** `SUM(valor_servicos)` de `gold.fato_servicos`, igual à
  coluna `servico` de `/faturamento/mensal`.
- **Equipe de serviço:** os usuários com papel `servicos`. Os nomes vêm do banco, e não
  do código, porque o repo é público e quem ocupa a equipe muda sem ninguém querer mexer
  em código para isso.

## As regras (`/comissao/regras`)

Alíquotas, bônus, rateio e a escada de serviço moram em `operacao.regras_comissao`
(migration 016), editadas pela aba "Regras" da tela — admin e financeiro, decisão do Erick.
Uma regra só, a atual: não há vigência por mês. Cada gravação entra também no histórico,
com quem gravou. Sem linha gravada, vale `REGRAS_PADRAO` (`core/regras_comissao.py`).
"""

import json
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import security as acesso  # papéis: espelho de permissoes.ts
from app.core.regras_comissao import REGRAS_PADRAO, RegrasDeComissao
from app.models.database import SessionLocal
from app.models.usuario import Usuario

router = APIRouter(prefix="/comissao", tags=["Comissão"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Nota sem vendedor vira "Não informado", com o mesmo COALESCE do Comercial: o valor não
# some da conta, e a tela mostra a linha para alguém atribuir à mão.
SQL_VENDEDORES = """
SELECT COALESCE(NULLIF(n.nome_vendedor, ''), 'Não informado')                AS nome,
       COALESCE(SUM(n.valor_produtos) FILTER (WHERE n.tipo = 'Inbound'), 0)   AS inbound,
       COALESCE(SUM(n.valor_produtos) FILTER (WHERE n.tipo = 'ReCompra'), 0)  AS recompra,
       COALESCE(SUM(n.valor_produtos) FILTER (WHERE n.tipo = 'Outbound'), 0)  AS outbound,
       COALESCE(SUM(n.valor_produtos) FILTER (WHERE n.tipo IS NULL
                                                 OR n.tipo NOT IN ('Inbound', 'ReCompra', 'Outbound')), 0)
                                                                               AS sem_canal,
       COUNT(*) FILTER (WHERE n.tipo IS NULL
                           OR n.tipo NOT IN ('Inbound', 'ReCompra', 'Outbound'))
                                                                               AS notas_sem_canal
FROM tiny.notas_fiscais n
WHERE n.id IN (SELECT DISTINCT id_nota FROM gold.fato_vendas)
  AND n.data_emissao >= make_date(:ano, :mes, 1)
  AND n.data_emissao <  make_date(:ano, :mes, 1) + interval '1 month'
GROUP BY 1
ORDER BY 1
"""

# A lista do seletor de nome: todo vendedor que já apareceu numa venda, e não só os do
# mês. Quem não vendeu no mês ainda pode precisar entrar no fechamento.
SQL_VENDEDORES_CONHECIDOS = """
SELECT DISTINCT n.nome_vendedor AS nome
FROM tiny.notas_fiscais n
WHERE n.id IN (SELECT DISTINCT id_nota FROM gold.fato_vendas)
  AND NULLIF(n.nome_vendedor, '') IS NOT NULL
ORDER BY 1
"""

SQL_FATURAMENTO_VENDAS = """
SELECT COALESCE(SUM(valor_nota_rateado), 0)
FROM gold.fato_vendas
WHERE data_venda >= make_date(:ano, :mes, 1)
  AND data_venda <  make_date(:ano, :mes, 1) + interval '1 month'
"""

SQL_FATURAMENTO_SERVICOS = """
SELECT COALESCE(SUM(valor_servicos), 0)
FROM gold.fato_servicos
WHERE data_servico >= make_date(:ano, :mes, 1)
  AND data_servico <  make_date(:ano, :mes, 1) + interval '1 month'
"""

SQL_EQUIPE_SERVICOS = """
SELECT u.id, u.username
FROM auth.usuarios u
JOIN auth.papeis p ON p.id = u.papel_id
WHERE p.nome = 'servicos'
ORDER BY u.username
"""


class VendasDoVendedor(BaseModel):
    nome: str
    inbound: float
    recompra: float
    outbound: float
    sem_canal: float
    notas_sem_canal: int


class PessoaDaEquipe(BaseModel):
    id: int
    nome: str


class DadosDaComissao(BaseModel):
    ano: int
    mes: int
    faturamento_vendas: float
    faturamento_servicos: float
    vendedores: List[VendasDoVendedor]
    vendedores_conhecidos: List[str]
    equipe_servicos: List[PessoaDaEquipe]


def _nome_de_exibicao(username: str) -> str:
    """`ellen` → `Ellen`. O username é minúsculo e sem acento; é o que o banco tem."""
    return " ".join(parte.capitalize() for parte in username.replace(".", " ").split())


@router.get("/mes", dependencies=[Depends(acesso.FINANCEIRO)], response_model=DadosDaComissao)
def dados_do_mes(
    ano: int = Query(..., ge=2015, le=2100),
    mes: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
):
    """As somas do mês para a calculadora preencher. Tudo continua editável na tela."""
    p = {"ano": ano, "mes": mes}
    return DadosDaComissao(
        ano=ano,
        mes=mes,
        faturamento_vendas=float(db.execute(text(SQL_FATURAMENTO_VENDAS), p).scalar() or 0),
        faturamento_servicos=float(db.execute(text(SQL_FATURAMENTO_SERVICOS), p).scalar() or 0),
        vendedores=[
            VendasDoVendedor(**dict(l)) for l in db.execute(text(SQL_VENDEDORES), p).mappings()
        ],
        vendedores_conhecidos=[
            l["nome"] for l in db.execute(text(SQL_VENDEDORES_CONHECIDOS)).mappings()
        ],
        equipe_servicos=[
            PessoaDaEquipe(id=l["id"], nome=_nome_de_exibicao(l["username"]))
            for l in db.execute(text(SQL_EQUIPE_SERVICOS)).mappings()
        ],
    )


# ─────────────────────────────────────────────────────────────────────────────
# As regras
# ─────────────────────────────────────────────────────────────────────────────


class RegrasVigentes(BaseModel):
    regras: RegrasDeComissao
    # Nulos enquanto ninguém gravou: aí valem as regras padrão.
    alterado_em: Optional[datetime] = None
    alterado_por: Optional[str] = None
    padrao: bool


class GravacaoDeRegras(BaseModel):
    alterado_em: datetime
    alterado_por: str
    regras: RegrasDeComissao


@router.get("/regras", dependencies=[Depends(acesso.FINANCEIRO)], response_model=RegrasVigentes)
def regras_vigentes(db: Session = Depends(get_db)):
    linha = db.execute(text(
        "SELECT regras, alterado_em, alterado_por FROM operacao.regras_comissao WHERE id = 1"
    )).mappings().first()
    if not linha:
        return RegrasVigentes(regras=REGRAS_PADRAO, padrao=True)
    return RegrasVigentes(
        regras=RegrasDeComissao.model_validate(linha["regras"]),
        alterado_em=linha["alterado_em"],
        alterado_por=linha["alterado_por"],
        padrao=False,
    )


@router.put("/regras", response_model=RegrasVigentes)
def gravar_regras(
    regras: RegrasDeComissao,
    usuario: Usuario = Depends(acesso.FINANCEIRO),
    db: Session = Depends(get_db),
):
    """Troca as regras vigentes pelas enviadas — inteiras — e registra no histórico.

    Inteiras, e não um campo por vez: as faixas só fazem sentido juntas (ordem, a primeira
    começando em zero), e a validação de `RegrasDeComissao` confere o conjunto.
    """
    p = {"regras": json.dumps(regras.model_dump()), "por": usuario.username}
    linha = db.execute(text("""
        INSERT INTO operacao.regras_comissao (id, regras, alterado_em, alterado_por)
        VALUES (1, CAST(:regras AS jsonb), now(), :por)
        ON CONFLICT (id) DO UPDATE
           SET regras = EXCLUDED.regras, alterado_em = EXCLUDED.alterado_em,
               alterado_por = EXCLUDED.alterado_por
        RETURNING alterado_em
    """), p).mappings().first()
    db.execute(text("""
        INSERT INTO operacao.regras_comissao_historico (regras, alterado_em, alterado_por)
        VALUES (CAST(:regras AS jsonb), :em, :por)
    """), {**p, "em": linha["alterado_em"]})
    db.commit()
    return RegrasVigentes(
        regras=regras, alterado_em=linha["alterado_em"], alterado_por=usuario.username,
        padrao=False,
    )


@router.get(
    "/regras/historico",
    dependencies=[Depends(acesso.FINANCEIRO)],
    response_model=List[GravacaoDeRegras],
)
def historico_das_regras(
    limite: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    linhas = db.execute(text("""
        SELECT regras, alterado_em, alterado_por
        FROM operacao.regras_comissao_historico
        ORDER BY alterado_em DESC, id DESC
        LIMIT :limite
    """), {"limite": limite}).mappings().all()
    return [
        GravacaoDeRegras(
            regras=RegrasDeComissao.model_validate(l["regras"]),
            alterado_em=l["alterado_em"],
            alterado_por=l["alterado_por"],
        )
        for l in linhas
    ]
