"""Medição, somente leitura: o Balancete da tela (montarBalancete) contra o da rota nova.

    cd backend && DATABASE_URL=postgresql+psycopg://x@localhost/x SECRET_KEY=<fictícia> \\
        .venv/bin/python scripts/comparar_balancete.py [ano=2026]

Portão da troca de fonte do Balancete (spec 2026-12-16-quatro-entregas, seção 2.4). Quatro
blocos:

1. porte fiel do `montarBalancete` do front (versão de efb9b33);
2. conta a conta, o lugar da tela (grupo, ano, mês) contra o do gold, com uma causa para
   cada conta que muda de lugar e toca o ano;
3. mês × grupo: tela × rota × diferença, e a diferença do mês repartida pelas causas;
4. conferências: rota × `dre_mensal`, entradas × `/faturamento/mensal`, "vencer depois".

Sai com 0 se nenhuma conta ficou SEM EXPLICACAO e as três conferências fecham; 1 se não.

Nada é gravado: a conexão vem do cadastro central com o usuário de leitura
(`bancos.conectar("datacore")`) e a transação é READ ONLY. A saída tem só agregados (repo
público): nenhum nome, documento ou id de conta.

O script sai do repositório junto com o `montarBalancete`: o porte é uma terceira cópia da
regra velha e só existe para a medição.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

# O Settings exige DATABASE_URL e SECRET_KEY no import; passe valores fictícios no comando.
# A engine do app nunca conecta aqui; a conexão de verdade é a do cadastro central.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bancos as cadastro  # noqa: E402  (cadastro central, usuário de leitura)
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.endpoints.faturamento import SQL_MENSAL  # noqa: E402
from app.core.resultado import balancete  # noqa: E402

TOLERANCIA = 0.01
OUTROS = "outros"

# ---------------------------------------------------------------------------------------
# 1. Porte da versão de efb9b33 de frontend/src/pages/financeiro/financeiro.ts
#    (montarBalancete, lotesDeParcelamento, chaveDoLote, prefixoDaCategoria) e de
#    frontend/src/lib/dinheiro.ts (converterParaNumero).
# ---------------------------------------------------------------------------------------

DIAS_PARA_SER_PARCELAMENTO = 60
PONTO_DE_MILHAR = re.compile(r"^-?\d{1,3}(\.\d{3})+$")


def converter_para_numero(valor) -> float:
    """O valor chega ao front como texto (Decimal serializado); a leitura é a do front."""
    if valor is None:
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = re.sub(r"\s", "", str(valor).replace("R$", ""))
    if not texto:
        return 0.0
    try:
        if "," in texto:
            return float(texto.replace(".", "").replace(",", ".", 1))
        if PONTO_DE_MILHAR.match(texto):
            return float(texto.replace(".", ""))
        return float(texto)
    except ValueError:
        return 0.0


def prefixo_da_categoria(categoria) -> str:
    if not categoria:
        return OUTROS
    achado = re.match(r"^(\d+)", categoria)
    return achado.group(1) if achado else OUTROS


def chave_do_lote(conta) -> tuple:
    return (conta["cliente_nome"] or "", conta["categoria"] or "", conta["data_emissao"])


def lotes_de_parcelamento(contas) -> set:
    tamanho: dict = defaultdict(int)
    longe = set()
    for conta in contas:
        if not conta["data_emissao"]:
            continue
        chave = chave_do_lote(conta)
        tamanho[chave] += 1
        if conta["vencimento"] and (
            (conta["vencimento"] - conta["data_emissao"]).days > DIAS_PARA_SER_PARCELAMENTO
        ):
            longe.add(chave)
    return {chave for chave in longe if tamanho[chave] >= 2}


def lugar_na_tela(contas, ano: int):
    """Por conta: (grupo, ano, mês) da tela, o valor lido pelo front e se conta no "vencer
    depois" do ano. Mais as saídas por grupo e o "vencer depois" somado, como a tela."""
    parcelados = lotes_de_parcelamento(contas)
    por_conta: dict = {}
    saidas: dict = defaultdict(lambda: [0.0] * 12)
    depois = 0.0
    for conta in contas:
        if not conta["data_emissao"]:
            continue
        parcela = bool(conta["vencimento"]) and chave_do_lote(conta) in parcelados
        data = conta["vencimento"] if parcela else conta["data_emissao"]
        valor = converter_para_numero(conta["valor_texto"])
        conta_depois = parcela and data.year > ano and conta["data_emissao"].year == ano
        if conta_depois:
            depois += valor
        grupo = prefixo_da_categoria(conta["categoria"])
        por_conta[conta["id"]] = {
            "lugar": (grupo, data.year, data.month),
            "valor": valor,
            "parcela": parcela,
            "depois": valor if conta_depois else 0.0,
        }
        if data.year == ano:
            saidas[grupo][data.month - 1] += valor
    return por_conta, saidas, depois


