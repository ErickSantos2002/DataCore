-- 022 — Tipo de pedido na fila `operacao.pedidos_atualizacao`.
--
-- POR QUÊ
-- A fila nasceu (012) só para o botão "Atualizar dados agora", com a regra de um pedido
-- aberto por vez. O botão de puxar baixas do contas a receber precisa da própria fila:
-- uma carga curta que não pode ficar esperando (nem bloquear) a atualização completa.
-- Então cada pedido ganha um `tipo`, e o índice único parcial passa a valer POR TIPO:
-- um aberto de cada tipo ao mesmo tempo, mas dez cliques no mesmo botão continuam
-- virando um pedido só.
--
-- Tipos: `completa` (notas → NFS-e → dbt, o botão de sempre) e `baixas_receber`.
-- As linhas já existentes ficam como `completa`, pelo DEFAULT.
--
-- REVERSÃO (só se não houver pedido `baixas_receber` aberto)
--   DROP INDEX operacao.pedidos_atualizacao_um_aberto_por_tipo;
--   CREATE UNIQUE INDEX pedidos_atualizacao_um_aberto
--       ON operacao.pedidos_atualizacao ((true)) WHERE concluido_em IS NULL;
--   ALTER TABLE operacao.pedidos_atualizacao DROP COLUMN tipo;

BEGIN;

ALTER TABLE operacao.pedidos_atualizacao
    ADD COLUMN IF NOT EXISTS tipo TEXT NOT NULL DEFAULT 'completa'
    CHECK (tipo IN ('completa', 'baixas_receber'));

DROP INDEX IF EXISTS operacao.pedidos_atualizacao_um_aberto;

CREATE UNIQUE INDEX IF NOT EXISTS pedidos_atualizacao_um_aberto_por_tipo
    ON operacao.pedidos_atualizacao (tipo)
    WHERE concluido_em IS NULL;

COMMENT ON COLUMN operacao.pedidos_atualizacao.tipo IS
    'completa = botão "Atualizar dados agora" (notas → NFS-e → dbt); baixas_receber = '
    'botão de puxar baixas do contas a receber. Um pedido aberto por tipo.';

-- O dono e o GRANT da 012 continuam valendo: só mudamos coluna e índice.

COMMIT;
