"""Ensaio, somente leitura, das regras da conciliação contra os dados de produção.

    cd backend && .venv/bin/python scripts/ensaio_conciliacao.py

Carrega movimentos e títulos exatamente como o job (`_movimentos`, `_titulos`), roda a
regra pura `conciliar` e compara com a última rodada gravada em
`operacao.conciliacao_casamentos`. Nada é gravado: a conexão vem do cadastro central
com o usuário de leitura (`bancos.conectar("datacore")`) e a transação é READ ONLY.
Nunca chama `conciliar_agora` (que trava e regrava).

Sem nomes de pessoa na saída: a folha sai só em quantidade e soma. A amostra de P3
mostra a contraparte do banco e o contato do título (órgãos públicos) — fica no
terminal, não vai para arquivo do repo.

Os documentos de sócio vêm de SOCIOS_DOCUMENTOS no ambiente, se houver; sem ele os
títulos de sócio entram no ensaio (o job de produção os exclui).
"""
from __future__ import annotations

import os
import random
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

# O Settings exige DATABASE_URL e SECRET_KEY no import; os valores são só marcadores (a
# engine do app nunca conecta aqui, nada assina token). A conexão de verdade é a do
# cadastro central, abaixo.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://ensaio@invalido/ensaio")
os.environ.setdefault("SECRET_KEY", "marcador-do-ensaio-somente-leitura-32b")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bancos as cadastro  # noqa: E402  (cadastro central, usuário de leitura)
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.conciliacao import conciliar  # noqa: E402
from app.jobs.conciliar_bancos import _movimentos, _titulos  # noqa: E402

DESDE = date(2026, 6, 1)
AMOSTRA_P3 = 15
SEMENTE = 20261209


def _reais(centavos: int) -> str:
    return f"{centavos / 100:>14,.2f}"


def _por_criterio(casamentos, valor_mov) -> dict[str, tuple[int, int]]:
    """critério -> (movimentos distintos, soma em centavos dos movimentos)."""
    ids = defaultdict(set)
    for transacao_id, criterio in casamentos:
        ids[criterio].add(transacao_id)
    return {c: (len(s), sum(valor_mov[i] for i in s)) for c, s in ids.items()}