# ---------------------------------------------------------------------------------------
# 2. O lugar no gold e a causa de cada mudança
# ---------------------------------------------------------------------------------------

SQL_CONTAS = text("""
SELECT id, data_emissao, vencimento, cliente_nome, categoria, valor::text AS valor_texto
FROM tiny.contas_pagar
WHERE excluida_na_origem_em IS NULL
""")

SQL_GOLD = text("""
SELECT sk_conta,
       CASE WHEN grupo_dre = 'sem' THEN 'outros' ELSE grupo_dre END AS grupo,
       mes_dre, valor, cancelada, natureza, reclassificada,
       grupo_dre <> grupo_balancete AS outro_grupo,
       (NOT parcela_de_parcelamento
        AND mes_dre <> date_trunc('month', data_emissao)::date) AS mes_da_apuracao,
       parcela_de_parcelamento, data_emissao
FROM gold.fato_contas_pagar
""")

CAUSAS = (
    "excecao: desconsiderada",
    "cancelada",
    "excecao: grupo/mes do seed",
    "regra: lote fora de divida/imposto",
    "regra: chave do lote normalizada",
    "SEM EXPLICACAO",
)
EXPLICADAS = set(CAUSAS) - {"SEM EXPLICACAO"}


def lugar_no_gold(g, ano: int):
    if g is None:
        return None, 0.0, 0.0
    entra = not g["cancelada"] and g["natureza"] != "desconsiderada"
    mes_dre = g["mes_dre"]
    lugar = (g["grupo"], mes_dre.year, mes_dre.month) if entra and mes_dre else None
    valor = float(g["valor"] or 0)
    depois = 0.0
    if (
        g["parcela_de_parcelamento"] and not g["cancelada"]
        and g["data_emissao"] and g["data_emissao"].year == ano
        and g["mes_dre"] and g["mes_dre"].year > ano
    ):
        depois = valor
    return lugar, valor, depois


def causa(tela, g) -> str:
    if g is None:
        return "SEM EXPLICACAO"
    if g["natureza"] == "desconsiderada":
        return "excecao: desconsiderada"
    if g["cancelada"]:
        return "cancelada"
    if g["reclassificada"] or g["outro_grupo"] or g["mes_da_apuracao"]:
        return "excecao: grupo/mes do seed"
    parcela_tela = bool(tela and tela["parcela"])
    if parcela_tela and not g["parcela_de_parcelamento"]:
        return "regra: lote fora de divida/imposto"
    if g["parcela_de_parcelamento"] and not parcela_tela:
        return "regra: chave do lote normalizada"
    return "SEM EXPLICACAO"


