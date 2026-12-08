# Para a sessão do HS.OS — caixa com saldo real (skill `caixa-projetado` do Midas)

Escrito pela sessão do DataCore em 08/12/2026. **Não editei o HS.OS**: isto é o pedido de
mudança na skill `backend/skills/caixa-projetado/SKILL.md`. Spec completa no DataCore:
`docs/superpowers/specs/2026-12-08-caixa-com-saldo-real-design.md`.

## O que mudou na `gold.caixa_semanal`

O saldo dos bancos chega agora pelo Open Finance (Pluggy). A tabela continua com uma linha
por semana (0 a 12) e **nenhuma coluna antiga mudou de nome ou de sentido**. Mudou:

1. **`data_referencia`** é o dia do saldo (a Pluggy lê às 12h30, sem a tarde), ou o
   seguinte se lido depois das 18h; nunca antes de hoje. Na prática, hoje. A manhã pode
   contar duas vezes — erro no lado pessimista, de propósito.
2. **Já resolvido no banco sai das contas.** Título aberto no Tiny que a conciliação casou
   com o extrato (casamento forte) já está no saldo: saiu do a receber e do a pagar.
   Por isso a entrada vencida esperada caiu (hoje ~R$ 165 mil a menos no acumulado): era
   dinheiro que já tinha entrado e só faltava a baixa no Tiny.
3. **Colunas novas** (os valores de saldo e piso se repetem em toda linha):

| Coluna | O que é |
|---|---|
| `saldo_inicial` | Disponível somado dos bancos (Santander com a aplicação automática). **Nulo** se algum banco ou a conciliação não atualiza há mais de 3 dias — nunca soma parcial nem dinheiro contado duas vezes. |
| `saldo_lido_em` | Quando o banco mais atrasado atualizou. |
| `saldo_motivo` | Por que o saldo é nulo (ex.: "Itaú sem atualização desde 03/12"). Nulo quando vale. |
| `saldo_projetado` | `saldo_inicial` + `fluxo_acumulado`: saldo no fim da semana. |
| `saldo_projetado_conservador` | `saldo_inicial` + `fluxo_acumulado_conservador`: o pessimista. |
| `piso_sugerido` | Mediana do que saiu do banco em 4 semanas seguidas (últimas 26). Fora retirada de sócio, aplicação e transferência entre contas. Hoje ~R$ 593 mil. |
| `semana_abaixo_do_piso` | Primeira semana em que o pessimista fica abaixo do piso. Nula se nenhuma. |
| `entrada_ja_recebida_no_banco` | A receber aberto no Tiny que já entrou no banco (valor de face, por semana). Só conferência. |
| `saida_ja_paga_no_banco` | A pagar aberto no Tiny que já saiu do banco. Só conferência. |

## O que a skill deve fazer

- **Não pedir o saldo quando `saldo_inicial` vier preenchido.** Usar ele, dizendo de quando
  é (`saldo_lido_em`). Se a pessoa informar outro saldo, o informado vale.
- **Saldo nulo:** dizer por quê (`saldo_motivo`) e cair no comportamento de hoje (pedir o
  saldo ou responder "quanto precisa ter em conta").
- **Veredito pelo piso**, não pelo zero: "o saldo pessimista fica acima do piso nas 13
  semanas" ou "fura o piso na semana X (DD/MM a DD/MM)". O zero continua valendo como
  alerta mais grave.
- **Piso é sugestão**, dito assim: "pelo histórico, um colchão de ~4 semanas de saída é
  R$ X". O Erick e o Nicholson decidem o piso deles.
- **Uma linha de conferência** quando as colunas de "já no banco" somarem algo: "R$ X a
  receber e R$ Y a pagar já resolvidos no banco, ainda sem baixa no Tiny — fora da conta".
- **Ressalva (1) muda:** deixa de ser "é fluxo, não saldo" quando há saldo; vira "saldo
  do banco de DD/MM HH:MM".

## Consulta 2 reescrita

O `NULL` continua sendo o saldo informado pela pessoa; sem ele, vale o do banco.

```sql
WITH c AS (SELECT * FROM gold.caixa_semanal),
s AS (SELECT coalesce(NULL::numeric, (SELECT saldo_inicial FROM c LIMIT 1)) AS saldo_hoje,
             NULL::numeric IS NOT NULL                                   AS informado),
pior AS (
  SELECT semana, inicio_semana, fim_semana, fluxo_acumulado_conservador
    FROM c ORDER BY fluxo_acumulado_conservador, semana LIMIT 1),
base AS (SELECT saldo_lido_em, saldo_motivo, piso_sugerido,
                round(sum(entrada_ja_recebida_no_banco) OVER ()) AS ja_recebido_no_banco,
                round(sum(saida_ja_paga_no_banco) OVER ())       AS ja_pago_no_banco
           FROM c LIMIT 1),
abaixo AS (
  SELECT min(c.semana) AS semana
    FROM c CROSS JOIN s CROSS JOIN base b
   WHERE s.saldo_hoje + c.fluxo_acumulado_conservador < b.piso_sugerido)
SELECT (SELECT data_referencia FROM c LIMIT 1)                          AS data_referencia,
       round(s.saldo_hoje)                                              AS saldo_hoje,
       CASE WHEN s.informado THEN 'informado' WHEN s.saldo_hoje IS NOT NULL
            THEN 'banco' END                                            AS origem_do_saldo,
       b.saldo_lido_em, b.saldo_motivo,
       round(b.piso_sugerido)                                           AS piso_sugerido,
       round((SELECT sum(fluxo_liquido) FROM c))                        AS fluxo_13_semanas,
       pior.semana                                                      AS semana_mais_apertada,
       to_char(pior.inicio_semana, 'DD/MM') || ' a ' || to_char(pior.fim_semana, 'DD/MM')
                                                                        AS periodo_mais_apertado,
       round(s.saldo_hoje + pior.fluxo_acumulado_conservador)           AS saldo_minimo_pessimista,
       round(greatest(0, -pior.fluxo_acumulado_conservador))            AS precisa_ter_em_conta_hoje,
       a.semana                                                         AS semana_abaixo_do_piso,
       (SELECT to_char(inicio_semana, 'DD/MM') || ' a ' || to_char(fim_semana, 'DD/MM')
          FROM c WHERE c.semana = a.semana)                             AS periodo_abaixo_do_piso,
       CASE WHEN s.saldo_hoje IS NULL THEN
              CASE WHEN pior.fluxo_acumulado_conservador >= 0
                   THEN 'sem saldo; o fluxo não fica negativo nem no pessimista'
                   ELSE 'sem saldo; é preciso ter em conta hoje pelo menos precisa_ter_em_conta_hoje' END
            WHEN s.saldo_hoje + pior.fluxo_acumulado_conservador < 0
              THEN 'o saldo NÃO cobre: fica negativo na semana mais apertada'
            WHEN a.semana IS NOT NULL
              THEN 'cobre, mas fura o piso sugerido na semana_abaixo_do_piso'
            ELSE 'cobre as 13 semanas acima do piso sugerido, mesmo no pessimista' END
                                                                        AS veredito,
       b.ja_recebido_no_banco, b.ja_pago_no_banco
  FROM s CROSS JOIN pior CROSS JOIN base b CROSS JOIN abaixo a;
```

O bloco da importação (`imp`) e as contagens de confiança da consulta atual continuam
iguais: junte-os a esta.

## Quando entra no ar

No DataCore em 08/12/2026. O primeiro `saldo_inicial` preenchido sai no primeiro build
do dbt depois da sincronização da Pluggy do dia (15:30 UTC → build 17:45 UTC).
