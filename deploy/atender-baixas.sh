#!/usr/bin/env bash
# Atende o botão "Puxar baixas do Tiny" (contas a receber), na VPS.
#
# Roda a cada minuto pelo `datacore-baixas-receber.timer`. Sem pedido do tipo
# `baixas_receber` na fila (`operacao.pedidos_atualizacao`), sai calado. Com pedido, roda só
# a reconferência das contas a receber (`extrair_contas --tipo receber --so-reconferir`) e
# fecha o pedido com o resultado.
#
# É uma fila à parte da `atender-pedidos.sh`: um pedido de baixa não espera a atualização
# completa (notas → NFS-e → dbt), que leva bem mais.
#
# A carga vai com `ORIGEM_FORCADA=manual`: este script roda sob timer, mas quem disparou
# foi uma pessoa, e a tela de Importações tem que dizer isso.
#
# Códigos de saída do job: 0 = ok; 4 = alguns títulos não foram lidos do Tiny (o pedido
# fecha como sucesso, com aviso); qualquer outro (inclusive 1, exceção não tratada) = falha.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PREFIXO="${CONTAINER_PREFIXO:-erick_datacore-api}"

container_api() {
    docker ps --format '{{.Names}}' | grep -m1 "^${PREFIXO}" || true
}

fila() {
    local container
    container="$(container_api)"
    if [ -z "$container" ]; then
        echo "ERRO: nenhum container começando com '${PREFIXO}' está rodando." >&2
        return 1
    fi
    docker exec "$container" python -m app.jobs.pedido_atualizacao "$@"
}

# Se a carga agendada da mesma coisa estiver rodando agora, espera ela acabar em vez de
# rodar duas em paralelo contra as mesmas tabelas.
esperar_unidade() {
    while systemctl is-active --quiet "$1"; do
        echo "   $1 está rodando; aguardando terminar"
        sleep 15
    done
}

PEDIDO="$(fila pegar --tipo baixas_receber)"
if [ -z "$PEDIDO" ]; then
    exit 0
fi

echo "== $(date -Is) | pedido ${PEDIDO}: baixas de contas a receber =="

esperar_unidade "tiny-extrator@extrair_contas.service"
esperar_unidade "tiny-extrator-contas-varredura.service"
# Notas e estoque também falam com a API do Tiny, que aceita ~20 chamadas por minuto.
# A sobreposição com o extrair_notas do botão "Atualizar dados agora" é aceita: cada
# TinyAPI se ajusta ao limite e faz backoff. Já a carga diária de contas não espera o
# botão (execução curta).
esperar_unidade "tiny-extrator@extrair_notas.service"
esperar_unidade "tiny-extrator@extrair_estoque.service"

codigo=0
ORIGEM_FORCADA=manual "$DIR/rodar-job.sh" extrair_contas --tipo receber --so-reconferir || codigo=$?

case "$codigo" in
    0)
        fila concluir "$PEDIDO" sucesso
        echo "== $(date -Is) | pedido ${PEDIDO} concluído =="
        ;;
    4)
        fila concluir "$PEDIDO" sucesso "alguns títulos não foram lidos do Tiny — veja Importações"
        echo "== $(date -Is) | pedido ${PEDIDO} concluído, com títulos não lidos =="
        ;;
    *)
        fila concluir "$PEDIDO" falha "extrair_contas saiu com ${codigo}"
        echo "== $(date -Is) | pedido ${PEDIDO} FALHOU: extrair_contas saiu com ${codigo} ==" >&2
        exit 1
        ;;
esac
