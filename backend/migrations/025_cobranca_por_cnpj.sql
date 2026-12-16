-- 025 — A cobrança da inadimplência passa a ser por CNPJ inteiro (14 dígitos).
--
-- POR QUÊ
-- Até aqui a chave da empresa era a raiz do CNPJ (8 dígitos): um ciclo juntava todas as
-- filiais. A chave agora é o CNPJ inteiro (CPF e o cliente sem documento ficam iguais).
-- Os ciclos abertos pela raiz são encerrados como `migrado`, com um evento do sistema; a
-- sincronização seguinte abre um ciclo por CNPJ devedor. Nada é copiado: o detalhe de cada
-- filial mostra os eventos e a observação da raiz, marcados como do grupo.
-- Criada em 16/12/2026.
--
-- QUANDO
-- Roda DEPOIS do deploy da API nova E do datacore-sistema novo. O front antigo não
-- conhece o status `migrado` e quebra ao abrir a cobrança; o novo funciona com a API
-- antiga. Ordem: datacore-sistema, datacore-api, esta migration (antes do próximo timer
-- de extrair_contas/conciliar_bancos). O código novo não fecha nem quebra ciclo de raiz
-- (`length(empresa) = 8`), e só depois do deploy a sincronização abre os ciclos por CNPJ.
--
-- Uso (Konsole, superusuário): bash backend/scripts/migrar_tiny.sh 025_cobranca_por_cnpj.sql
-- Spec: docs/superpowers/specs/2026-12-16-inadimplencia-por-cnpj-design.md
--
-- IDEMPOTENTE: só pega ciclo ABERTO com empresa de 8 dígitos; rodar de novo não acha nada.
-- `registrado_por = 'sistema'` é o mesmo valor de `cobranca.SISTEMA`.

BEGIN;

WITH migrados AS (
    SELECT id, status
      FROM tiny.cobranca_ciclos
     WHERE encerrado_em IS NULL
       AND length(empresa) = 8
       FOR UPDATE
),
encerrados AS (
    UPDATE tiny.cobranca_ciclos c
       SET status = 'migrado', encerrado_em = now()
      FROM migrados m
     WHERE c.id = m.id
    RETURNING c.id, m.status AS status_anterior
)
INSERT INTO tiny.cobranca_eventos
    (ciclo_id, ocorrido_em, registrado_por, tipo, status_anterior, status_novo, anotacao)
SELECT id, now(), 'sistema', 'sistema', status_anterior, 'migrado',
       'Cobrança passou a ser por CNPJ; o histórico segue visível em cada filial.'
  FROM encerrados;

COMMIT;
