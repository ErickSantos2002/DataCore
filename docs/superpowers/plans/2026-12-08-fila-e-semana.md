# Cobrança do dia e semana pelo banco — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `GET /inadimplencia/fila-do-dia` (API) e `gold.semana_pelo_banco` (dbt), para o Midas.
**Architecture:** fila sobre o `SQL_BASE` da Inadimplência (uma régua só); semana sobre um silver novo `stg_movimentos_classificados`, extraído do `caixa_mensal_realizado` (que passa a somar dele, saída idêntica).
**Tech Stack:** FastAPI + SQLAlchemy + pytest; dbt-core 1.12.
**Spec:** `docs/superpowers/specs/2026-12-08-fila-e-semana-design.md`

## Global Constraints
- Fila: 15 empresas; carência 30; sem contato > 7 dias; seg–sex; status conforme as decisões da spec.
- Rota com papel financeiro e na tabela de rotas do agente (`security.py`).
- dbt: build completo no dev antes; `caixa_mensal_realizado` sem mudança de saída.

## Review Focus
1. Segunda-feira: "virou" cobre sexta→segunda. (test_na_segunda_pega_o_fim_de_semana)
2. Empresa em jurídico/perda nunca na fila. (test_status_que_tiram_da_fila)
3. Quebrada velha não prende o topo. (test_promessa_vem_antes_e_quebrada_velha_nao)
4. Mensal idêntico após a extração (comparação dev antes/depois).
5. Semana corrente com saldo da foto mais recente; semanas antes de 07/12 com saldo nulo.

### Task 1: fila do dia
- [ ] `tests/test_inadimplencia_fila.py` (8 testes) RED; `fila_do_dia(db, hoje) -> FilaDoDia` + `ultimo_dia_util` em `app/core/inadimplencia.py`; rota; `ROTAS_GET`; `security.py`. Suíte verde.

### Task 2: classificação por movimento
- [ ] `models/silver/stg_movimentos_classificados.sql`; `caixa_mensal_realizado` soma dele; saída idêntica no dev.

### Task 3: semana pelo banco
- [ ] `models/gold/semana_pelo_banco.sql` + testes (fecha com o extrato; unicidade); doc do HS.OS; build dev completo.
