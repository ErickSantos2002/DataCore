-- 024 — Baixa automática no Tiny das contas a receber já casadas com o extrato.
--
-- POR QUÊ
-- O botão de baixar no Tiny é pedido pela API e executado pela VPS (a API não fala com o
-- Tiny em nome do job). Pela fila `operacao.pedidos_atualizacao` passa o pedido, e agora
-- ele precisa levar parâmetros (quais títulos baixar). Cada tentativa de baixa vira uma
-- linha em `operacao.baixas_tiny`, que é o registro de auditoria e a trava contra baixar
-- o mesmo título duas vezes.
-- Criada em 15/12/2026.
--
-- O QUE MUDA
-- - pedidos_atualizacao.tipo aceita `baixar_receber`; coluna nova `parametros` (jsonb).
-- - baixas_tiny: uma linha por título tentado, com o resultado. O índice único parcial
--   deixa no máximo uma baixa `baixado` por título; erros e divergências se repetem.
--
-- REVERSÃO (só se não houver pedido `baixar_receber` na fila)
--   DROP TABLE operacao.baixas_tiny;
--   ALTER TABLE operacao.pedidos_atualizacao DROP COLUMN parametros;
--   ALTER TABLE operacao.pedidos_atualizacao DROP CONSTRAINT pedidos_atualizacao_tipo_check;
--   ALTER TABLE operacao.pedidos_atualizacao ADD CONSTRAINT pedidos_atualizacao_tipo_check
--       CHECK (tipo IN ('completa', 'baixas_receber'));

BEGIN;

ALTER TABLE operacao.pedidos_atualizacao
    DROP CONSTRAINT IF EXISTS pedidos_atualizacao_tipo_check;
ALTER TABLE operacao.pedidos_atualizacao
    ADD CONSTRAINT pedidos_atualizacao_tipo_check
    CHECK (tipo IN ('completa', 'baixas_receber', 'baixar_receber'));

ALTER TABLE operacao.pedidos_atualizacao
    ADD COLUMN IF NOT EXISTS parametros JSONB;

COMMENT ON COLUMN operacao.pedidos_atualizacao.parametros IS
    'Entrada do pedido, quando o tipo precisa de uma (baixar_receber: os títulos a baixar).';

CREATE TABLE IF NOT EXISTS operacao.baixas_tiny (
    id            BIGSERIAL   PRIMARY KEY,
    pedido_id     INT         REFERENCES operacao.pedidos_atualizacao (id),
    titulo_id     BIGINT      NOT NULL,
    id_tiny       TEXT        NOT NULL,
    transacao_id  TEXT,
    criterio      TEXT,
    valor         NUMERIC     NOT NULL,
    data_baixa    DATE,
    conta_destino TEXT,
    resultado     TEXT        NOT NULL
                  CHECK (resultado IN ('baixado', 'ja_pago_no_tiny', 'divergente', 'erro')),
    detalhe       TEXT,
    pedido_por    TEXT,
    criado_em     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS baixas_tiny_uma_baixa_por_titulo
    ON operacao.baixas_tiny (titulo_id)
    WHERE resultado = 'baixado';

COMMENT ON TABLE operacao.baixas_tiny IS
    'Auditoria das baixas feitas no Tiny pelo DataCore. Só uma linha `baixado` por título.';

-- Dono e permissões iguais aos da 019: o dono é o de `execucoes_job`; quem já lê ganha
-- leitura e escrita (a API e os jobs conectam com o mesmo usuário) e o `dbt` só lê.
DO $$
DECLARE
    dono TEXT := (SELECT tableowner FROM pg_tables
                   WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
    r record;
BEGIN
    EXECUTE format('ALTER TABLE operacao.baixas_tiny OWNER TO %I', dono);
    EXECUTE format('ALTER SEQUENCE operacao.baixas_tiny_id_seq OWNER TO %I', dono);
    FOR r IN
        SELECT rolname FROM pg_roles
         WHERE NOT rolsuper AND rolname NOT LIKE 'pg\_%' AND rolname <> dono
           AND has_table_privilege(rolname, 'operacao.execucoes_job', 'SELECT')
    LOOP
        EXECUTE format('GRANT SELECT ON operacao.baixas_tiny TO %I', r.rolname);
    END LOOP;
END $$;

COMMIT;
