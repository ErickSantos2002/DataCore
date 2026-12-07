import type { Classe, PosicaoBancaria } from "../../services/bancos";

/** Como a classe do lançamento aparece na tela. */
export const ROTULO_DA_CLASSE: Record<Classe, string> = {
  externo: "Externo",
  interno: "Entre contas",
  socio: "Sócio",
  aplicacao: "Aplicação",
  fatura_cartao: "Fatura de cartão",
};

// Categorias da Pluggy vêm em inglês; só as que aparecem no catálogo
// (docs/open-finance.md) ganham tradução. O resto volta cru: inventar
// tradução esconderia o que a Pluggy de fato mandou.
const ROTULO_DA_CATEGORIA: Record<string, string> = {
  "Transfer - PIX": "Transferência PIX",
  "Transfer - TED": "Transferência TED",
  "Transfer - DOC": "Transferência DOC",
  "Same person transfer": "Transferência entre contas",
  Taxes: "Impostos",
  "Fixed income": "Renda fixa",
  "Credit card payment": "Pagamento de fatura",
  "Bank fees": "Tarifas bancárias",
};

export function rotuloDaCategoria(categoria: string | null): string {
  if (!categoria) return "—";
  return ROTULO_DA_CATEGORIA[categoria] ?? categoria;
}

const DIAS_DE_AVISO_DO_CONSENTIMENTO = 30;
const MS_POR_DIA = 24 * 60 * 60 * 1000;

/**
 * Os avisos do topo da aba: conexão com erro, consentimento perto de vencer
 * (menos de 30 dias, ou já vencido) e banco conectado que ficou fora dos totais.
 */
export function avisosDaPosicao(
  posicao: PosicaoBancaria,
  hoje: Date,
): string[] {
  const avisos: string[] = [];
  for (const b of posicao.bancos) {
    if (!b.conectado) continue;
    if (b.erro) {
      avisos.push(`${b.banco}: a conexão deu erro (${b.erro}).`);
    }
    if (b.desatualizado) {
      avisos.push(
        b.atualizado_na_pluggy
          ? `${b.banco}: dados desatualizados, última atualização em ${new Date(b.atualizado_na_pluggy).toLocaleDateString("pt-BR")}.`
          : `${b.banco}: dados desatualizados, sem atualização registrada.`,
      );
    }
    if (b.consentimento_expira) {
      const dias = Math.ceil(
        (new Date(b.consentimento_expira).getTime() - hoje.getTime()) /
          MS_POR_DIA,
      );
      if (dias < DIAS_DE_AVISO_DO_CONSENTIMENTO) {
        avisos.push(
          dias < 0
            ? `${b.banco}: o consentimento venceu.`
            : `${b.banco}: o consentimento vence em ${dias} dia(s).`,
        );
      }
    }
  }
  for (const banco of posicao.totais.bancos_fora_do_total) {
    avisos.push(
      `${banco}: fora dos totais, sem regra de saldo ou saldo ainda não lido.`,
    );
  }
  return avisos;
}