def brl(v: float) -> str:
    return f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def main(ano: int) -> int:
    engine = create_engine("postgresql+psycopg://", creator=lambda: cadastro.conectar("datacore"))
    with Session(engine) as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        contas = [dict(r._mapping) for r in db.execute(SQL_CONTAS)]
        gold = {r.sk_conta: dict(r._mapping) for r in db.execute(SQL_GOLD)}
        rota = balancete(db, ano)
        # Mesmo SQL da rota; só o cast do generate_series, porque a conexão do cadastro
        # manda o int pequeno como smallint e o Postgres não escolhe a função.
        sql_mensal = SQL_MENSAL.replace(
            "generate_series(:ano_inicio, :ano_fim)",
            "generate_series(CAST(:ano_inicio AS int), CAST(:ano_fim AS int))",
        )
        assert sql_mensal != SQL_MENSAL
        faturamento = list(db.execute(text(sql_mensal), {"ano_inicio": ano, "ano_fim": ano}))
        dre = {
            r.mes_numero: float(r.saidas or 0)
            for r in db.execute(text("""
                SELECT mes_numero, impostos_sobre_venda + despesa_operacional + despesa_financeira
                       + amortizacao_de_divida + impostos_sobre_lucro + importacao + dividendos
                       + investimento AS saidas
                FROM gold.dre_mensal WHERE ano = :ano"""), {"ano": ano})
        }
        db.rollback()

    tela_por_conta, tela_saidas, tela_depois = lugar_na_tela(contas, ano)

    # --- 2. Por conta ---------------------------------------------------------------
    n_causa: dict = defaultdict(int)
    valor_causa: dict = defaultdict(float)
    efeito_causa: dict = defaultdict(float)          # efeito líquido no total do ano
    efeito_mes: dict = defaultdict(lambda: [0.0] * 12)               # causa -> mês
    efeito_grupo_mes: dict = defaultdict(float)                      # (grupo, mês)
    depois_sem_explicacao = 0.0
    for id_ in set(tela_por_conta) | set(gold):
        t = tela_por_conta.get(id_)
        g = gold.get(id_)
        lugar_t = t["lugar"] if t else None
        valor_t = t["valor"] if t else 0.0
        lugar_g, valor_g, depois_g = lugar_no_gold(g, ano)
        depois_t = t["depois"] if t else 0.0
        mudou_lugar = lugar_t != lugar_g or (lugar_t is not None and abs(valor_t - valor_g) > 0.005)
        mudou_depois = abs(depois_t - depois_g) > 0.005
        if not mudou_lugar and not mudou_depois:
            continue
        toca_ano = (lugar_t and lugar_t[1] == ano) or (lugar_g and lugar_g[1] == ano)
        if not toca_ano and not mudou_depois:
            continue
        c = causa(t, g)
        n_causa[c] += 1
        valor_causa[c] += valor_t if t else valor_g
        if mudou_depois and c not in EXPLICADAS:
            depois_sem_explicacao += depois_g - depois_t
        if lugar_t and lugar_t[1] == ano:
            efeito_causa[c] -= valor_t
            efeito_mes[c][lugar_t[2] - 1] -= valor_t
            efeito_grupo_mes[(lugar_t[0], lugar_t[2])] -= valor_t
        if lugar_g and lugar_g[1] == ano:
            efeito_causa[c] += valor_g
            efeito_mes[c][lugar_g[2] - 1] += valor_g
            efeito_grupo_mes[(lugar_g[0], lugar_g[2])] += valor_g

    print(f"=== Balancete {ano}: tela (montarBalancete, porte de efb9b33) x rota (gold) ===\n")
    print("--- 2. Contas que mudam de lugar, por causa ---")
    print(f"{'causa':38} {'contas':>6} {'valor das contas':>18} {'efeito no ano':>16}")
    for c in CAUSAS:
        print(f"{c:38} {n_causa[c]:>6} {brl(valor_causa[c]):>18} {brl(efeito_causa[c]):>16}")
    sem_explicacao = n_causa["SEM EXPLICACAO"]

    # --- 3. Mês × grupo ---------------------------------------------------------------
    rota_saidas: dict = defaultdict(lambda: [0.0] * 12)
    for linha in rota.saidas:
        grupo = OUTROS if linha.grupo == "sem" else linha.grupo
        for m, v in enumerate(linha.valores):
            rota_saidas[grupo][m] += v
    grupos = sorted(set(tela_saidas) | set(rota_saidas),
                    key=lambda g: (g == OUTROS, int(g) if g.isdigit() else 0))

    print("\n--- 3. Saídas por mês: tela x rota ---")
    print(f"{'mes':>3} {'tela':>16} {'rota':>16} {'diferenca':>14} {'soma das causas':>16}")
    tot_t = tot_r = 0.0
    repartida_ok = True
    for m in range(12):
        t = sum(tela_saidas[g][m] for g in grupos)
        r = sum(rota_saidas[g][m] for g in grupos)
        soma_causas = sum(efeito_mes[c][m] for c in CAUSAS)
        if abs((r - t) - soma_causas) > TOLERANCIA:
            repartida_ok = False
        tot_t += t
        tot_r += r
        print(f"{m + 1:>3} {brl(t):>16} {brl(r):>16} {brl(r - t):>14} {brl(soma_causas):>16}")
    print(f"{'ano':>3} {brl(tot_t):>16} {brl(tot_r):>16} {brl(tot_r - tot_t):>14}")

    print("\nDiferença do mês por causa (só meses com diferença):")
    for m in range(12):
        partes = [f"{c}: {brl(efeito_mes[c][m])}" for c in CAUSAS if abs(efeito_mes[c][m]) > 0.005]
        if partes:
            print(f"  {m + 1:02d}  " + " | ".join(partes))

    print("\nGrupo x mês com diferença (rota - tela | atribuído às causas):")
    for g in grupos:
        for m in range(12):
            d = rota_saidas[g][m] - tela_saidas[g][m]
            a = efeito_grupo_mes.get((g, m + 1), 0.0)
            if abs(d) > 0.005 or abs(a) > 0.005:
                marca = "" if abs(d - a) <= TOLERANCIA else "   <-- NAO FECHA"
                if marca:
                    repartida_ok = False
                print(f"  grupo {g:>6} mes {m + 1:02d}: {brl(d):>14} | {brl(a):>14}{marca}")
    print(f"Causas reproduzem a diferença mês a mês e grupo a grupo: {'sim' if repartida_ok else 'NAO'}")

    # --- 4. Conferências --------------------------------------------------------------
    print("\n--- 4. Conferências ---")
    dre_ok = True
    for m in range(12):
        r = sum(rota_saidas[g][m] for g in grupos)
        d = dre.get(m + 1, 0.0)
        if abs(r - d) >= TOLERANCIA:
            dre_ok = False
            print(f"  rota x dre_mensal mes {m + 1:02d}: rota {brl(r)} dre {brl(d)}  <-- DIFERE")
    print(f"(a) rota x dre_mensal (saídas, 12 meses): {'zero' if dre_ok else 'DIFERE'}")

    entradas_ok = True
    for linha in faturamento:
        m = linha.mes - 1
        if (abs(rota.vendas[m] - float(linha.produto)) >= TOLERANCIA
                or abs(rota.servicos[m] - float(linha.servico)) >= TOLERANCIA):
            entradas_ok = False
            print(f"  entradas mes {linha.mes:02d}: rota {brl(rota.vendas[m])}/{brl(rota.servicos[m])}"
                  f" faturamento {brl(float(linha.produto))}/{brl(float(linha.servico))}  <-- DIFERE")
    total_entradas = sum(rota.vendas) + sum(rota.servicos)
    print(f"(b) entradas x /faturamento/mensal: {'zero' if entradas_ok else 'DIFERE'}"
          f" (ano: {brl(total_entradas)})")

    depois_ok = abs(depois_sem_explicacao) < TOLERANCIA
    print(f"(c) vencer depois: tela {brl(tela_depois)} | rota {brl(rota.parcelado_para_depois)}"
          f" | diferença {brl(rota.parcelado_para_depois - tela_depois)}"
          f" | sem explicação {brl(depois_sem_explicacao)}")

    passou = sem_explicacao == 0 and repartida_ok and dre_ok and entradas_ok and depois_ok
    print(f"\nSEM EXPLICACAO: {sem_explicacao} | portão: {'PASSOU' if passou else 'FALHOU'}")
    return 0 if passou else 1


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else date.today().year))
