-- 026 — Notas criadas e emitidas no Tiny pelo Guardi (HS.OS), com cartão de confirmação.
--
-- POR QUÊ
-- Criar e emitir nota não se repete às cegas: a linha muda de estado ANTES de cada chamada
-- ao Tiny, e é ela que segura o segundo clique. Também é o registro de quem pediu o quê.
-- Spec: HS.OS, docs/superpowers/specs/2026-12-23-emitir-nota-pelo-guardi-design.md
-- Criada em 23/12/2026.
--
-- REVERSÃO
--   DROP TABLE operacao.notas_guardi;

BEGIN;

CREATE TABLE IF NOT EXISTS operacao.notas_guardi (
    id            BIGSERIAL   PRIMARY KEY,
    pedido        UUID        NOT NULL UNIQUE,
    usuario_id    INT         NOT NULL,
    tipo          TEXT        NOT NULL CHECK (tipo IN ('retorno_conserto', 'venda')),
    conteudo      JSONB       NOT NULL,
    id_tiny       TEXT        UNIQUE,
    estado        TEXT        NOT NULL DEFAULT 'criando'
                  CHECK (estado IN ('criando', 'pendente', 'emitindo', 'emitida',
                                    'rejeitada', 'falhou', 'desconhecido')),
    erro          TEXT,
    criado_em     TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE operacao.notas_guardi IS
    'Notas criadas no Tiny pelo Guardi. `pedido` é o id do cartão no HS.OS: repetido, não cria outra.';
COMMENT ON COLUMN operacao.notas_guardi.estado IS
    'falhou = o Tiny recusou criar, nada existe lá. desconhecido = caiu sem resposta: conferir no Tiny.';

-- Mesmo dono de `execucoes_job`, que é o usuário com que a API conecta (ver 012).
DO $$
DECLARE
    dono TEXT := (SELECT tableowner FROM pg_tables
                   WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
BEGIN
    EXECUTE format('ALTER TABLE operacao.notas_guardi OWNER TO %I', dono);
    EXECUTE format('ALTER SEQUENCE operacao.notas_guardi_id_seq OWNER TO %I', dono);
END $$;

GRANT SELECT ON operacao.notas_guardi TO dbt;

COMMIT;
