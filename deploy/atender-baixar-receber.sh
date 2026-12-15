#!/usr/bin/env bash
# Atende o botão "Baixar no Tiny" (contas a receber já casadas com o extrato), na VPS.
#
# Roda a cada minuto pelo `datacore-baixar-receber.timer`. Sem pedido do tipo
# `baixar_receber` na fila (`operacao.pedidos_atualizacao`), sai calado. Com pedido, roda o
# job `baixar_receber` (que dá baixa no Tiny dos títulos listados no pedido), depois relê
# do Tiny todos os a receber em aberto (`extrair_contas --tipo receber --so-reconferir`) para o DataCore
# refletir as baixas, e fecha o pedido com o resultado.
#
# Fila à parte da `atender-pedidos.sh` e da `atender-baixas.sh`: cada botão tem a sua, e um
# pedido de baixa não espera a atualização completa.
#
# Tudo vai com `ORIGEM_FORCADA=manual`: este script roda sob timer, mas quem disparou foi
# uma pessoa, e a tela de Importações tem que dizer isso.
#
# Códigos do job `baixar_receber`: 0 = tudo baixado ou já pago; 4 = algum título divergente
# ou com erro (o pedido fecha como sucesso, com aviso); qualquer outro (1 = sem token,
# pedido sem títulos ou outra execução segurando a trava) = falha.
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

# Se outra coisa que escreve nas mesmas tabelas ou fala com o Tiny estiver rodando agora,
# espera ela acabar em vez de rodar duas em paralelo.
esperar_unidade() {
    while systemctl is-active --quiet "$1"; do
        echo "   $1 está rodando; aguardando terminar"
        sleep 15
    done
}

PEDIDO="$(fila pegar --tipo baixar_receber)"
if [ -z "$PEDIDO" ]; then
    exit 0
fi

echo "== $(date -Is) | pedido ${PEDIDO}: baixa no Tiny de contas a receber =="

esperar_unidade "tiny-extrator@extrair_contas.service"
esperar_unidade "tiny-extrator-contas-varredura.service"
# Notas e estoque também falam com a API do Tiny, que aceita ~20 chamadas por minuto.
# A sobreposição é aceita: cada TinyAPI se ajusta ao limite e faz backoff.
esperar_unidade "tiny-extrator@extrair_notas.service"
esperar_unidade "tiny-extrator@extrair_estoque.service"
# O "Puxar baixas" faz a mesma reconferência das contas a receber que fazemos no fim.
esperar_unidade "datacore-baixas-receber.service"

codigo=0
ORIGEM_FORCADA=manual "$DIR/rodar-job.sh" baixar_receber --pedido "$PEDIDO" || codigo=$?

# Só relê se alguma baixa foi tentada (0 e 4). Com 1 ou outro código nada mudou no Tiny.
reconferencia=0
if [ "$codigo" -eq 0 ] || [ "$codigo" -eq 4 ]; then
    ORIGEM_FORCADA=manual "$DIR/rodar-job.sh" extrair_contas --tipo receber --so-reconferir || reconferencia=$?
fi

# A reconferência falhar não desfaz as baixas: elas já aconteceram no Tiny. O pedido fecha
# como sucesso, com o aviso, para a tela não dizer que a baixa falhou.
aviso_reconferencia=""
if [ "$reconferencia" -ne 0 ]; then
    aviso_reconferencia=" (a releitura dos títulos no Tiny saiu com ${reconferencia}; o DataCore pode demorar a refletir)"
fi

case "$codigo" in
    0)
        if [ -n "$aviso_reconferencia" ]; then
            fila concluir "$PEDIDO" sucesso "${aviso_reconferencia# }"
        else
            fila concluir "$PEDIDO" sucesso
        fi
        echo "== $(date -Is) | pedido ${PEDIDO} concluído${aviso_reconferencia} =="
        ;;
    4)
        fila concluir "$PEDIDO" sucesso "alguns títulos não foram baixados — veja o resumo${aviso_reconferencia}"
        echo "== $(date -Is) | pedido ${PEDIDO} concluído, com títulos não baixados${aviso_reconferencia} =="
        ;;
    *)
        fila concluir "$PEDIDO" falha "baixar_receber saiu com ${codigo}"
        echo "== $(date -Is) | pedido ${PEDIDO} FALHOU: baixar_receber saiu com ${codigo} ==" >&2
        exit 1
        ;;
esac
