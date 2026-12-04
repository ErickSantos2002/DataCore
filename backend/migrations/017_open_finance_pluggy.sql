-- 017 — Open Finance pela Pluggy: o que o webhook recebe e o que ele mantém em dia.
--
-- POR QUÊ
-- O Tiny não tem saldo bancário. A Pluggy lê os bancos pelo Open Finance e avisa por
-- webhook (POST /pluggy/webhook) quando um item (uma conexão com um banco) é criado,
-- atualizado, dá erro ou é removido. A API grava o aviso e, nos de criação e
-- atualização, busca o item e as contas na Pluggy e guarda o saldo.
-- Criado em 04/12/2026, com a conta da Pluggy ainda em sandbox.
--
-- AS TRÊS TABELAS
-- - pluggy_eventos: todo aviso recebido, como veio. `event_id` é a chave: a Pluggy reenvia
--   o que não recebeu 2xx, e o reenvio não pode ser processado duas vezes.
-- - pluggy_itens: uma linha por conexão com banco, no último estado conhecido.
-- - pluggy_contas: uma linha por conta, com o saldo da última leitura. Não há histórico de
--   saldo ainda: o caixa projetado só precisa do saldo de hoje.
--
-- REVERSÃO
--   DROP TABLE operacao.pluggy_contas, operacao.pluggy_itens, operacao.pluggy_eventos;

BEGIN;

CREATE TABLE IF NOT EXISTS operacao.pluggy_eventos (
    event_id      TEXT        PRIMARY KEY,
    evento        TEXT        NOT NULL,
    item_id       UUID,
    payload       JSONB       NOT NULL,
    recebido_em   TIMESTAMPTZ NOT NULL DEFAULT now(),
    processado_em TIMESTAMPTZ,
    erro          TEXT
);

CREATE INDEX IF NOT EXISTS pluggy_eventos_item_idx
    ON operacao.pluggy_eventos (item_id, recebido_em DESC);

CREATE TABLE IF NOT EXISTS operacao.pluggy_itens (
    item_id         UUID        PRIMARY KEY,
    client_user_id  TEXT,
    banco           TEXT,
    status          TEXT,
    status_execucao TEXT,
    erro            TEXT,
    criado_em       TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em   TIMESTAMPTZ NOT NULL DEFAULT now(),
    removido_em     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS operacao.pluggy_contas (
    conta_id   TEXT          PRIMARY KEY,
    item_id    UUID          NOT NULL REFERENCES operacao.pluggy_itens (item_id),
    nome       TEXT          NOT NULL,
    tipo       TEXT          NOT NULL,
    subtipo    TEXT,
    numero     TEXT,
    saldo      NUMERIC(16,2),
    moeda      TEXT,
    lido_em    TIMESTAMPTZ   NOT NULL DEFAULT now()
);

COMMENT ON TABLE operacao.pluggy_eventos IS
    'Todo aviso do webhook da Pluggy, como veio. event_id evita processar reenvio duas vezes.';
COMMENT ON TABLE operacao.pluggy_itens IS
    'Conexões com banco pela Pluggy (Open Finance), no último estado conhecido.';
COMMENT ON TABLE operacao.pluggy_contas IS
    'Contas dos itens da Pluggy com o saldo da última leitura.';

-- O dono é o mesmo de `execucoes_job` (o usuário da aplicação), como na 016: é a API que
-- grava aqui. Quem lê `execucoes_job` sem ser dono (o usuário de leitura) ganha SELECT.
DO $$
DECLARE
    dono TEXT := (SELECT tableowner FROM pg_tables
                   WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
    r record;
BEGIN
    EXECUTE format('ALTER TABLE operacao.pluggy_eventos OWNER TO %I', dono);
    EXECUTE format('ALTER TABLE operacao.pluggy_itens OWNER TO %I', dono);
    EXECUTE format('ALTER TABLE operacao.pluggy_contas OWNER TO %I', dono);
    FOR r IN
        SELECT rolname FROM pg_roles
         WHERE NOT rolsuper AND rolname NOT LIKE 'pg\_%' AND rolname <> dono
           AND has_table_privilege(rolname, 'operacao.execucoes_job', 'SELECT')
    LOOP
        EXECUTE format('GRANT SELECT ON operacao.pluggy_eventos, operacao.pluggy_itens, '
                       'operacao.pluggy_contas TO %I', r.rolname);
    END LOOP;
END $$;

COMMIT;
