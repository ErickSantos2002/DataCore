import { Plus, Trash2 } from "lucide-react";
import React, { useEffect, useMemo, useState } from "react";

import { Alert, Badge, Button, Card, CardTitle } from "../../design-system/ui";
import { mascaraDeDinheiro } from "../../lib/dinheiro";
import {
  fetchHistoricoDasRegras,
  salvarRegrasDeComissao,
  type GravacaoDeRegrasAPI,
  type RegrasVigentesAPI,
} from "../../services/comissao";
import {
  deFormulario,
  mascaraDePercentual,
  paraFormulario,
  type DegrauDoFormulario,
  type FaixaDoFormulario,
  type FormularioDeRegras,
} from "./formularioDeRegras";
import { REGRAS_PADRAO, problemasDasRegras } from "./regrasDeComissao";

export interface AbaRegrasProps {
  vigentes: RegrasVigentesAPI;
  /** Depois de gravar: a calculadora passa a usar as regras novas na hora. */
  onSalvo: (novas: RegrasVigentesAPI) => void;
}

const CAMPO = "input-cc text-right";

/** "04/12/2026 09:46" a partir do instante ISO da API. */
function quando(iso: string): string {
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Um campo de uma linha de tabela, com rótulo próprio para leitor de tela. */
function Campo({
  rotulo,
  sufixo,
  ...props
}: {
  rotulo: string;
  sufixo?: string;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <span className="flex items-center gap-1">
      <input className={CAMPO} aria-label={rotulo} {...props} />
      {sufixo && <span className="text-sm text-conteudo-muted">{sufixo}</span>}
    </span>
  );
}

/** Um campo solto, com o rótulo escrito acima. */
function CampoRotulado({
  rotulo,
  sufixo,
  ...props
}: {
  rotulo: string;
  sufixo?: string;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="flex flex-col gap-1.5 text-sm font-medium text-conteudo">
      {rotulo}
      <span className="flex items-center gap-1">
        {/* `aria-label` com o rótulo puro: o texto do <label> leva junto o
            sufixo "%", e o nome do campo viraria "Percentual do rateio%". */}
        <input className={`${CAMPO} w-40`} aria-label={rotulo} {...props} />
        {sufixo && <span className="text-conteudo-muted">{sufixo}</span>}
      </span>
    </label>
  );
}

const BOTAO_REMOVER =
  "rounded text-conteudo-faint transition-colors hover:text-danger focus:outline-none focus-visible:ring-2 focus-visible:ring-focus";

/**
 * Uma lista de faixas "a partir de R$ X vale Y", editável.
 *
 * `tipoDoValor` decide a máscara e o sufixo da segunda coluna: alíquota em
 * pontos percentuais, ou bônus em reais.
 */
function EditorDeFaixas({
  titulo,
  explicacao,
  faixas,
  tipoDoValor,
  rotuloDoValor,
  onMudar,
}: {
  titulo: string;
  explicacao: string;
  faixas: FaixaDoFormulario[];
  tipoDoValor: "percentual" | "dinheiro";
  rotuloDoValor: string;
  onMudar: (faixas: FaixaDoFormulario[]) => void;
}) {
  const mudar = (i: number, mudanca: Partial<FaixaDoFormulario>) =>
    onMudar(faixas.map((f, j) => (j === i ? { ...f, ...mudanca } : f)));
  const mascara =
    tipoDoValor === "percentual" ? mascaraDePercentual : mascaraDeDinheiro;

  return (
    <div>
      <h3 className="text-sm font-semibold text-conteudo-heading">{titulo}</h3>
      <p className="mb-2 text-xs text-conteudo-muted">{explicacao}</p>
      <table className="text-sm">
        <thead>
          <tr className="text-left text-xs uppercase text-conteudo-muted">
            <th className="pb-1 pr-3 font-medium">A partir de (R$)</th>
            <th className="pb-1 pr-3 font-medium">{rotuloDoValor}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {faixas.map((faixa, i) => (
            <tr key={i}>
              <td className="py-1 pr-3">
                <Campo
                  rotulo={`${titulo}: faixa ${i + 1}, a partir de`}
                  value={faixa.a_partir_de}
                  onChange={(e) =>
                    mudar(i, { a_partir_de: mascaraDeDinheiro(e.target.value) })
                  }
                />
              </td>
              <td className="py-1 pr-3">
                <Campo
                  rotulo={`${titulo}: faixa ${i + 1}, ${rotuloDoValor.toLowerCase()}`}
                  sufixo={tipoDoValor === "percentual" ? "%" : undefined}
                  value={faixa.valor}
                  onChange={(e) => mudar(i, { valor: mascara(e.target.value) })}
                />
              </td>
              <td className="py-1">
                <button
                  type="button"
                  aria-label={`${titulo}: remover a faixa ${i + 1}`}
                  className={BOTAO_REMOVER}
                  onClick={() => onMudar(faixas.filter((_, j) => j !== i))}
                >
                  <Trash2 size={14} aria-hidden="true" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Button
        variant="ghost"
        size="sm"
        icon={<Plus size={14} aria-hidden="true" />}
        onClick={() => onMudar([...faixas, { a_partir_de: "", valor: "" }])}
      >
        Adicionar faixa
      </Button>
    </div>
  );
}

/**
 * A aba "Regras" da Calculadora de Comissão.
 *
 * Edita as regras que a calculadora usa — alíquotas, bônus, rateio e a escada
 * de serviço — e grava no banco para todos. Uma regra só, a atual (decisão do
 * Erick em 04/12/2026): mudar aqui muda também o cálculo de qualquer mês que
 * alguém reabrir. O histórico embaixo diz quem mudou e quando.
 *
 * Grava o conjunto inteiro de uma vez, e só depois de conferir: as faixas só
 * fazem sentido juntas (ordem crescente, a primeira de alíquota em zero).
 */
export function AbaRegras({ vigentes, onSalvo }: AbaRegrasProps) {
  const [form, setForm] = useState<FormularioDeRegras>(() =>
    paraFormulario(vigentes.regras),
  );
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [salvoAgora, setSalvoAgora] = useState(false);
  const [historico, setHistorico] = useState<GravacaoDeRegrasAPI[]>([]);

  useEffect(() => {
    fetchHistoricoDasRegras().then(setHistorico, (falha) =>
      console.error("Erro ao buscar o histórico das regras:", falha),
    );
  }, []);

  const original = useMemo(
    () => JSON.stringify(paraFormulario(vigentes.regras)),
    [vigentes.regras],
  );
  const alterado = JSON.stringify(form) !== original;
  const problemas = useMemo(
    () => problemasDasRegras(deFormulario(form)),
    [form],
  );

  function mudar(mudanca: Partial<FormularioDeRegras>) {
    setForm((atual) => ({ ...atual, ...mudanca }));
    setSalvoAgora(false);
  }

  function mudarDegrau(i: number, mudanca: Partial<DegrauDoFormulario>) {
    mudar({
      degraus: form.degraus.map((d, j) => (j === i ? { ...d, ...mudanca } : d)),
    });
  }

  async function salvar() {
    setSalvando(true);
    setErro(null);
    try {
      const novas = await salvarRegrasDeComissao(deFormulario(form));
      onSalvo(novas);
      setForm(paraFormulario(novas.regras));
      setSalvoAgora(true);
      fetchHistoricoDasRegras().then(setHistorico, () => undefined);
    } catch (falha) {
      console.error("Erro ao gravar as regras:", falha);
      setErro(
        "Não foi possível gravar as regras. Confira os valores e tente de novo.",
      );
    } finally {
      setSalvando(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <CardTitle>Regras da comissão</CardTitle>
            <p className="mt-1 text-sm text-conteudo-muted">
              Valem para todos e para qualquer mês calculado. Ao gravar, a aba
              Cálculo passa a usar as regras novas na hora.
            </p>
            <p className="mt-2 text-sm text-conteudo-muted">
              {vigentes.padrao || !vigentes.alterado_em ? (
                <Badge variant="muted">regras padrão, nunca alteradas</Badge>
              ) : (
                <>
                  Última alteração em {quando(vigentes.alterado_em)} por{" "}
                  <strong>{vigentes.alterado_por}</strong>.
                </>
              )}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => mudar(paraFormulario(REGRAS_PADRAO))}
            >
              Preencher com o padrão
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!alterado || salvando}
              onClick={() => {
                setForm(paraFormulario(vigentes.regras));
                setErro(null);
              }}
            >
              Descartar alterações
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!alterado || salvando || problemas.length > 0}
              onClick={() => void salvar()}
            >
              {salvando ? "Gravando..." : "Gravar regras"}
            </Button>
          </div>
        </div>
      </Card>

      {problemas.length > 0 && (
        <Alert variant="warning" title="Corrija antes de gravar">
          <ul className="ml-4 list-disc">
            {problemas.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Alert>
      )}
      {erro && (
        <Alert variant="danger" title="As regras não foram gravadas">
          {erro}
        </Alert>
      )}
      {salvoAgora && !alterado && (
        <Alert variant="success" title="Regras gravadas">
          A calculadora já está usando as regras novas.
        </Alert>
      )}

      <Card>
        <CardTitle>Vendas</CardTitle>
        <div className="mt-4 grid gap-8 lg:grid-cols-2">
          <EditorDeFaixas
            titulo="Alíquota de inbound"
            explicacao="A faixa sai do total do vendedor no mês (os três canais). A primeira começa em zero."
            faixas={form.faixas_inbound}
            tipoDoValor="percentual"
            rotuloDoValor="Alíquota"
            onMudar={(faixas_inbound) => mudar({ faixas_inbound })}
          />
          <EditorDeFaixas
            titulo="Alíquota de recompra"
            explicacao="Mesma faixa pelo total do vendedor. A primeira começa em zero."
            faixas={form.faixas_recompra}
            tipoDoValor="percentual"
            rotuloDoValor="Alíquota"
            onMudar={(faixas_recompra) => mudar({ faixas_recompra })}
          />
          <EditorDeFaixas
            titulo="Bônus por desempenho"
            explicacao="Prêmio fixo pelo total do vendedor no mês. Abaixo da primeira faixa, sem bônus."
            faixas={form.faixas_bonus}
            tipoDoValor="dinheiro"
            rotuloDoValor="Bônus (R$)"
            onMudar={(faixas_bonus) => mudar({ faixas_bonus })}
          />
          <div className="flex flex-col gap-4">
            <CampoRotulado
              rotulo="Alíquota de outbound (fixa)"
              sufixo="%"
              value={form.aliquota_outbound}
              onChange={(e) =>
                mudar({
                  aliquota_outbound: mascaraDePercentual(e.target.value),
                })
              }
            />
          </div>
        </div>
      </Card>

      <Card>
        <CardTitle>Rateio</CardTitle>
        <p className="mt-1 text-sm text-conteudo-muted">
          Um percentual do faturamento da equipe de vendas, dividido por todos
          os vendedores da lista. É piso, não acréscimo, e só é pago a quem
          alcança o mínimo do vendedor.
        </p>
        <div className="mt-4 flex flex-wrap gap-6">
          <CampoRotulado
            rotulo="Percentual do rateio"
            sufixo="%"
            value={form.rateio_percentual}
            onChange={(e) =>
              mudar({ rateio_percentual: mascaraDePercentual(e.target.value) })
            }
          />
          <CampoRotulado
            rotulo="Faturamento mínimo da equipe (R$)"
            value={form.rateio_minimo_equipe}
            onChange={(e) =>
              mudar({ rateio_minimo_equipe: mascaraDeDinheiro(e.target.value) })
            }
          />
          <CampoRotulado
            rotulo="Faturamento mínimo do vendedor (R$)"
            value={form.rateio_minimo_vendedor}
            onChange={(e) =>
              mudar({
                rateio_minimo_vendedor: mascaraDeDinheiro(e.target.value),
              })
            }
          />
        </div>
      </Card>

      <Card>
        <CardTitle>Incentivos</CardTitle>
        <div className="mt-4 flex flex-wrap items-end gap-6">
          <CampoRotulado
            rotulo="Adicional do Inbound Plus"
            sufixo="%"
            value={form.adicional_inbound_plus}
            onChange={(e) =>
              mudar({
                adicional_inbound_plus: mascaraDePercentual(e.target.value),
              })
            }
          />
          <CampoRotulado
            rotulo="Prêmio por recompra ativa (R$)"
            value={form.premio_recompra_ativa}
            onChange={(e) =>
              mudar({
                premio_recompra_ativa: mascaraDeDinheiro(e.target.value),
              })
            }
          />
          <label className="flex items-center gap-2 pb-2 text-sm text-conteudo">
            <input
              type="checkbox"
              className="h-4 w-4 rounded focus-visible:ring-2 focus-visible:ring-focus"
              checked={form.incentivos_ativos}
              onChange={(e) => mudar({ incentivos_ativos: e.target.checked })}
            />
            Incentivos ativos (entram no valor a pagar)
          </label>
        </div>
      </Card>

      <Card>
        <CardTitle>Serviço</CardTitle>
        <p className="mt-1 text-sm text-conteudo-muted">
          A escada de metas roda sobre o faturamento de serviços do mês: vale o
          maior degrau alcançado, e ele dá um valor de referência. Cada papel
          recebe o seu percentual desse valor.
        </p>
        <div className="mt-4 flex flex-wrap gap-6">
          <CampoRotulado
            rotulo="Percentual sobre o faturamento de serviços"
            sufixo="%"
            value={form.servico_percentual}
            onChange={(e) =>
              mudar({ servico_percentual: mascaraDePercentual(e.target.value) })
            }
          />
        </div>

        <h3 className="mt-6 text-sm font-semibold text-conteudo-heading">
          Escada de metas
        </h3>
        <table className="mt-2 text-sm">
          <thead>
            <tr className="text-left text-xs uppercase text-conteudo-muted">
              <th className="pb-1 pr-3 font-medium">Meta (R$)</th>
              <th className="pb-1 pr-3 font-medium">Conta</th>
              <th className="pb-1 pr-3 font-medium">Prêmio (R$)</th>
              <th className="pb-1 pr-3 font-medium">Soma o percentual</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {form.degraus.map((d, i) => (
              <tr key={i}>
                <td className="py-1 pr-3">
                  <Campo
                    rotulo={`Degrau ${i + 1}: meta`}
                    value={d.piso}
                    onChange={(e) =>
                      mudarDegrau(i, {
                        piso: mascaraDeDinheiro(e.target.value),
                      })
                    }
                  />
                </td>
                <td className="py-1 pr-3">
                  <select
                    className="input-cc"
                    aria-label={`Degrau ${i + 1}: conta a partir de ou acima de`}
                    value={d.piso_inclusivo ? "a_partir" : "acima"}
                    onChange={(e) =>
                      mudarDegrau(i, {
                        piso_inclusivo: e.target.value === "a_partir",
                      })
                    }
                  >
                    <option value="a_partir">a partir da meta</option>
                    <option value="acima">acima da meta</option>
                  </select>
                </td>
                <td className="py-1 pr-3">
                  <Campo
                    rotulo={`Degrau ${i + 1}: prêmio`}
                    value={d.premio}
                    onChange={(e) =>
                      mudarDegrau(i, {
                        premio: mascaraDeDinheiro(e.target.value),
                      })
                    }
                  />
                </td>
                <td className="py-1 pr-3 text-center">
                  <input
                    type="checkbox"
                    aria-label={`Degrau ${i + 1}: soma o percentual`}
                    className="h-4 w-4 rounded focus-visible:ring-2 focus-visible:ring-focus"
                    checked={d.com_percentual}
                    onChange={(e) =>
                      mudarDegrau(i, { com_percentual: e.target.checked })
                    }
                  />
                </td>
                <td className="py-1">
                  <button
                    type="button"
                    aria-label={`Remover o degrau ${i + 1}`}
                    className={BOTAO_REMOVER}
                    onClick={() =>
                      mudar({ degraus: form.degraus.filter((_, j) => j !== i) })
                    }
                  >
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Button
          variant="ghost"
          size="sm"
          icon={<Plus size={14} aria-hidden="true" />}
          onClick={() =>
            mudar({
              degraus: [
                ...form.degraus,
                {
                  piso: "",
                  piso_inclusivo: true,
                  premio: "",
                  com_percentual: true,
                },
              ],
            })
          }
        >
          Adicionar degrau
        </Button>

        <h3 className="mt-6 text-sm font-semibold text-conteudo-heading">
          Percentual de cada papel
        </h3>
        <p className="mb-2 text-xs text-conteudo-muted">
          Na ordem em que as linhas abrem na aba Cálculo.
        </p>
        <div className="flex flex-wrap items-end gap-4">
          {form.percentuais_dos_papeis.map((p, i) => (
            <span key={i} className="flex items-center gap-2">
              <Campo
                rotulo={`Papel ${i + 1}: percentual`}
                sufixo="%"
                value={p}
                onChange={(e) =>
                  mudar({
                    percentuais_dos_papeis: form.percentuais_dos_papeis.map(
                      (atual, j) =>
                        j === i ? mascaraDePercentual(e.target.value) : atual,
                    ),
                  })
                }
              />
              <button
                type="button"
                aria-label={`Remover o papel ${i + 1}`}
                className={BOTAO_REMOVER}
                onClick={() =>
                  mudar({
                    percentuais_dos_papeis: form.percentuais_dos_papeis.filter(
                      (_, j) => j !== i,
                    ),
                  })
                }
              >
                <Trash2 size={14} aria-hidden="true" />
              </button>
            </span>
          ))}
          <Button
            variant="ghost"
            size="sm"
            icon={<Plus size={14} aria-hidden="true" />}
            onClick={() =>
              mudar({
                percentuais_dos_papeis: [...form.percentuais_dos_papeis, "100"],
              })
            }
          >
            Adicionar papel
          </Button>
        </div>
      </Card>

      <Card>
        <CardTitle>Histórico de alterações</CardTitle>
        {historico.length === 0 ? (
          <p className="mt-2 text-sm text-conteudo-muted">
            Nenhuma alteração gravada ainda.
          </p>
        ) : (
          <ul className="mt-2 flex flex-col gap-1 text-sm text-conteudo">
            {historico.map((h) => (
              <li key={`${h.alterado_em}-${h.alterado_por}`}>
                {quando(h.alterado_em)} — <strong>{h.alterado_por}</strong>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
