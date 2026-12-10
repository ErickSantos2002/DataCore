import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { TabelaDeEmpresas } from "./TabelaDeEmpresas";

describe("TabelaDeEmpresas — abrir pelo teclado", () => {
  const empresa = {
    empresa: "11111111", nome: "Alfa Ltda", documento: "11.111.111/0001-11", filiais: 1,
    titulos: 1, valor_devido: 100, valor_inadimplente: 100, maior_atraso: 40,
    status: "sem_contato" as const, proxima_data: null, ultimo_contato: null,
    valor_possivel_pagamento: 0,
  };
  function montar(onAbrir = vi.fn(), empresas = [empresa]) {
    render(
      <TabelaDeEmpresas empresas={empresas} total={1} pagina={1} onPagina={vi.fn()} pesquisa=""
        onPesquisar={vi.fn()} ordenacao={{ campo: "valor", direcao: "desc" }} onOrdenar={vi.fn()}
        onExportar={vi.fn()} onAbrir={onAbrir} hoje={new Date(2026, 9, 9)} />,
    );
    return onAbrir;
  }

  it("o nome da empresa é um botão que abre uma vez só", () => {
    const onAbrir = montar();
    fireEvent.click(screen.getByRole("button", { name: "Alfa Ltda" }));
    expect(onAbrir).toHaveBeenCalledTimes(1);
    expect(onAbrir).toHaveBeenCalledWith("11111111");
  });

  it("clicar na linha continua abrindo", () => {
    const onAbrir = montar();
    fireEvent.click(screen.getByText("11.111.111/0001-11"));
    expect(onAbrir).toHaveBeenCalledTimes(1);
  });

  it("empresa toda coberta por possível pagamento ganha cor e o valor embaixo", () => {
    montar(vi.fn(), [{ ...empresa, valor_possivel_pagamento: 100 }]);
    expect(screen.getByText("Alfa Ltda").closest("tr")).toHaveClass("bg-tint-success");
    expect(screen.getByText(/possível pagamento/)).toHaveTextContent("R$ 100,00");
  });

  it("cobertura parcial mostra o valor sem pintar a linha", () => {
    montar(vi.fn(), [{ ...empresa, valor_possivel_pagamento: 40 }]);
    expect(screen.getByText("Alfa Ltda").closest("tr")).not.toHaveClass("bg-tint-success");
    expect(screen.getByText(/possível pagamento/)).toHaveTextContent("R$ 40,00");
  });

  it("sem possível pagamento não mostra nada a mais", () => {
    montar();
    expect(screen.queryByText(/possível pagamento/)).not.toBeInTheDocument();
  });
});
