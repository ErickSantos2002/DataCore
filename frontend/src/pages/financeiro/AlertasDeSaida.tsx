import { useState } from "react";

import {
  Badge,
  Button,
  Card,
  CardTitle,
  RadioGroup,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { diaEMes } from "../../lib/datas";
import type { AlertaDeSaida } from "../../services/caixa";
import { rotuloDaConfianca } from "./caixa";
import { formatarMoeda } from "./financeiro";

type Filtro = "todas" | "altas";

function contagem(alertas: AlertaDeSaida[]): string {
  const altos = alertas.filter((a) => a.gravidade === "alta").length;
  const medios = alertas.filter((a) => a.gravidade === "media").length;
  return `${altos} ${altos === 1 ? "alto" : "altos"} · ${medios} ${
    medios === 1 ? "médio" : "médios"
  }`;
}

/** Saídas que fogem do padrão, da mais grave para a menos (a ordem vem da API). */
export default function AlertasDeSaida({
  alertas,
  onVerNoExtrato,
}: {
  alertas: AlertaDeSaida[];
  onVerNoExtrato: (alerta: AlertaDeSaida) => void;
}) {
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const visiveis =
    filtro === "altas"
      ? alertas.filter((a) => a.gravidade === "alta")
      : alertas;

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <CardTitle>Alertas de saída</CardTitle>
        {alertas.length > 0 && (
          <span className="text-sm text-conteudo-muted">
            {contagem(alertas)}
          </span>
        )}
      </div>

      {alertas.length > 0 && (
        <div className="mb-4">
          <RadioGroup
            name="filtro-alertas-de-saida"
            direction="row"
            value={filtro}
            onChange={(v) => setFiltro(v as Filtro)}
            options={[
              { value: "todas", label: "Todas" },
              { value: "altas", label: "Só altas" },
            ]}
          />
        </div>
      )}

      {visiveis.length === 0 ? (
        <p className="text-sm text-conteudo-muted">
          Nenhuma saída fora do padrão.
        </p>
      ) : (
        <Table>
          <TableHead>
            <TableRow>
              <TableHeaderCell>Gravidade</TableHeaderCell>
              <TableHeaderCell>Data</TableHeaderCell>
              <TableHeaderCell>Valor</TableHeaderCell>
              <TableHeaderCell>Contraparte</TableHeaderCell>
              <TableHeaderCell>Banco</TableHeaderCell>
              <TableHeaderCell>O que chamou atenção</TableHeaderCell>
              <TableHeaderCell>
                <span className="sr-only">Ações</span>
              </TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {visiveis.map((a) => (
              <TableRow key={a.alerta_id}>
                <TableCell>
                  <Badge
                    variant={
                      a.gravidade === "alta"
                        ? "danger"
                        : a.gravidade === "media"
                          ? "warning"
                          : "muted"
                    }
                  >
                    {rotuloDaConfianca(a.gravidade)}
                  </Badge>
                </TableCell>
                <TableCell>{diaEMes(a.data)}</TableCell>
                <TableCell>{formatarMoeda(a.valor)}</TableCell>
                <TableCell>{a.contraparte_nome ?? "—"}</TableCell>
                <TableCell>{a.banco ?? "—"}</TableCell>
                <TableCell>{a.explicacao}</TableCell>
                <TableCell>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Ver no extrato: ${a.contraparte_nome ?? "saída"} em ${diaEMes(a.data)}`}
                    onClick={() => onVerNoExtrato(a)}
                  >
                    Ver no extrato
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  );
}
