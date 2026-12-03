-- 015 — última atualização do dia às 17h (Brasília).
--
-- POR QUÊ
-- A atualização das 14:30 (migration 011) mostra o dia só até ali, e metade das notas sai
-- à tarde. Pedido de 03/12/2026: a última carga do dia passa a ser às 17h. A das 14:30
-- fica — é ela que põe o número na tela antes das 15h.
--
-- O que passa a acontecer, em horário de Brasília:
--   17:00  carga de notas fiscais   (~3,5 min)
--   17:05  importação de NFS-e      (~20 s)
--   17:15  dbt build                (~15 s)
--
-- Só reescreve o CATÁLOGO; quem dispara são os timers da VPS (`deploy/systemd/*.timer`),
-- que mudam junto. `conferir_agendamentos.sh` acusa se um dos lados ficar para trás.
--
-- A folga de atraso não muda: o maior intervalo entre execuções encolhe (~8h para as
-- notas, ~9h para o dbt), então a folga atual fica ainda mais generosa.
--
-- REVERSÃO
--   BEGIN;
--   UPDATE operacao.jobs SET horarios = ARRAY['04:00','15:00','17:30']::time[] WHERE job = 'extrair_notas';
--   UPDATE operacao.jobs SET horarios = ARRAY['04:30','17:35']::time[]         WHERE job = 'importar_nfse';
--   UPDATE operacao.jobs SET horarios = ARRAY['05:00','17:45']::time[]         WHERE job = 'dbt_build';
--   COMMIT;
--   (e reverter os três arquivos .timer)

BEGIN;

UPDATE operacao.jobs
   SET horarios = ARRAY['04:00', '15:00', '17:30', '20:00']::time[],
       descricao = 'Baixa do Tiny ERP as notas de venda emitidas, com os itens e os '
                   'marcadores de cada uma. É a carga que sustenta o faturamento. A das '
                   '14:30 existe para o número do dia estar na tela antes das 15h; a das '
                   '17:00 é a última do dia.'
 WHERE job = 'extrair_notas';

UPDATE operacao.jobs
   SET horarios = ARRAY['04:30', '17:35', '20:05']::time[]
 WHERE job = 'importar_nfse';

UPDATE operacao.jobs
   SET horarios = ARRAY['05:00', '17:45', '20:15']::time[],
       descricao = 'Reconstrói as camadas silver e gold com o dbt. É o resultado dela que '
                   'os painéis leem — sem esta carga, as telas mostram os números de '
                   'antes. Roda na madrugada, às 14:45 e às 17:15.'
 WHERE job = 'dbt_build';

COMMIT;
