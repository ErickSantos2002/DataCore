-- 018 — Base bancária: tudo o que a Pluggy entrega, guardado no datacore.
--
-- POR QUÊ
-- A 017 só guardava o saldo de hoje por conta. A aba Bancos do Gerenciamento Financeiro
-- precisa de extrato, saldo por dia, cartão, investimentos e empréstimos, e a Pluggy não
-- devolve histórico depois que o consentimento acaba. Esta migration cria o lugar onde a
-- sincronização grava esse material, preservando o `payload` original de cada registro.
-- Criada em 07/12/2026.
--
-- O QUE MUDA
-- - pluggy_itens: quando a Pluggy atualizou, próxima sincronização e fim do consentimento.
-- - pluggy_contas: banco, aplicação automática, cheque especial e dados do cartão.
-- - pluggy_saldos_diarios: uma linha por conta e dia (foto do saldo).
-- - pluggy_transacoes: extrato, com `valor_caixa` (sinal de caixa) e `classe`.
-- - pluggy_investimentos e pluggy_emprestimos: posição da última leitura.
--
-- REVERSÃO
--   DROP TABLE operacao.pluggy_emprestimos, operacao.pluggy_investimentos,
--              operacao.pluggy_transacoes, operacao.pluggy_saldos_diarios;
--   ALTER TABLE operacao.pluggy_contas
--       DROP COLUMN banco, DROP COLUMN aplicacao_automatica,
--       DROP COLUMN cheque_especial_limite, DROP COLUMN cheque_especial_usado,
--       DROP COLUMN cartao_limite, DROP COLUMN cartao_disponivel,
--       DROP COLUMN cartao_pagamento_minimo, DROP COLUMN cartao_vencimento;
--   ALTER TABLE operacao.pluggy_itens
--       DROP COLUMN atualizado_na_pluggy, DROP COLUMN proxima_sincronizacao,
--       DROP COLUMN consentimento_expira;

BEGIN;

ALTER TABLE operacao.pluggy_itens
    ADD COLUMN IF NOT EXISTS atualizado_na_pluggy  TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS proxima_sincronizacao TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS consentimento_expira  TIMESTAMPTZ;

ALTER TABLE operacao.pluggy_contas
    ADD COLUMN IF NOT EXISTS banco                    TEXT,
    ADD COLUMN IF NOT EXISTS aplicacao_automatica     NUMERIC,
    ADD COLUMN IF NOT EXISTS cheque_especial_limite   NUMERIC,
    ADD COLUMN IF NOT EXISTS cheque_especial_usado    NUMERIC,
    ADD COLUMN IF NOT EXISTS cartao_limite            NUMERIC,
    ADD COLUMN IF NOT EXISTS cartao_disponivel        NUMERIC,
    ADD COLUMN IF NOT EXISTS cartao_pagamento_minimo  NUMERIC,
    ADD COLUMN IF NOT EXISTS cartao_vencimento        DATE;

CREATE TABLE IF NOT EXISTS operacao.pluggy_saldos_diarios (
    conta_id             TEXT        NOT NULL REFERENCES operacao.pluggy_contas (conta_id),
    dia                  DATE        NOT NULL,
    saldo                NUMERIC,
    aplicacao_automatica NUMERIC,
    lido_em              TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (conta_id, dia)
);

CREATE TABLE IF NOT EXISTS operacao.pluggy_transacoes (
    transacao_id              TEXT        PRIMARY KEY,
    conta_id                  TEXT        NOT NULL REFERENCES operacao.pluggy_contas (conta_id),
    item_id                   UUID        NOT NULL,
    data                      DATE        NOT NULL,
    valor                     NUMERIC     NOT NULL,
    valor_caixa               NUMERIC     NOT NULL,
    tipo                      TEXT,
    descricao                 TEXT,
    descricao_bruta           TEXT,
    categoria                 TEXT,
    tipo_operacao             TEXT,
    metodo                    TEXT,
    status                    TEXT,
    contraparte_documento     TEXT,
    contraparte_tipo_documento TEXT,
    contraparte_nome          TEXT,
    classe                    TEXT        NOT NULL,
    fatura_id                 TEXT,
    payload                   JSONB       NOT NULL,
    lido_em                   TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS pluggy_transacoes_conta_data_idx
    ON operacao.pluggy_transacoes (conta_id, data DESC);
CREATE INDEX IF NOT EXISTS pluggy_transacoes_contraparte_idx
    ON operacao.pluggy_transacoes (contraparte_documento);

CREATE TABLE IF NOT EXISTS operacao.pluggy_investimentos (
    investimento_id TEXT        PRIMARY KEY,
    item_id         UUID        NOT NULL,
    tipo            TEXT,
    subtipo         TEXT,
    nome            TEXT,
    emissor         TEXT,
    saldo           NUMERIC,
    taxa            NUMERIC,
    tipo_taxa       TEXT,
    vencimento      DATE,
    data_posicao    DATE,
    payload         JSONB       NOT NULL,
    lido_em         TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS operacao.pluggy_emprestimos (
    emprestimo_id    TEXT        PRIMARY KEY,
    item_id          UUID        NOT NULL,
    produto          TEXT,
    valor_contratado NUMERIC,
    saldo_devedor    NUMERIC,
    parcelas_total   INT,
    parcelas_pagas   INT,
    vencimento_final DATE,
    payload          JSONB       NOT NULL,
    lido_em          TIMESTAMPTZ DEFAULT now()
);

COMMENT ON TABLE operacao.pluggy_saldos_diarios IS
    'Foto diária do saldo de cada conta da Pluggy (uma linha por conta e dia).';
COMMENT ON TABLE operacao.pluggy_transacoes IS
    'Extrato das contas da Pluggy. valor_caixa já vem com o sinal de caixa; payload guarda o original.';
COMMENT ON TABLE operacao.pluggy_investimentos IS
    'Posição de investimentos dos itens da Pluggy na última leitura.';
COMMENT ON TABLE operacao.pluggy_emprestimos IS
    'Empréstimos dos itens da Pluggy na última leitura.';

-- Dono e permissões iguais aos da 017: o dono é o de `execucoes_job` e quem lê ganha SELECT.
DO $$
DECLARE
    dono TEXT := (SELECT tableowner FROM pg_tables
                   WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
    r record;
BEGIN
    EXECUTE format('ALTER TABLE operacao.pluggy_saldos_diarios OWNER TO %I', dono);
    EXECUTE format('ALTER TABLE operacao.pluggy_transacoes OWNER TO %I', dono);
    EXECUTE format('ALTER TABLE operacao.pluggy_investimentos OWNER TO %I', dono);
    EXECUTE format('ALTER TABLE operacao.pluggy_emprestimos OWNER TO %I', dono);
    FOR r IN
        SELECT rolname FROM pg_roles
         WHERE NOT rolsuper AND rolname NOT LIKE 'pg\_%' AND rolname <> dono
           AND has_table_privilege(rolname, 'operacao.execucoes_job', 'SELECT')
    LOOP
        EXECUTE format('GRANT SELECT ON operacao.pluggy_saldos_diarios, operacao.pluggy_transacoes, '
                       'operacao.pluggy_investimentos, operacao.pluggy_emprestimos TO %I', r.rolname);
    END LOOP;
END $$;

COMMIT;