def main() -> int:
    engine = create_engine("postgresql+psycopg://", creator=lambda: cadastro.conectar("datacore"))
    with Session(engine) as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        movimentos = _movimentos(db)
        inicio = min((m.data for m in movimentos), default=None)
        titulos = _titulos(db, inicio) if inicio else []
        novos = conciliar(movimentos, titulos) if movimentos else []

        rodada = db.execute(text(
            "SELECT id, iniciada_em, janela_inicio FROM operacao.conciliacao_rodadas"
            " ORDER BY id DESC LIMIT 1")).mappings().one_or_none()
        antigos = db.execute(text(
            "SELECT transacao_id, lado, titulo_id, forca, criterio, valor_movimento"
            " FROM operacao.conciliacao_casamentos")).mappings().all()

        mov = {m.id: m for m in movimentos}
        tit = {(t.lado, t.id): t for t in titulos}
        valor_mov = {m.id: m.centavos for m in movimentos}
        for a in antigos:  # movimento da rodada antiga que sumiu do universo atual
            valor_mov.setdefault(a["transacao_id"], round(float(a["valor_movimento"]) * 100))

        print(f"Rodada gravada: {rodada['id']} de {rodada['iniciada_em']:%d/%m/%Y %H:%M} UTC,"
              f" janela desde {rodada['janela_inicio']:%d/%m/%Y}" if rodada else "Nenhuma rodada gravada")
        print(f"Ensaio: {len(movimentos)} movimentos, {len(titulos)} títulos, janela desde {inicio}")
        if not os.environ.get("SOCIOS_DOCUMENTOS"):
            print("AVISO: SOCIOS_DOCUMENTOS ausente — títulos de sócio entram no ensaio.")

        # ---------- 1. por critério, antes x depois ----------
        antes = _por_criterio([(a["transacao_id"], a["criterio"]) for a in antigos], valor_mov)
        depois = _por_criterio([(c.transacao_id, c.criterio) for c in novos], valor_mov)
        print("\n== Por critério (movimentos distintos e valor) ==")
        print(f"{'crit':<5}{'antes':>7}{'valor antes':>16}{'depois':>8}{'valor depois':>16}")
        for crit in ("R1", "R1R", "R2", "R2R", "R3", "P1", "P1R", "P3", "P4", "P2"):
            qa, va = antes.get(crit, (0, 0))
            qd, vd = depois.get(crit, (0, 0))
            print(f"{crit:<5}{qa:>7}{_reais(va):>16}{qd:>8}{_reais(vd):>16}")

        # ---------- 2. fortes que existiam e mudaram ----------
        def _fortes(linhas):
            r = defaultdict(lambda: [None, set()])
            for transacao_id, lado, titulo_id, criterio in linhas:
                r[(lado, transacao_id)][0] = criterio
                r[(lado, transacao_id)][1].add(titulo_id)
            return r

        fortes_antes = _fortes((a["transacao_id"], a["lado"], a["titulo_id"], a["criterio"])
                               for a in antigos if a["forca"] == "forte")
        fortes_depois = _fortes((c.transacao_id, c.lado, c.titulo_id, c.criterio)
                                for c in novos if c.forca == "forte")
        alterados = []
        for chave, (crit, ids) in sorted(fortes_antes.items()):
            novo = fortes_depois.get(chave)
            if novo is None or novo[0] != crit or novo[1] != ids:
                alterados.append((chave, crit, ids, novo))
        # Título mexido no Tiny depois da rodada gravada explica a mudança sem culpa da regra.
        mexidos = set()
        if alterados and rodada:
            for lado, tabela in (("receber", "contas_receber"), ("pagar", "contas_pagar")):
                ids_lado = [i for (l, _), _, ids, _ in alterados if l == lado for i in ids]
                if ids_lado:
                    mexidos |= {(lado, r[0]) for r in db.execute(text(
                        f"SELECT id FROM tiny.{tabela} WHERE id = ANY(:ids)"
                        " AND updated_at > CAST(:quando AS timestamptz) AT TIME ZONE 'UTC'"),
                        {"ids": ids_lado, "quando": rodada["iniciada_em"]})}
        sem_explicacao = [a for a in alterados if not any((a[0][0], i) in mexidos for i in a[2])]
        print(f"\n== fortes alterados: {len(alterados)}"
              f" ({len(sem_explicacao)} sem título atualizado no Tiny depois da rodada) ==")
        for (lado, transacao_id), crit, ids, novo in alterados:
            m = mov.get(transacao_id)
            situacao = "fora do universo atual" if m is None else f"{m.data} {_reais(m.centavos).strip()}"
            depois_txt = "sem forte" if novo is None else f"{novo[0]} {sorted(novo[1])}"
            mexido = " [título atualizado no Tiny depois da rodada]" if any((lado, i) in mexidos for i in ids) else ""
            print(f"  {lado} {transacao_id} ({situacao}): {crit} {sorted(ids)} -> {depois_txt}{mexido}")

        # ---------- 3. P3: origem e amostra ----------
        antigo_por_mov = {}
        for a in antigos:
            antigo_por_mov.setdefault((a["lado"], a["transacao_id"]), a["criterio"])
        p3 = [c for c in novos if c.criterio == "P3"]
        p3_desde = [c for c in p3 if mov[c.transacao_id].data >= DESDE]
        origem = defaultdict(int)
        for c in p3:
            origem[antigo_por_mov.get(("pagar", c.transacao_id), "sem par")] += 1
        print(f"\n== P3: {len(p3)} no total, {len(p3_desde)} desde {DESDE:%m/%Y} ==")
        print("  na rodada gravada eram: " + ", ".join(f"{k} {v}" for k, v in sorted(origem.items())))
        mesmo_titulo = sum(1 for c in p3 if any(
            a["transacao_id"] == c.transacao_id and a["titulo_id"] == c.titulo_id and a["criterio"] == "P2"
            for a in antigos))
        print(f"  P2 -> P3 com o mesmo título: {mesmo_titulo}")

        amostra = random.Random(SEMENTE).sample(p3, min(AMOSTRA_P3, len(p3)))
        detalhe_mov = {r["transacao_id"]: r for r in db.execute(text(
            "SELECT transacao_id, contraparte_nome, contraparte_documento, descricao"
            " FROM operacao.pluggy_transacoes WHERE transacao_id = ANY(:ids)"),
            {"ids": [c.transacao_id for c in amostra]}).mappings()}
        detalhe_tit = {r["id"]: r for r in db.execute(text(
            "SELECT id, cliente_nome, cliente_cpf_cnpj, categoria FROM tiny.contas_pagar"
            " WHERE id = ANY(:ids)"), {"ids": [c.titulo_id for c in amostra]}).mappings()}
        print(f"\n== Amostra de {len(amostra)} P3 (semente {SEMENTE}) ==")
        for c in sorted(amostra, key=lambda x: mov[x.transacao_id].data):
            m, t = mov[c.transacao_id], tit[("pagar", c.titulo_id)]
            dm, dt = detalhe_mov[c.transacao_id], detalhe_tit[c.titulo_id]
            referencia = t.liquidacao if t.situacao == "pago" else t.vencimento
            print(f"  {m.data}  {_reais(m.centavos)}  banco: {dm['contraparte_nome'] or '-'}"
                  f" | doc {dm['contraparte_documento'] or '-'} | {dm['descricao']}")
            print(f"  {'':10}  {_reais(t.centavos)}  título {c.titulo_id} {t.situacao} ref {referencia}:"
                  f" {dt['cliente_nome'] or '-'} | doc {dt['cliente_cpf_cnpj'] or '-'} | {dt['categoria']}")

        # ---------- 4. P4: todos ----------
        grupos = defaultdict(list)
        for c in novos:
            if c.criterio == "P4":
                grupos[c.transacao_id].append(tit[("pagar", c.titulo_id)])
        print(f"\n== P4: {len(grupos)} débito(s) de lote de folha ==")
        for transacao_id, ts in sorted(grupos.items(), key=lambda kv: mov[kv[0]].data):
            m = mov[transacao_id]
            refs = sorted(t.liquidacao if t.situacao == "pago" else t.vencimento for t in ts)
            print(f"  {m.data}  débito {_reais(m.centavos)}  {len(ts):>3} conta(s), soma"
                  f" {_reais(sum(t.centavos for t in ts))}  refs {refs[0]}..{refs[-1]}"
                  f"  (antes: {antigo_por_mov.get(('pagar', transacao_id), 'sem par')})")

        # ---------- 5. imposto (sem IOF) e folha sem forte, por mês ----------
        com_forte = {c.transacao_id for c in novos if c.forca == "forte"}
        com_provavel = {c.transacao_id for c in novos if c.forca == "provavel"}
        print(f"\n== Imposto (sem IOF) e folha sem forte, por mês desde {DESDE:%m/%Y} ==")
        print(f"{'mês':<8}{'natureza':<9}{'total':>6}{'forte':>6}{'sem forte':>10}{'valor sem forte':>17}{'P2':>4}")
        linhas = defaultdict(lambda: [0, 0, 0, 0, 0])
        for m in movimentos:
            if m.lado != "pagar" or m.natureza not in ("imposto", "folha") or m.data < DESDE:
                continue
            l = linhas[(m.data.strftime("%Y-%m"), m.natureza)]
            l[0] += 1
            if m.id in com_forte:
                l[1] += 1
            else:
                l[2] += 1
                l[3] += m.centavos
                l[4] += m.id in com_provavel
        for (mes, nat), (total, forte, sem, valor, p2) in sorted(linhas.items()):
            print(f"{mes:<8}{nat:<9}{total:>6}{forte:>6}{sem:>10}{_reais(valor):>17}{p2:>4}")
        db.rollback()
    return 0


if __name__ == "__main__":
    sys.exit(main())
