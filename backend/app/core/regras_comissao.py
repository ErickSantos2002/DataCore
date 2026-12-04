"""As regras da Calculadora de Comissão: o formato, o padrão e a validação.

A conta continua no front (`frontend/src/pages/financeiro/comissaoDeVendas.ts` e
`comissaoDeServico.ts`); aqui só se guarda e se valida o que ela usa. O formato é o
mesmo dos dois lados — mudou um, muda o outro.

Percentuais são frações (0,01 = 1%), como no código da conta. A tela mostra e recebe em
pontos percentuais e converte.

`REGRAS_PADRAO` são as regras que estavam escritas no código em 04/12/2026. Valem
enquanto ninguém gravar nada.
"""

from typing import List

from pydantic import BaseModel, Field, model_validator


class Faixa(BaseModel):
    """Vale a partir de `a_partir_de` (inclusive): a última faixa alcançada é a que vale."""

    a_partir_de: float = Field(ge=0)
    valor: float = Field(ge=0)


class Degrau(BaseModel):
    """Um degrau da escada de metas de serviço."""

    piso: float = Field(ge=0)
    # `true`: o próprio piso já conta. `false`: só "acima de".
    piso_inclusivo: bool
    premio: float = Field(ge=0)
    # Se soma também o percentual do faturamento de serviços.
    com_percentual: bool


class RegrasDeVendas(BaseModel):
    faixas_inbound: List[Faixa]
    faixas_recompra: List[Faixa]
    aliquota_outbound: float = Field(ge=0, le=1)
    faixas_bonus: List[Faixa]
    rateio_percentual: float = Field(ge=0, le=1)
    rateio_minimo_equipe: float = Field(ge=0)
    rateio_minimo_vendedor: float = Field(ge=0)
    adicional_inbound_plus: float = Field(ge=0, le=1)
    premio_recompra_ativa: float = Field(ge=0)
    incentivos_ativos: bool

    @model_validator(mode="after")
    def _faixas_em_ordem(self):
        for nome in ("faixas_inbound", "faixas_recompra", "faixas_bonus"):
            _conferir_faixas(nome, getattr(self, nome))
        for nome in ("faixas_inbound", "faixas_recompra"):
            if any(f.valor > 1 for f in getattr(self, nome)):
                raise ValueError(f"{nome}: alíquota acima de 100%.")
        # Alíquota precisa de uma faixa que comece do zero; senão, venda pequena fica sem
        # alíquota nenhuma e a conta não tem o que aplicar.
        for nome in ("faixas_inbound", "faixas_recompra"):
            if getattr(self, nome)[0].a_partir_de != 0:
                raise ValueError(f"{nome}: a primeira faixa precisa começar em zero.")
        return self


class RegrasDeServico(BaseModel):
    degraus: List[Degrau] = Field(min_length=1)
    percentual: float = Field(ge=0, le=1)
    # Os percentuais padrão dos papéis (1 = 100%), na ordem em que a tela abre as linhas.
    percentuais_dos_papeis: List[float] = Field(min_length=1)

    @model_validator(mode="after")
    def _degraus_distintos(self):
        pisos = [d.piso for d in self.degraus]
        if len(set(pisos)) != len(pisos):
            raise ValueError("degraus: dois degraus com o mesmo piso.")
        if any(p < 0 or p > 5 for p in self.percentuais_dos_papeis):
            raise ValueError("percentuais_dos_papeis: cada papel vai de 0% a 500%.")
        return self


class RegrasDeComissao(BaseModel):
    vendas: RegrasDeVendas
    servico: RegrasDeServico


def _conferir_faixas(nome: str, faixas: List[Faixa]) -> None:
    if not faixas:
        raise ValueError(f"{nome}: precisa de ao menos uma faixa.")
    inicios = [f.a_partir_de for f in faixas]
    if inicios != sorted(inicios) or len(set(inicios)) != len(inicios):
        raise ValueError(f"{nome}: as faixas precisam estar em ordem crescente, sem repetir.")


REGRAS_PADRAO = RegrasDeComissao(
    vendas=RegrasDeVendas(
        faixas_inbound=[
            Faixa(a_partir_de=0, valor=0.0075),
            Faixa(a_partir_de=500_000, valor=0.01),
            Faixa(a_partir_de=750_000, valor=0.0125),
            Faixa(a_partir_de=1_000_000, valor=0.015),
        ],
        faixas_recompra=[
            Faixa(a_partir_de=0, valor=0.005),
            Faixa(a_partir_de=500_000, valor=0.01),
        ],
        aliquota_outbound=0.015,
        faixas_bonus=[
            Faixa(a_partir_de=200_000, valor=250),
            Faixa(a_partir_de=400_000, valor=500),
            Faixa(a_partir_de=500_000, valor=750),
            Faixa(a_partir_de=1_000_000, valor=1_500),
        ],
        rateio_percentual=0.01,
        rateio_minimo_equipe=500_000,
        rateio_minimo_vendedor=75_000,
        adicional_inbound_plus=0.0025,
        premio_recompra_ativa=100,
        incentivos_ativos=False,
    ),
    servico=RegrasDeServico(
        degraus=[
            Degrau(piso=200_000, piso_inclusivo=True, premio=1_000, com_percentual=True),
            Degrau(piso=175_000, piso_inclusivo=True, premio=750, com_percentual=True),
            Degrau(piso=150_000, piso_inclusivo=True, premio=500, com_percentual=True),
            Degrau(piso=125_000, piso_inclusivo=True, premio=250, com_percentual=True),
            Degrau(piso=100_000, piso_inclusivo=False, premio=0, com_percentual=True),
            Degrau(piso=80_000, piso_inclusivo=False, premio=250, com_percentual=False),
        ],
        percentual=0.01,
        percentuais_dos_papeis=[1, 0.75, 0.5],
    ),
)
