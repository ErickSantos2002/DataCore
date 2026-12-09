-- 021 — Conciliação: critérios P3 (imposto) e P4 (lote de folha).
--
-- POR QUÊ
-- A regra pura (`app/core/conciliacao.py`) ganhou P3 — movimento de natureza `imposto`
-- x título de categoria de imposto — e P4 — um débito de folha x os salários (1.3) do
-- dia. O CHECK da 019 só aceitava R1..R3, P1, P1R e P2: sem esta migration a rodada cai
-- ao gravar o primeiro P3/P4.
-- Spec: docs/superpowers/specs/2026-12-09-lancar-no-tiny-design.md. Criada em 09/12/2026.
--
-- O QUE MUDA
-- - conciliacao_casamentos.criterio aceita também 'P3' e 'P4'.
--
-- REVERSÃO (só sem linha P3/P4 gravada)
--   ALTER TABLE operacao.conciliacao_casamentos DROP CONSTRAINT conciliacao_casamentos_criterio_check;
--   ALTER TABLE operacao.conciliacao_casamentos ADD CONSTRAINT conciliacao_casamentos_criterio_check
--       CHECK (criterio IN ('R1', 'R1R', 'R2', 'R2R', 'R3', 'P1', 'P1R', 'P2'));

BEGIN;

ALTER TABLE operacao.conciliacao_casamentos
    DROP CONSTRAINT IF EXISTS conciliacao_casamentos_criterio_check;
ALTER TABLE operacao.conciliacao_casamentos
    ADD CONSTRAINT conciliacao_casamentos_criterio_check
    CHECK (criterio IN ('R1', 'R1R', 'R2', 'R2R', 'R3', 'P1', 'P1R', 'P2', 'P3', 'P4'));

COMMIT;
