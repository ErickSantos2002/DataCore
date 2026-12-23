import logging
import sys
import time

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.api import endpoints
from app.core.security import exigir_usuario
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware

app = FastAPI(
    title="Tiny Integrador API",
    description="API para visualização de dados das notas fiscais do Tiny ERP",
    version="1.0.0"
)

# CORS (se acessar por frontend externo)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://datacorehs.healthsafetytech.com",
        "http://localhost:5174",
        "http://localhost:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------- log de acesso
#
# Antes disto a API não registrava requisição NENHUMA: no dia em que alguém dissesse "o
# dashboard está lento" ou "deu erro", não havia o que consultar. Descoberto em 2026-09-08,
# tentando confirmar se uma tela recém-migrada estava chamando o endpoint novo.
#
# ⚠️ POR QUE UM MIDDLEWARE, E NÃO `--access-logfile` NO GUNICORN:
# com o UvicornWorker, quem escreve o access log é o uvicorn, e ele IGNORA o
# `--access-logformat` do gunicorn — registra a linha de requisição inteira, com query
# string. Como várias rotas recebem documento como parâmetro
# (`/notas_servico/?cpf_cnpj_tomador=...`), aquilo colocava CPF e CNPJ de clientes no log.
# Medido: o CNPJ apareceu no log na primeira tentativa. Aqui só entra `request.url.path`,
# que é o caminho SEM os parâmetros.
#
# Para "qual endpoint" e "quanto demorou" — as duas perguntas que o log precisa responder —
# o caminho basta.
log_acesso = logging.getLogger("acesso")

# O handler é montado explicitamente porque um logger sem handler não emite INFO — o
# Python cai no `lastResort`, que só deixa passar WARNING para cima, e a linha de acesso
# sumiria em silêncio. Foi o que aconteceu na primeira versão disto.
# `propagate = False` para a linha não sair duplicada quando o gunicorn também configura
# o root logger.
if not log_acesso.handlers:
    _saida = logging.StreamHandler(sys.stdout)
    _saida.setFormatter(logging.Formatter("%(asctime)s [acesso] %(message)s"))
    log_acesso.addHandler(_saida)
    log_acesso.setLevel(logging.INFO)
    log_acesso.propagate = False


@app.middleware("http")
async def registrar_acesso(request: Request, call_next):
    inicio = time.perf_counter()
    resposta = await call_next(request)
    ms = (time.perf_counter() - inicio) * 1000

    # `request.url.path` e não `request.url`: o segundo traria a query string de volta.
    log_acesso.info(
        "%s %s %s %.0fms",
        request.method,
        request.url.path,
        resposta.status_code,
        ms,
    )
    return resposta


# Registrar endpoints
# Toda rota de dados passa por exigir_usuario: com AUTH_OBRIGATORIA=false só
# registra acesso anônimo; com true, devolve 401. Router novo entra com PROTEGIDO.
PROTEGIDO = [Depends(exigir_usuario)]

app.include_router(endpoints.auth)
app.include_router(endpoints.nota_fiscal, dependencies=PROTEGIDO)
app.include_router(endpoints.nota_servico, dependencies=PROTEGIDO)
app.include_router(endpoints.cliente, dependencies=PROTEGIDO)
app.include_router(endpoints.item_nota, dependencies=PROTEGIDO)
app.include_router(endpoints.endereco_entrega, dependencies=PROTEGIDO)
app.include_router(endpoints.forma_envio, dependencies=PROTEGIDO)
app.include_router(endpoints.marcador, dependencies=PROTEGIDO)
app.include_router(endpoints.configuracoes, dependencies=PROTEGIDO)
app.include_router(endpoints.estoque, dependencies=PROTEGIDO)
app.include_router(endpoints.contas_pagar, dependencies=PROTEGIDO)
app.include_router(endpoints.contas_receber, dependencies=PROTEGIDO)
app.include_router(endpoints.inadimplencia, dependencies=PROTEGIDO)
app.include_router(endpoints.centro_custo, dependencies=PROTEGIDO)
# saúde da ingestão: o DataCoreHS mostra aqui quando uma carga deu errado
app.include_router(endpoints.operacao, dependencies=PROTEGIDO)
# Faturamento lido do gold — a regra unica, ja aplicada (Fase 9).
app.include_router(endpoints.faturamento, dependencies=PROTEGIDO)
# Os recortes agregados das quatro telas do Comercial, somados no banco (item 9.4).
app.include_router(endpoints.comercial, dependencies=PROTEGIDO)
# Notas de entrada: aba do Gerenciamento Financeiro (CFOP do item 1/2/3).
app.include_router(endpoints.nota_entrada, dependencies=PROTEGIDO)
# Base bancária (Open Finance): posição, saldo diário e extrato, só diretoria.
app.include_router(endpoints.financeiro_bancos, dependencies=PROTEGIDO)
# Conciliação extrato x Tiny: resumo e pendências para o financeiro (com corte por perfil);
# retiradas do sócio e baixa no Tiny só diretoria. Cada rota declara a própria guarda.
app.include_router(endpoints.financeiro_conciliacao, dependencies=PROTEGIDO)
app.include_router(endpoints.financeiro_caixa, dependencies=PROTEGIDO)  # caixa projetado e alertas (diretoria)
app.include_router(endpoints.financeiro_custos, dependencies=PROTEGIDO)  # custos, cartões, dívida e investimentos (diretoria)
app.include_router(endpoints.financeiro_resultado, dependencies=PROTEGIDO)  # Balancete e Resultado (DRE e margem) lidos do gold (diretoria)
# O que o Guardi alcança com o login da pessoa (tela "Capacidade" do HS.OS).
app.include_router(endpoints.agente, dependencies=PROTEGIDO)
# Nota criada e emitida no Tiny pelo Guardi, com cartão. Desligada por padrão (NOTAS_GUARDI_*).
app.include_router(endpoints.nota_guardi, dependencies=PROTEGIDO)
# Calculadora de Comissão: as somas do mês que a tela preenche sozinha.
app.include_router(endpoints.comissao, dependencies=PROTEGIDO)
# Open Finance (Pluggy): teste do fluxo de conexão em sandbox, só admin.
app.include_router(endpoints.pluggy, dependencies=PROTEGIDO)
# Webhook da Pluggy: sem login (quem chama é a Pluggy), com segredo no header.
# Única rota de dados fora do PROTEGIDO — ver o docstring de endpoints/pluggy.py.
app.include_router(endpoints.pluggy_webhook)

# Health check
@app.get("/")
def read_root():
    return {"status": "ok", "message": "Tiny Integrador API está no ar 🚀"}
