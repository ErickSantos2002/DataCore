-- Cada chave de conta bancária tem no máximo UMA conta vigente. Duas vigentes com a mesma
-- chave fariam o saldo contar a conta em dobro (semana_pelo_banco, caixa_saldo_inicial e
-- /financeiro/bancos/saldo-diario assumem uma por chave). Devolve linha (= falha) se houver.
-- Spec 2026-12-09-reconexao-de-banco.
select chave
from {{ source('operacao', 'contas_bancarias') }}
where vigente
group by chave
having count(*) > 1
