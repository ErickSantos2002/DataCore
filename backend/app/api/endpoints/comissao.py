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
"""

from typing import List

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import security as acesso  # papéis: espelho de permissoes.ts
from app.models.database import SessionLocal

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
