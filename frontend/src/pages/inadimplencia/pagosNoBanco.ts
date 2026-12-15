import { diaEMes } from "../../lib/datas";
import type { MotivoForaDaBaixa, TituloPagoNoBanco } from "../../services/inadimplencia";
import { diaEHora } from "../contas/lancarNoTiny";

/** A conta pura da lista "Pago no banco, falta baixar no Tiny": semanas, antigos e o texto da leitura. */

/** Acima disso o título deixa a lista principal: costuma ser sobra de conciliação, não baixa do dia. */
export const DIAS_PARA_ANTIGO = 90;

const MS_POR_DIA = 86_400_000;

/** Meia-noite UTC de um "AAAA-MM-DD": só a aritmética de dias, sem o fuso da máquina no meio. */
const diaEmUtc = (data: string) => {
  const [ano, mes, dia] = data.slice(0, 10).split("-").map(Number);
  return Date.UTC(ano, mes - 1, dia);
};

/** A segunda-feira da semana de um dia de calendário, "AAAA-MM-DD". */
export function segundaDaSemana(data: string): string {
  const instante = new Date(diaEmUtc(data));
  instante.setUTCDate(instante.getUTCDate() - ((instante.getUTCDay() + 6) % 7));
  const dois = (n: number) => String(n).padStart(2, "0");
  return `${instante.getUTCFullYear()}-${dois(instante.getUTCMonth() + 1)}-${dois(instante.getUTCDate())}`;
}

/** Antigo = pago no banco há mais de 90 dias (contados em dias de calendário, pelo dia local de `hoje`). */
export function separarAntigos(titulos: TituloPagoNoBanco[], hoje: Date) {
  const dia = Date.UTC(hoje.getFullYear(), hoje.getMonth(), hoje.getDate());
  const principais: TituloPagoNoBanco[] = [];
  const antigos: TituloPagoNoBanco[] = [];
  for (const t of titulos) {
    const idade = Math.round((dia - diaEmUtc(t.pago_em)) / MS_POR_DIA);
    (idade > DIAS_PARA_ANTIGO ? antigos : principais).push(t);
  }
  return { principais, antigos };
}

/** As semanas (pela segunda-feira do `pago_em`) que têm título, a mais recente primeiro. */
export function semanasDosTitulos(titulos: TituloPagoNoBanco[]): { value: string; label: string }[] {
  const segundas = [...new Set(titulos.map((t) => segundaDaSemana(t.pago_em)))].sort().reverse();
  return segundas.map((value) => ({ value, label: `Semana de ${diaEMes(value)}` }));
}

/** "Tiny lido hoje às 13:15", "Tiny lido em 08/12 às 13:15" ou "Tiny ainda não lido" (hora de Brasília). */
export function textoTinyLido(iso: string | null, agora: Date): string {
  if (!iso) return "Tiny ainda não lido";
  const [dia, hora] = diaEHora(iso).split(" ");
  const [diaDeHoje] = diaEHora(agora).split(" ");
  return dia === diaDeHoje ? `Tiny lido hoje às ${hora}` : `Tiny lido em ${dia} às ${hora}`;
}

/**
 * A etiqueta de "por que a baixa automática não pegou este título" (a regra é a da API,
 * `baixa_tiny.motivos_fora_da_baixa`). A variante é a cor do Badge, sempre com o texto junto.
 */
export const ETIQUETA_DO_MOTIVO: Record<MotivoForaDaBaixa, { texto: string; variante: "info" | "warning" | "danger" | "muted" }> = {
  ja_baixado: { texto: "Já baixado: puxe as baixas do Tiny", variante: "info" },
  parcial: { texto: "Parcial no Tiny: baixar à mão", variante: "warning" },
  fora_da_regra: { texto: "Fora da regra automática: baixar à mão", variante: "warning" },
  conta_nao_configurada: { texto: "Conta do banco sem conta no Tiny", variante: "muted" },
  baixa_com_erro: { texto: "Baixa automática falhou: conferir no Tiny", variante: "danger" },
  aguardando_pedido: { texto: "Pronto para a baixa automática", variante: "info" },
};
