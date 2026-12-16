import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import Conciliacao from "./Conciliacao";

/**
 * A página só decide quem é diretoria (a mesma regra de `/financeiro` na
 * matriz) e entrega isso à aba. O que cada visão mostra é testado em
 * `conciliacao/AbaConciliacao.test.tsx`.
 */
const usuario = vi.hoisted(() => ({
  atual: null as { id: number; username: string; role: string } | null,
}));
vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({ user: usuario.atual }),
}));

const recebido = vi.hoisted(() => vi.fn());
vi.mock("./conciliacao/AbaConciliacao", () => ({
  default: (props: { diretoria: boolean }) => {
    recebido(props);
    return `aba:${props.diretoria ? "diretoria" : "operacional"}`;
  },
}));

beforeEach(() => {
  recebido.mockClear();
});

describe("Conciliacao (página)", () => {
  it("tem o título da tela", () => {
    usuario.atual = { id: 2, username: "fabio", role: "financeiro" };
    render(<Conciliacao />);
    expect(
      screen.getByRole("heading", { name: "Conciliação" }),
    ).toBeInTheDocument();
  });

  it("papel financeiro fora dos ids nomeados vê a visão operacional", () => {
    usuario.atual = { id: 2, username: "fabio", role: "financeiro" };
    render(<Conciliacao />);
    expect(screen.getByText(/aba:operacional/)).toBeInTheDocument();
  });

  it("admin fora dos ids nomeados também vê a visão operacional", () => {
    usuario.atual = { id: 5, username: "ana", role: "admin" };
    render(<Conciliacao />);
    expect(screen.getByText(/aba:operacional/)).toBeInTheDocument();
  });

  it("a diretoria (ids 1, 3 e 4) vê tudo", () => {
    usuario.atual = { id: 1, username: "erick", role: "admin" };
    render(<Conciliacao />);
    expect(screen.getByText(/aba:diretoria/)).toBeInTheDocument();
  });
});
