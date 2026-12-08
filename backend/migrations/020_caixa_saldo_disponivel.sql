-- 020 — Caixa com saldo real: disponível na foto diária e a view dos itens escolhidos.
--
-- POR QUÊ
-- O caixa projetado do dbt (`gold.caixa_saldo_inicial`) precisa do saldo disponível de
-- cada banco. A regra do disponível (Santander = saldo + aplicação automática; Itaú e
-- Bradesco = só o saldo) mora em `app/core/bancos.py`; o Python grava o resultado na foto
-- e o dbt só lê — a regra não é reescrita em SQL. Pelo mesmo motivo, "um item por banco"
-- vira uma view, lida pela conciliação (Python) e pelo dbt.
-- Spec: docs/superpowers/specs/2026-12-08-caixa-com-saldo-real-design.md. Criada em 08/12/2026.
--
-- O QUE MUDA
-- - pluggy_saldos_diarios.disponivel: nulo nas fotos antigas e nas contas de cartão.
-- - operacao.itens_escolhidos: o item mais recente por banco, não removido e com conta.
--
-- REVERSÃO
--   DROP VIEW operacao.itens_escolhidos;
--   ALTER TABLE operacao.pluggy_saldos_diarios DROP COLUMN disponivel;

BEGIN;

ALTER TABLE operacao.pluggy_saldos_diarios ADD COLUMN IF NOT EXISTS disponivel NUMERIC;

COMMENT ON COLUMN operacao.pluggy_saldos_diarios.disponivel IS
    'Saldo disponível da conta pela regra de app/core/bancos.py; nulo em cartão e em banco sem regra.';

CREATE OR REPLACE VIEW operacao.itens_escolhidos AS
    SELECT DISTINCT ON (COALESCE(banco, 'Banco desconhecido'))
           item_id, COALESCE(banco, 'Banco desconhecido') AS banco, status, erro,
           atualizado_na_pluggy, consentimento_expira
      FROM operacao.pluggy_itens
     WHERE removido_em IS NULL
       AND EXISTS (SELECT 1 FROM operacao.pluggy_contas pc WHERE pc.item_id = pluggy_itens.item_id)
     ORDER BY COALESCE(banco, 'Banco desconhecido'), atualizado_na_pluggy DESC NULLS LAST, criado_em DESC;

COMMENT ON VIEW operacao.itens_escolhidos IS
    'Um item por banco: o mais recente entre os não removidos e com conta. Lida pela conciliação e pelo dbt.';

-- Dono e permissões iguais aos da 019: o dono é o de `execucoes_job` e quem lê ganha SELECT.
DO $$
DECLARE
    dono TEXT := (SELECT tableowner FROM pg_tables
                   WHERE schemaname = 'operacao' AND tablename = 'execucoes_job');
    r record;
BEGIN
    EXECUTE format('ALTER VIEW operacao.itens_escolhidos OWNER TO %I', dono);
    FOR r IN
        SELECT rolname FROM pg_roles
         WHERE NOT rolsuper AND rolname NOT LIKE 'pg\_%' AND rolname <> dono
           AND has_table_privilege(rolname, 'operacao.pluggy_itens', 'SELECT')
    LOOP
        EXECUTE format('GRANT SELECT ON operacao.itens_escolhidos TO %I', r.rolname);
    END LOOP;
END $$;

COMMIT;
