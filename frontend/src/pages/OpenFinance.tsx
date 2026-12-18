import React, { useCallback, useEffect, useState } from "react";

import { Alert, Button, Card } from "../design-system/ui";
import { formatarDinheiro } from "../lib/dinheiro";
import {
  criarConnectToken,
  fetchContasDoItem,
  fetchItens,
  type ContasDoItemAPI,
  type ItemConectadoAPI,
} from "../services/openFinance";

function formatarData(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString("pt-BR") : "—";
}

/**
 * Teste do Open Finance pela Pluggy (04/12/2026).
 *
 * ## Por que existe
 *
 * O Tiny não tem saldo bancário. Antes de construir a leitura dos bancos PJ,
 * esta tela prova o fluxo inteiro contra o banco fictício da Pluggy: pedir o
 * connect token, abrir o widget, consentir e ler contas e saldos.
 *
 * ## Quem grava
 *
 * A tela só lê. Quem grava item, contas e saldo é o webhook da Pluggy
 * (`POST /pluggy/webhook`), que chega logo depois da conexão e a cada
 * atualização. Só admin, no menu de Administração.
 */
const OpenFinance: React.FC = () => {
  const [abrindo, setAbrindo] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [dados, setDados] = useState<ContasDoItemAPI | null>(null);

  const [itens, setItens] = useState<ItemConectadoAPI[] | null>(null);
  const [erroLista, setErroLista] = useState<string | null>(null);

  const carregarItens = useCallback(async () => {
    setErroLista(null);
    try {
      setItens(await fetchItens());
    } catch {
      setErroLista("Não deu para ler as conexões gravadas.");
    }
  }, []);

  // Primeira leitura com a promessa no próprio efeito: chamar `carregarItens` daqui
  // é setState síncrono no efeito (react-hooks/set-state-in-effect, render em cascata).
  useEffect(() => {
    let vivo = true;
    fetchItens().then(
      (lista) => vivo && setItens(lista),
      () => vivo && setErroLista("Não deu para ler as conexões gravadas."),
    );
    return () => {
      vivo = false;
    };
  }, []);

  async function carregarContas(itemId: string) {
    setCarregando(true);
    setErro(null);
    try {
      setDados(await fetchContasDoItem(itemId));
    } catch {
      setErro("Não deu para ler as contas desse item na Pluggy.");
    } finally {
      setCarregando(false);
    }
  }

  async function conectar() {
    setAbrindo(true);
    setErro(null);
    try {
      const connectToken = await criarConnectToken();
      // Import sob demanda: o SDK só pesa para quem abre o widget.
      const { PluggyConnect } = await import("pluggy-connect-sdk");
      const widget = new PluggyConnect({
        connectToken,
        includeSandbox: true,
        onSuccess: ({ item }: { item: { id: string } }) => {
          void carregarContas(item.id);
          // O webhook pode demorar a gravar; a lista mostra o que já está lá.
          void carregarItens();
        },
        onError: () => {
          setErro("A conexão com o banco falhou dentro do widget da Pluggy.");
        },
      });
      await widget.init();
    } catch {
      setErro("Não deu para abrir o widget da Pluggy.");
    } finally {
      setAbrindo(false);
    }
  }

  return (
    <div className="space-y-6 p-4 sm:p-6">
      <Card padding="lg">
        <h1 className="text-3xl font-bold text-conteudo-heading">
          Open Finance (teste)
        </h1>
        <p className="mt-2 text-sm text-conteudo-muted">
          Conecta um banco pela Pluggy e mostra as contas e os saldos. A conta
          da Pluggy está em sandbox: escolha um “Pluggy Bank” no widget. Depois
          da conexão, a Pluggy avisa o DataCore e o saldo fica gravado.
        </p>
        <div className="mt-4">
          <Button onClick={() => void conectar()} loading={abrindo}>
            Conectar banco
          </Button>
        </div>
      </Card>

      {erroLista && <Alert variant="danger">{erroLista}</Alert>}

      {itens && (
        <Card padding="lg">
          <h2 className="text-xl font-semibold text-conteudo-heading">
            Conexões
          </h2>
          {itens.length === 0 ? (
            <p className="mt-2 text-sm text-conteudo-muted">
              Nenhuma conexão gravada ainda.
            </p>
          ) : (
            <table className="mt-4 w-full text-sm">
              <thead>
                <tr className="text-left text-conteudo-muted">
                  <th className="py-2">Banco</th>
                  <th className="py-2">Status</th>
                  <th className="py-2 text-right">Contas</th>
                  <th className="py-2">Atualizado na Pluggy</th>
                  <th className="py-2">Consentimento até</th>
                </tr>
              </thead>
              <tbody>
                {itens.map((i) => (
                  <tr key={i.item_id} className="border-t border-borda">
                    <td className="py-2">{i.banco ?? "Banco desconhecido"}</td>
                    <td className="py-2">
                      {i.status ?? "?"}
                      {i.erro && (
                        <span className="block text-xs text-conteudo-muted">
                          {i.erro}
                        </span>
                      )}
                    </td>
                    <td className="py-2 text-right tabular-nums">{i.contas}</td>
                    <td className="py-2">
                      {formatarData(i.atualizado_na_pluggy)}
                    </td>
                    <td className="py-2">
                      {formatarData(i.consentimento_expira)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      )}

      {erro && <Alert variant="danger">{erro}</Alert>}

      {carregando && (
        <p className="text-sm text-conteudo-muted">Lendo as contas…</p>
      )}

      {dados && !carregando && (
        <Card padding="lg">
          <h2 className="text-xl font-semibold text-conteudo-heading">
            {dados.banco ?? "Banco"}
          </h2>
          <p className="mt-1 text-xs text-conteudo-muted">
            Item {dados.item_id} · status {dados.status ?? "?"}
          </p>
          {dados.contas.length === 0 ? (
            <p className="mt-4 text-sm text-conteudo-muted">
              Nenhuma conta nesse item.
            </p>
          ) : (
            <table className="mt-4 w-full text-sm">
              <thead>
                <tr className="text-left text-conteudo-muted">
                  <th className="py-2">Conta</th>
                  <th className="py-2">Tipo</th>
                  <th className="py-2">Número</th>
                  <th className="py-2 text-right">Saldo</th>
                </tr>
              </thead>
              <tbody>
                {dados.contas.map((conta) => (
                  <tr key={conta.id} className="border-t border-borda">
                    <td className="py-2">{conta.nome}</td>
                    <td className="py-2">{conta.subtipo ?? conta.tipo}</td>
                    <td className="py-2">{conta.numero ?? "—"}</td>
                    <td className="py-2 text-right tabular-nums">
                      {conta.saldo === null
                        ? "—"
                        : formatarDinheiro(conta.saldo)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      )}
    </div>
  );
};

export default OpenFinance;
