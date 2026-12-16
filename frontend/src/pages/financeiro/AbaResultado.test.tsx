import { useState } from "react";
import type React from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  MesDoResultado,
  RespostaDoResultado,
} from "../../services/resultado";
import AbaResultado from "./AbaResultado";
import { formatarMoeda } from "./financeiro";

// O recharts não é o que se testa aqui; se a aba o usar, o jsdom não o mede.
vi.mock("recharts", () => {
  const caixa = ({ children }: { children?: React.ReactNode }) => (
    <div>{children}</div>
  );
  const semDesenho = () => null;
  return {
    ResponsiveContainer: caixa,
    BarChart: caixa,
    Bar: semDesenho,
    CartesianGrid: semDesenho,
    XAxis: semDesenho,
    YAxis: semDesenho,
    Tooltip: semDesenho,
    Legend: semDesenho,
  };
});

const fetchResultado = vi.hoisted(() => vi.fn());
vi.mock("../../services/resultado", () => ({ fetchResultado }));

const moeda = (v: number) => formatarMoeda(v).replace(/\s/g, " ");

function mes(
  n: number,
  estado: MesDoResultado["estado"],
  campos: Partial<MesDoResultado> = {},
): MesDoResultado {
  return {
    mes: `2026-${String(n).padStart(2, "0")}-01`,
    mes_numero: n,
    receita_vendas: 0,
    receita_servicos: 0,
    receita_bruta: 0,
    impostos_sobre_venda: 0,
    receita_liquida: 0,
    cmv: 0,
    lucro_bruto: 0,
    despesa_grupo_1_equipe: 0,
    despesa_grupo_2_sede: 0,
    despesa_grupo_3_servicos_de_apoio: 0,
    despesa_grupo_4_gerais: 0,
    despesa_grupo_5_diretoria: 0,
    despesa_grupo_6_materiais: 0,
    despesa_grupo_9_cartoes: 0,
    despesa_grupo_10_outros: 0,
    despesa_sem_categoria: 0,
    despesa_operacional: 0,
    resultado_operacional: 0,
    despesa_financeira: 0,
    impostos_sobre_lucro: 0,
    resultado: 0,
    amortizacao_de_divida: 0,
    resultado_apos_divida: 0,
    importacao: 0,
    dividendos: 0,
    investimento: 0,
    estado,
    margem_bruta_pct: null,
    margem_pct: null,
    ressalvas: [],
    ...campos,
  };
}

function resposta(): RespostaDoResultado {
  const meses: MesDoResultado[] = [
    mes(1, "medido", {
      receita_bruta: 1000,
      receita_liquida: 900,
      lucro_bruto: 400,
      despesa_operacional: 250,
      despesa_grupo_1_equipe: 200,
      despesa_grupo_10_outros: 30,
      despesa_sem_categoria: 20,
      resultado: -50,
      resultado_apos_divida: -80,
      margem_bruta_pct: 44.4,
      margem_pct: -5.6,
    }),
    // futuro com número no gold: a tela mostra travessão mesmo assim
    mes(2, "futuro", { receita_bruta: 999, resultado: 999 }),
    ...[3, 4, 5, 6, 7, 8, 9, 10].map((n) => mes(n, "futuro")),
    mes(11, "provisorio", {
      receita_bruta: 500,
      ressalvas: ["sem fatura de cartão no Tiny: despesa subestimada"],
    }),
    mes(12, "em_curso", { receita_bruta: 300 }),
  ];
  return {
    ano: 2026,
    meses,
    total_do_ano: {
      receita_bruta: 1800,
      impostos_sobre_venda: 0,
      receita_liquida: 900,
      cmv: 0,
      lucro_bruto: 400,
      despesa_operacional: 250,
      resultado_operacional: 0,
      despesa_financeira: 0,
      impostos_sobre_lucro: 0,
      resultado: -50,
      amortizacao_de_divida: 30,
      resultado_apos_divida: -80,
      importacao: 0,
      dividendos: 0,
      investimento: 0,
      margem_bruta_pct: 44.4,
      margem_pct: -5.6,
      inclui_mes_em_curso: true,
      inclui_provisorio: true,
    },
    margem: [
      {
        tipo: "produto",
        linha: "aparelho",
        receita: 1000,
        participacao_pct: 55.6,
        cmv: 400,
        lucro_bruto_com_custo: 500,
        margem_bruta_pct: 55.6,
        cobertura_custo_pct: 90,
        quantidade: 3,
        notas: 4,
      },
      {
        tipo: "servico",
        linha: "calibracao",
        receita: 800,
        participacao_pct: 44.4,
        cmv: null,
        lucro_bruto_com_custo: null,
        margem_bruta_pct: null,
        cobertura_custo_pct: null,
        quantidade: 5,
        notas: 4,
      },
    ],
    dbt_em: "2026-12-09T14:05:00Z",
  };
}

function Aba() {
  const [ano, setAno] = useState(2026);
  return <AbaResultado ano={ano} onAno={setAno} />;
}

