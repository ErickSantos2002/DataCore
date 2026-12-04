-- 016 — as regras da Calculadora de Comissão saem do código e vão para o banco.
--
-- POR QUÊ
-- Alíquotas, faixas de bônus, base e valor do rateio, a escada de metas de serviço e os
-- percentuais dos papéis estavam escritos em `comissaoDeVendas.ts` e `comissaoDeServico.ts`.
-- Qualquer mudança de regra dependia de alguém mexer em código e publicar. Agora a aba
-- "Regras" da calculadora edita (admin e financeiro, decisão do Erick em 04/12/2026).
--
-- UMA REGRA SÓ, A ATUAL (também decisão do Erick): não há vigência por mês. Reabrir um mês
-- antigo calcula com a regra de hoje. O histórico abaixo existe para saber quem mudou o quê
-- e quando — não para recalcular o passado.
--
-- Sem linha em `regras_comissao`, a API devolve as regras padrão (as que estavam no código
-- em 04/12/2026). A primeira gravação cria a linha.
--
-- REVERSÃO
--   DROP TABLE operacao.regras_comissao_historico, operacao.regras_comissao;
--   (a calculadora volta às regras padrão sozinha)

BEGIN;

CREATE TABLE IF NOT EXISTS operacao.regras_comissao (
    id            SMALLINT    PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    regras        JSONB       NOT NULL,
    alterado_em   TIMESTAMPTZ NOT NULL DEFAULT now(),
    alterado_por  TEXT        NOT NULL
);

CREATE TABLE IF NOT EXISTS operacao.regras_comissao_historico (
    id            BIGSERIAL   PRIMARY KEY,
    regras        JSONB       NOT NULL,
    alterado_em   TIMESTAMPTZ NOT NULL DEFAULT now(),
    alterado_por  TEXT        NOT NULL
);

COMMENT ON TABLE operacao.regras_comissao IS
    'As regras vigentes da Calculadora de Comissão (linha única, id = 1). Editadas pela '
    'aba Regras da tela; sem linha, a API usa as regras padrão.';
COMMENT ON TABLE operacao.regras_comissao_historico IS
    'Cada gravação das regras de comissão, com quem gravou. Só cresce.';

-- O dono é o mesmo de `execucoes_job` (o usuário da aplicação), como na 012: é a API que
-- grava aqui, e dono não precisa de GRANT.
DO $$
DECLARE dono TEXT := (SELECT tableowner FROM pg_tables
                       WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
BEGIN
    EXECUTE format('ALTER TABLE operacao.regras_comissao OWNER TO %I', dono);
    EXECUTE format('ALTER TABLE operacao.regras_comissao_historico OWNER TO %I', dono);
END $$;

COMMIT;
