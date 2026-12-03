/**
 * Do que a API devolve para o que a calculadora guarda — sem React.
 *
 * A calculadora guarda tudo como texto mascarado ("1.234,56"), porque tudo
 * continua editável: nota faturada no nome do vendedor errado acontece, e o
 * Financeiro corrige à mão. Aqui só se converte; a conta continua em
 * `comissaoDeVendas.ts` e `comissaoDeServico.ts`.
 */

import type {
  DadosDaComissaoAPI,
  VendasDoVendedorAPI,
} from "../../services/comissao";
import type { VendedorDigitado } from "./comissaoDeVendas";

/** Um mês do seletor: `valor` no formato "2026-11". */
export interface MesDoSeletor {
  valor: string;
  rotulo: string;
}

const NOMES_DOS_MESES = [
  "janeiro",
  "fevereiro",
  "março",
  "abril",
  "maio",
  "junho",
  "julho",
  "agosto",
  "setembro",
  "outubro",
  "novembro",
  "dezembro",
];

/** "2026-11" a partir de ano e mês (1 a 12). */
export function chaveDoMes(ano: number, mes: number): string {
  return `${ano}-${String(mes).padStart(2, "0")}`;
}

/** "2026-11" → { ano: 2026, mes: 11 }. */
export function lerChaveDoMes(chave: string): { ano: number; mes: number } {
  const [ano, mes] = chave.split("-").map(Number);
  return { ano, mes };
}

/**
 * Os meses que o seletor oferece: do atual para trás, `quantidade` deles.
 * O atual entra porque alguém pode querer ver a parcial.
 */
export function mesesDoSeletor(hoje: Date, quantidade = 24): MesDoSeletor[] {
  const meses: MesDoSeletor[] = [];
  for (let i = 0; i < quantidade; i += 1) {
    const d = new Date(hoje.getFullYear(), hoje.getMonth() - i, 1);
    meses.push({
      valor: chaveDoMes(d.getFullYear(), d.getMonth() + 1),
      rotulo: `${NOMES_DOS_MESES[d.getMonth()]} de ${d.getFullYear()}`,
    });
  }
  return meses;
}

/** O mês que a calculadora abre: o anterior, que é o que se fecha. */
export function mesPadrao(hoje: Date): string {
  const d = new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1);
  return chaveDoMes(d.getFullYear(), d.getMonth() + 1);
}

/**
 * Número para o texto que o campo mostra: "1.234,56". Zero vira campo vazio,
 * para o placeholder "0,00" aparecer em vez de um zero que parece digitado.
 */
export function paraTexto(valor: number): string {
  if (!valor) return "";
  return valor.toLocaleString("pt-BR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/** Os valores de um vendedor da API, nos campos da linha. */
export function camposDoVendedor(
  dados: VendasDoVendedorAPI,
): Pick<
  VendedorDigitado,
  "inbound" | "recompra" | "outbound" | "semCanal" | "notasSemCanal"
> {
  return {
    inbound: paraTexto(dados.inbound),
    recompra: paraTexto(dados.recompra),
    outbound: paraTexto(dados.outbound),
    semCanal: dados.sem_canal,
    notasSemCanal: dados.notas_sem_canal,
  };
}

/** Uma linha por vendedor que vendeu no mês, já preenchida. */
export function vendedoresDoMes(
  dados: DadosDaComissaoAPI,
  novoId: () => string,
): VendedorDigitado[] {
  return dados.vendedores.map((v) => ({
    id: novoId(),
    nome: v.nome,
    inboundPlus: "",
    recomprasAtivas: "",
    ...camposDoVendedor(v),
  }));
}

/** O total sem canal do mês, para o aviso do topo. */
export function semCanalDoMes(dados: DadosDaComissaoAPI): {
  valor: number;
  notas: number;
} {
  return dados.vendedores.reduce(
    (soma, v) => ({
      valor: soma.valor + v.sem_canal,
      notas: soma.notas + v.notas_sem_canal,
    }),
    { valor: 0, notas: 0 },
  );
}
