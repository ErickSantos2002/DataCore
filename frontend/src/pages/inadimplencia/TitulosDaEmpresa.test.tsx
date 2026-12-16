import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { TituloDaCobranca } from "../../services/inadimplencia";
import { TitulosDaEmpresa } from "./TitulosDaEmpresa";

const titulo = (id: number, valor: number, extra: Partial<TituloDaCobranca> = {}) =>
  ({
    id, id_tiny: `T${id}`, vencimento: "2026-11-01", emissao: "2026-10-01",
    cliente_nome: "Alfa Ltda", cliente_cpf_cnpj: "11.111.111/0001-11", categoria: null,
    valor, saldo: valor, situacao: "aberto", ...extra,
  }) as unknown as TituloDaCobranca;

describe("TitulosDaEmpresa — possível pagamento", () => {
  it("o título com possível pagamento vai para o fim da lista, pintado", () => {
    render(
      <TitulosDaEmpresa
        hoje={new Date(2026, 11, 10)}
        titulos={[titulo(1, 900, { possivel_pagamento_em: "2026-12-05" }), titulo(2, 100), titulo(3, 50)]}
      />,
    );
    const linhas = within(screen.getAllByRole("table")[0]).getAllByRole("row").slice(1);
    expect(linhas.map((l) => within(l).getAllByRole("cell")[0].textContent)).toEqual(["T2", "T3", "T1"]);
    expect(linhas[2]).toHaveClass("bg-tint-success");
    expect(linhas[0]).not.toHaveClass("bg-tint-success");
  });

  it("títulos de CNPJs diferentes ficam na mesma tabela, sem título por filial", () => {
    render(
      <TitulosDaEmpresa
        hoje={new Date(2026, 11, 10)}
        titulos={[titulo(1, 100), titulo(2, 200, { cliente_cpf_cnpj: "11.111.111/0002-22", cliente_nome: "Alfa Filial" })]}
      />,
    );
    expect(screen.getAllByRole("table")).toHaveLength(1);
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Em atraso"]);
    expect(screen.getByText("Alfa Filial")).toBeInTheDocument();
  });
});