beforeEach(() => {
  fetchResultado.mockReset();
  fetchResultado.mockResolvedValue(resposta());
});

describe("AbaResultado", () => {
  it("mostra os quatro números do ano e a nota do mês em curso", async () => {
    render(<Aba />);
    const numeros = await screen.findByRole("region", {
      name: "Números do ano",
    });
    expect(within(numeros).getByText(moeda(1800))).toBeInTheDocument();
    expect(within(numeros).getByText(moeda(400))).toBeInTheDocument();
    expect(within(numeros).getByText(/44,4%/)).toBeInTheDocument();
    expect(within(numeros).getByText(moeda(-50))).toBeInTheDocument();
    expect(within(numeros).getByText(/-5,6%/)).toBeInTheDocument();
    expect(within(numeros).getByText(moeda(-80))).toBeInTheDocument();
    expect(screen.getByText(/inclui Dez em curso/)).toBeInTheDocument();
  });

  it("põe selo no mês em curso e no provisório", async () => {
    render(<Aba />);
    const tabela = await screen.findByRole("table", { name: "DRE do ano" });
    const dez = within(tabela).getByRole("columnheader", { name: /Dez/ });
    const nov = within(tabela).getByRole("columnheader", { name: /Nov/ });
    const jan = within(tabela).getByRole("columnheader", { name: /Jan/ });
    expect(within(dez).getByText("em curso")).toBeInTheDocument();
    expect(within(nov).getByText("provisório")).toBeInTheDocument();
    expect(within(jan).queryByText(/em curso|provisório/)).toBeNull();
  });

  it("mês futuro fica com travessão em todas as linhas, mesmo com número no gold", async () => {
    render(<Aba />);
    const tabela = await screen.findByRole("table", { name: "DRE do ano" });
    const linhas = within(tabela)
      .getAllByRole("row")
      .filter((l) => within(l).queryAllByRole("cell").length === 14);
    expect(linhas.length).toBeGreaterThan(10);
    for (const linha of linhas) {
      const celulas = within(linha).getAllByRole("cell");
      expect(celulas[2]).toHaveTextContent(/^—$/); // fevereiro
    }
    expect(within(tabela).queryByText(moeda(999))).toBeNull();
  });

  it("abre os grupos da despesa operacional com os rótulos do plano de contas", async () => {
    const usuario = userEvent.setup();
    render(<Aba />);
    await screen.findByRole("table", { name: "DRE do ano" });
    expect(
      screen.queryByText("1 - CUSTOS E DESPESAS FIXAS - EQUIPE"),
    ).toBeNull();
    await usuario.click(
      screen.getByRole("button", { name: /Despesa operacional/ }),
    );
    expect(
      screen.getByText("1 - CUSTOS E DESPESAS FIXAS - EQUIPE"),
    ).toBeInTheDocument();
    expect(screen.getByText("10 - OUTROS CUSTOS")).toBeInTheDocument();
    expect(screen.getByText("SEM CATEGORIA")).toBeInTheDocument();
    // grupo sem nenhum valor no ano não vira linha
    expect(
      screen.queryByText("2 - CUSTOS E DESPESAS FIXAS - SEDE"),
    ).toBeNull();
  });

  it("lista as ressalvas como 'Mês — frase', só dos meses que têm", async () => {
    render(<Aba />);
    expect(
      await screen.findByText(
        "Nov — sem fatura de cartão no Tiny: despesa subestimada",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/^Jan —/)).toBeNull();
  });

  it("mostra a margem por linha, o serviço sem custo e a frase fixa", async () => {
    render(<Aba />);
    const tabela = await screen.findByRole("table", {
      name: "Margem por linha",
    });
    expect(within(tabela).getByText("Aparelho")).toBeInTheDocument();
    expect(within(tabela).getByText("Calibração")).toBeInTheDocument();
    expect(within(tabela).getByText("90,0%")).toBeInTheDocument();
    expect(
      within(tabela).getByText("sem custo direto rastreado"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Margem bruta sobre a receita bruta, antes dos impostos. Serviço não tem custo direto rastreado.",
      ),
    ).toBeInTheDocument();
  });

  it("mostra o rodapé do dbt", async () => {
    render(<Aba />);
    expect(await screen.findByText(/Atualizado pelo dbt em/)).toBeInTheDocument();
  });

  it("a falha mostra o aviso de erro", async () => {
    fetchResultado.mockRejectedValue(new Error("falhou"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<Aba />);
    expect(
      await screen.findByText("Não foi possível carregar o resultado."),
    ).toBeInTheDocument();
  });

  it("trocar o ano refaz a busca", async () => {
    const usuario = userEvent.setup();
    render(<Aba />);
    await screen.findByRole("table", { name: "DRE do ano" });
    expect(fetchResultado).toHaveBeenCalledWith(2026);
    await usuario.click(screen.getByRole("button", { name: "2025" }));
    await waitFor(() => expect(fetchResultado).toHaveBeenCalledWith(2025));
  });
});
