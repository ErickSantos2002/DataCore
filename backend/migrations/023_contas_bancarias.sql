-- 023 — Conta bancária com chave estável: o histórico de saldo sobrevive à reconexão.
--
-- POR QUÊ
-- Reconectar um banco na Pluggy cria item_id e conta_id novos. O saldo diário
-- (`pluggy_saldos_diarios`) é gravado por conta_id, então a série do banco ficava cortada
-- na reconexão. A conta passa a ter uma chave estável (banco|tipo|subtipo|numero), igual antes e
-- depois da reconexão, e as leituras de histórico agrupam por ela.
-- Spec: docs/superpowers/specs/2026-12-09-reconexao-de-banco-design.md. Criada em 09/12/2026.
--
-- O QUE MUDA
-- - operacao.contas_bancarias: uma linha por conta da Pluggy, com `chave`, `escolhida`
--   (o item da conta está em `itens_escolhidos`) e `vigente` (escolhida e lida na última
--   sincronização do item, com 1 hora de folga — conta que sumiu da Pluggy deixa de ser
--   atualizada e sai de vigente). Sem número, a chave termina no conta_id (não junta nada).
--
-- REVERSÃO
--   DROP VIEW operacao.contas_bancarias;

BEGIN;

CREATE OR REPLACE VIEW operacao.contas_bancarias AS
    SELECT c.conta_id, c.item_id,
           COALESCE(c.banco, i.banco, 'Banco desconhecido') AS banco,
           c.tipo, c.numero,
           COALESCE(c.banco, i.banco, 'Banco desconhecido') || '|' || c.tipo || '|'
               || COALESCE(c.subtipo, '') || '|' || COALESCE(c.numero, c.conta_id::text) AS chave,
           (e.item_id IS NOT NULL) AS escolhida,
           (e.item_id IS NOT NULL
            AND c.lido_em >= max(c.lido_em) OVER (PARTITION BY c.item_id) - interval '1 hour') AS vigente,
           c.subtipo
      FROM operacao.pluggy_contas c
      JOIN operacao.pluggy_itens i ON i.item_id = c.item_id
      LEFT JOIN operacao.itens_escolhidos e ON e.item_id = c.item_id;

COMMENT ON VIEW operacao.contas_bancarias IS
    'Contas da Pluggy com chave estável (banco|tipo|subtipo|numero) que atravessa a reconexão; vigente = conta atual do item escolhido.';

-- Dono e permissões iguais aos da 020.
DO $$
DECLARE
    dono TEXT := (SELECT tableowner FROM pg_tables
                   WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
    r record;
BEGIN
    EXECUTE format('ALTER VIEW operacao.contas_bancarias OWNER TO %I', dono);
    FOR r IN
        SELECT rolname FROM pg_roles
         WHERE NOT rolsuper AND rolname NOT LIKE 'pg\_%' AND rolname <> dono
           AND has_table_privilege(rolname, 'operacao.pluggy_itens', 'SELECT')
    LOOP
        EXECUTE format('GRANT SELECT ON operacao.contas_bancarias TO %I', r.rolname);
    END LOOP;
END $$;

COMMIT;
