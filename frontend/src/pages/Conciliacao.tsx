import { podeAcessar } from "../auth/permissoes";
import { useAuth } from "../hooks/useAuth";
import { CabecalhoContas } from "./contas/CabecalhoContas";
import AbaConciliacao from "./conciliacao/AbaConciliacao";

/**
 * Conciliação — página própria desde 2026-12-15.
 *
 * Morava como aba do Gerenciamento Financeiro, que é liberado só para pessoas
 * nomeadas (ids 1, 3 e 4). O time Financeiro precisa das pendências do extrato
 * x Tiny para baixar e cobrar, então a tela saiu de lá — como a Comissão em
 * 03/12. "É diretoria" é a mesma regra de `/financeiro` na matriz; quem não é
 * vê só a parte operacional, e a API corta o resto.
 * Spec: docs/superpowers/specs/2026-12-15-conciliacao-pagina-propria-design.md
 */
export default function Conciliacao() {
  const { user } = useAuth();
  const diretoria = podeAcessar("/financeiro", user);
  return (
    <div className="min-h-screen bg-surface-base p-6 transition-colors md:h-full md:min-h-0">
      <div className="flex flex-col gap-6">
        <CabecalhoContas
          titulo="Conciliação"
          descricao="O extrato dos bancos conferido contra os títulos e as notas do Tiny: o que baixar, o que cobrar e o que falta lançar."
          usuario={user}
        />
        <AbaConciliacao diretoria={diretoria} />
      </div>
    </div>
  );
}
