-- 019 — Conciliação: extrato bancário (Pluggy) x títulos do Tiny.
--
-- POR QUÊ
-- O job `conciliar_bancos` cruza as movimentações externas do extrato com as contas a
-- receber e a pagar do Tiny. O resultado precisa ficar guardado para a tela ler sem
-- refazer a conta, e a qualidade de cada rodada fica de histórico.
-- Criada em 07/12/2026.
--
-- O QUE MUDA
-- - conciliacao_rodadas: uma linha por execução do job, com o resumo de qualidade (jsonb).
-- - conciliacao_casamentos: os pares da última rodada (um título casa uma vez só).
--
-- REVERSÃO
--   DROP TABLE operacao.conciliacao_casamentos, operacao.conciliacao_rodadas;

BEGIN;

CREATE TABLE IF NOT EXISTS operacao.conciliacao_rodadas (
    id           BIGSERIAL   PRIMARY KEY,
    iniciada_em  TIMESTAMPTZ NOT NULL DEFAULT now(),
    janela_inicio DATE,
    qualidade    JSONB       NOT NULL
);

CREATE TABLE IF NOT EXISTS operacao.conciliacao_casamentos (
    id              BIGSERIAL     PRIMARY KEY,
    rodada_id       BIGINT        NOT NULL REFERENCES operacao.conciliacao_rodadas (id) ON DELETE CASCADE,
    transacao_id    TEXT          NOT NULL,
    lado            TEXT          NOT NULL CHECK (lado IN ('receber', 'pagar')),
    titulo_id       BIGINT        NOT NULL,
    forca           TEXT          NOT NULL CHECK (forca IN ('forte', 'provavel')),
    criterio        TEXT          NOT NULL CHECK (criterio IN ('R1', 'R1R', 'R2', 'R2R', 'R3', 'P1', 'P1R', 'P2')),
    grupo           INT,
    valor_movimento NUMERIC(15,2) NOT NULL,
    valor_titulo    NUMERIC(15,2) NOT NULL,
    UNIQUE (lado, titulo_id)
);

CREATE INDEX IF NOT EXISTS conciliacao_casamentos_transacao_idx
    ON operacao.conciliacao_casamentos (transacao_id);

COMMENT ON TABLE operacao.conciliacao_rodadas IS
    'Uma execução do job conciliar_bancos; qualidade guarda o resumo por lado e critério.';
COMMENT ON TABLE operacao.conciliacao_casamentos IS
    'Pares extrato x título da última rodada. Regravada inteira a cada execução.';

-- Dono e permissões iguais aos da 018: o dono é o de `execucoes_job` e quem lê ganha SELECT.
DO $$
DECLARE
    dono TEXT := (SELECT tableowner FROM pg_tables
                   WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
    r record;
BEGIN
    EXECUTE format('ALTER TABLE operacao.conciliacao_rodadas OWNER TO %I', dono);
    EXECUTE format('ALTER TABLE operacao.conciliacao_casamentos OWNER TO %I', dono);
    FOR r IN
        SELECT rolname FROM pg_roles
         WHERE NOT rolsuper AND rolname NOT LIKE 'pg\_%' AND rolname <> dono
           AND has_table_privilege(rolname, 'operacao.execucoes_job', 'SELECT')
    LOOP
        EXECUTE format('GRANT SELECT ON operacao.conciliacao_rodadas, '
                       'operacao.conciliacao_casamentos TO %I', r.rolname);
    END LOOP;
END $$;

COMMIT;
