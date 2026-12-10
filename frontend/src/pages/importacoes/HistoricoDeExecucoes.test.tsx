import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Execucao } from "../../services/operacao";
import { HistoricoDeExecucoes } from "./HistoricoDeExecucoes";

function execucao(contagens: Record<string, unknown>): Execucao {
  return {
    id: 1,
    job: "dbt_build",
    inicio: "2026-12-10T08:00:00Z",
    fim: "2026-12-10T08:04:00Z",
    resultado: "sucesso",
    erros: 0,
    contagens,
    detalhe: null,
    argumentos: "dbt build",
    origem: "agendada",
    duracao_seg: 240,
  };
}

function renderizar(contagens: Record<string, unknown>) {
  render(
    <HistoricoDeExecucoes
      execucoes={[execucao(contagens)]}
      total={1}
      pagina={1}
      tamanho={20}
      carregando={false}
      importacoes={[]}
      filtro={{ job: "", de: "", ate: "", origem: "", apenasProblemas: false }}
      onFiltro={() => {}}
      onPagina={() => {}}
    />,
  );
}

describe("HistoricoDeExecucoes: nomes dos nos com aviso", () => {
  it("o texto de avisos leva os nomes no title", () => {
    renderizar({
      nos: 400,
      concluidos: 398,
      avisos: 2,
      erros: 0,
      nos_com_aviso: ["teste_a", "teste_b"],
    });
    const aviso = screen.getByText("2 avisos");
    expect(aviso).toHaveAttribute("title", "teste_a, teste_b");
    expect(screen.getByText(/400 nos/)).toBeInTheDocument();
  });

  it("execucao antiga, sem nos_com_aviso, nao tem title", () => {
    renderizar({ nos: 400, concluidos: 398, avisos: 2, erros: 0 });
    expect(screen.getByText("2 avisos")).not.toHaveAttribute("title");
  });

  it("lista vazia nao gera title", () => {
    renderizar({ nos: 4, concluidos: 4, avisos: 0, nos_com_aviso: [] });
    expect(screen.getByText("0 avisos")).not.toHaveAttribute("title");
  });
});
