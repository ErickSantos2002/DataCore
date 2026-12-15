#!/usr/bin/env bash
# Roda um job do extrator dentro do container da API, na VPS.
#
# Uso:  ./rodar-job.sh extrair_notas --dias 14
#
# Por que resolver o container pelo PREFIXO do nome: o EasyPanel/Swarm troca o sufixo do
# nome a cada redeploy (erick_datacore-api.1.<hash>), então um nome fixo quebra na
# primeira publicação. Mesmo cuidado que o backup do Postgres já toma.
set -euo pipefail

PREFIXO="${CONTAINER_PREFIXO:-erick_datacore-api}"
JOB="${1:?uso: rodar-job.sh <extrair_notas|extrair_contas|extrair_estoque|importar_nfse|sincronizar_pluggy|conciliar_bancos|baixar_receber> [argumentos]}"
shift

# De onde veio o disparo. Quem sabe e este script, nao o job: o mesmo comando roda pelo
# timer as 04:00 e pela mao de alguem as 15:00. `INVOCATION_ID` so existe quando o systemd
# executa a unidade — e a estatistica de duracao da tela de Importacoes depende disso para
# nao misturar backfill de 7 horas com a carga diaria de 35 minutos.
#
# if/fi e NAO `[ -n "..." ] && ORIGEM=agendada`: com `set -e`, o teste falso devolve 1 e
# derruba o script inteiro sem imprimir nada. Esse padrao ja custou uma noite neste projeto.
#
# `ORIGEM_FORCADA` vence o INVOCATION_ID: o `atender-pedidos.sh` roda sob um timer (logo
# com INVOCATION_ID), mas executa o clique de alguém no botão da tela, que é manual.
ORIGEM_JOB="manual"
if [ -n "${INVOCATION_ID:-}" ]; then
    ORIGEM_JOB="agendada"
fi
if [ -n "${ORIGEM_FORCADA:-}" ]; then
    ORIGEM_JOB="$ORIGEM_FORCADA"
fi

CONTAINER="$(docker ps --format '{{.Names}}' | grep -m1 "^${PREFIXO}" || true)"
if [ -z "$CONTAINER" ]; then
    echo "ERRO: nenhum container começando com '${PREFIXO}' está rodando." >&2
    exit 1
fi

echo "== $(date -Is) | ${JOB} em ${CONTAINER} =="
docker exec -e DATACORE_ORIGEM_JOB="$ORIGEM_JOB" "$CONTAINER" python -m "app.jobs.${JOB}" "$@"
