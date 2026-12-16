import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { TabelaDeEmpresas } from "./TabelaDeEmpresas";

describe("TabelaDeEmpresas — abrir pelo teclado", () => {
  const empresa = {
    empresa: "11111111", nome: "Alfa Ltda", documento: "11.111.111/0001-11", grupo: "11111111", cnpjs_no_grupo: 1,
    titulos: 1, valor_devido: 100, valor_inadimplente: 100, maior_atraso: 40,
    status: "sem_contato" as const, proxima_data: null, ultimo_contato: null,
    valor_possivel_pagamento: 0,
  };
  function montar(onAbrir = vi.fn(), empresas = [empresa], onPesquisar = vi.fn()) {
    render(
      <TabelaDeEmpresas empresas={empresas} total={1} pagina={1} onPagina={vi.fn()} pesquisa=""
        onPesquisar={onPesquisar} ordenacao={{ campo: "valor", direcao: "desc" }} onOrdenar={vi.fn()}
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

  it("linha mostra o CNPJ e o grupo clicável", () => {
    const onAbrir = vi.fn();
    const onPesquisar = vi.fn();
    montar(onAbrir, [{ ...empresa, grupo: "11222333", cnpjs_no_grupo: 3 }], onPesquisar);
    expect(screen.getByText("11.111.111/0001-11")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "grupo: 3 CNPJs devendo" }));
    expect(onPesquisar).toHaveBeenCalledWith("11222333");
    expect(onAbrir).not.toHaveBeenCalled();
  });

  it("sem grupo quando é o único CNPJ", () => {
    montar();
    expect(screen.queryByText(/grupo:/)).not.toBeInTheDocument();
  });
});

describe("TabelaDeEmpresas — aviso do possível pagamento", () => {
  function montar(possivelNoFim?: number) {
    render(
      <TabelaDeEmpresas empresas={[]} total={0} pagina={1} onPagina={vi.fn()} pesquisa=""
        onPesquisar={vi.fn()} ordenacao={{ campo: "valor", direcao: "desc" }} onOrdenar={vi.fn()}
        onExportar={vi.fn()} onAbrir={vi.fn()} hoje={new Date(2026, 9, 9)} possivelNoFim={possivelNoFim} />,
    );
  }

  it("no plural, com a cor do possível pagamento", () => {
    montar(5);
    const aviso = screen.getByText("5 empresas com possível pagamento no banco, no fim da lista.");
    expect(aviso).toHaveClass("bg-tint-success");
  });

  it("no singular", () => {
    montar(1);
    expect(screen.getByText("1 empresa com possível pagamento no banco, no fim da lista.")).toBeInTheDocument();
  });

  it.each([undefined, 0])("sem aviso quando vale %s", (n) => {
    montar(n);
    expect(screen.queryByText(/no fim da lista/)).toBeNull();
  });
});
