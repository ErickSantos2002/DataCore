"""Nota que o financeiro cita no histórico do título a receber (regra única do SQL).

Espelha `nota_do_historico` (`app/core/inadimplencia.py`): as duas mudam juntas.
- "RPS nº 4089 - Referente a NF 384": o número depois do RPS é a NFS-e, então só o
  RPS (4089) conta como citado; o texto a partir do 1º RPS não é lido como NF.
- "Ref. a NF nº 000123", "Referente NF452", "NF 7751": NF sem exigir o "nº".
- "NFS-e 99" não é NF nem RPS.
Postgres ARE, sem quantificador não-guloso (por isso o corte do texto no 1º RPS).
"""

CITADAS_SQL = r"""
            SELECT DISTINCT m.tipo, ltrim(m.n, '0') AS n
              FROM (
                SELECT 'RPS'::text AS tipo, x[1] AS n
                  FROM tiny.contas_receber r,
                       regexp_matches(r.historico, '\mRPS\s*n?[º°o]?\s*(\d+)', 'gi') x
                 WHERE r.excluida_na_origem_em IS NULL
                   AND COALESCE(lower(r.situacao), '') <> 'cancelada'
                UNION ALL
                SELECT 'NF'::text, x[1]
                  FROM tiny.contas_receber r,
                       regexp_matches(regexp_replace(r.historico, '\mRPS\M.*$', '', 'i'),
                                      '\mNF\s*n?[º°o]?\s*(\d+)', 'gi') x
                 WHERE r.excluida_na_origem_em IS NULL
                   AND COALESCE(lower(r.situacao), '') <> 'cancelada'
              ) m"""
