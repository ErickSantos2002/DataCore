-- `investimentos_diario` tem uma linha por investimento e data de posição (chave do merge).
-- Falha devolvendo as chaves repetidas.
select investimento_id, data_posicao, count(*) as linhas
from {{ ref('investimentos_diario') }}
group by 1, 2
having count(*) > 1
