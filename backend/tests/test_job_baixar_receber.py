"""Job `baixar_receber`: revalida no Tiny e baixa o a receber casado.

Banco de teste de verdade (as fixtures da elegibilidade) e uma API do Tiny falsa, que
guarda a situação de cada conta e muda para `pago` quando a baixa "acontece". O que se
testa é o que não pode dar errado numa baixa irreversível: não baixar sem reler, não
baixar duas vezes, e não chamar de erro uma baixa que aconteceu. Dados fictícios.
"""
from contextlib import contextmanager
from datetime import date

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.services.execucao import Registro
from app.services.tiny_api import TinyAPIError, TinyConexaoPerdida, TinyJaPago
from tests.semente_titulos import migration_019, titulos  # noqa: F401
from tests.test_baixa_tiny_elegiveis import (  # noqa: F401
    casar, conta, db, limpo, mapa, migrations_extras,
)
from tests.test_conciliar_bancos import extrato, rodar  # noqa: F401
from tests.test_pluggy_sincronizacao import base_limpa, migration_018  # noqa: F401


class ApiFalsa:
    """`contas[id_tiny]` é a conta como o `obter` devolve; `posts[id_tiny]` é o roteiro
    das respostas do POST, uma por chamada: "ok", "perdida_feita" (o Tiny baixou e a
    resposta se perdeu), "perdida" (não baixou e a resposta se perdeu), "ja_pago", "erro".
    """

    def __init__(self):
        self.contas: dict[str, dict] = {}
        self.posts: dict[str, list[str]] = {}
        self.chamadas_post: list[dict] = []
        self.chamadas_obter: list[str] = []

    def conta(self, id_tiny, valor, situacao="aberto", posts=("ok",)):
        self.contas[id_tiny] = {"id": id_tiny, "situacao": situacao, "valor": f"{valor:.2f}"}
        self.posts[id_tiny] = list(posts)

    def obter_conta(self, tipo, id_tiny):
        assert tipo == "receber"
        self.chamadas_obter.append(id_tiny)
        return dict(self.contas[id_tiny])

    def baixar_conta_receber(self, id_tiny, data, valor, conta_destino, historico):
        self.chamadas_post.append({"id": id_tiny, "data": data, "valor": valor,
                                   "conta_destino": conta_destino, "historico": historico})
        acao = self.posts[id_tiny].pop(0)
        if acao in ("ok", "perdida_feita"):
            self.contas[id_tiny]["situacao"] = "pago"
        if acao.startswith("perdida"):
            raise TinyConexaoPerdida("conta.receber.baixar.php: resultado desconhecido: timeout")
        if acao == "ja_pago":
            raise TinyJaPago("Essa conta já foi paga", "31")
        if acao == "erro":
            raise TinyAPIError("Conta destino não encontrada", "31")


def id_tiny_de(engine, titulo_id):
    with engine.connect() as c:
        return str(c.execute(text("SELECT id_tiny FROM tiny.contas_receber WHERE id = :i"),
                             {"i": titulo_id}).scalar_one())


def pedido(db, ids, usuario="chefe"):
    from app.services import pedidos_atualizacao as fila
    return fila.pedir(db, usuario, "baixar_receber", {"titulos": list(ids)})["id"]


def baixas(engine):
    with engine.connect() as c:
        return [dict(l) for l in c.execute(text(
            "SELECT pedido_id, titulo_id, id_tiny, transacao_id, criterio, valor, data_baixa,"
            " conta_destino, resultado, detalhe, pedido_por"
            "  FROM operacao.baixas_tiny ORDER BY id")).mappings()]


@pytest.fixture
def um_titulo(conta, titulos, engine, mapa):  # noqa: F811
    """Um título de 1500 casado forte, com histórico, e a rodada feita."""
    t, tit = casar(conta, titulos)
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET historico = 'Ref. a NF nº 1'"
                       " WHERE id = :i"), {"i": tit})
    rodar()
    return t, tit, id_tiny_de(engine, tit)


def test_baixa_os_elegiveis_e_registra(um_titulo, db, engine):
    from app.jobs import baixar_receber
    t, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500)
    pid = pedido(db, [tit])

    contagens = baixar_receber.processar(db, api, pid, "chefe")

    assert contagens == {"baixado": 1, "ja_pago_no_tiny": 0, "divergente": 0, "erro": 0}
    assert api.chamadas_obter == [id_tiny]  # releu antes do POST
    [post] = api.chamadas_post
    assert post["id"] == id_tiny and post["valor"] == 1500
    assert post["data"] == date(2026, 12, 1)
    assert post["conta_destino"] == "Santander Empresa"
    assert post["historico"].startswith("Ref. a NF nº 1 · baixado pelo DataCore")
    [b] = baixas(engine)
    assert b["resultado"] == "baixado"
    assert (b["pedido_id"], b["titulo_id"], b["id_tiny"], b["transacao_id"]) == (pid, tit, id_tiny, t)
    assert (b["criterio"], b["valor"], b["data_baixa"]) == ("R1", 1500, date(2026, 12, 1))
    assert (b["conta_destino"], b["pedido_por"]) == ("Santander Empresa", "chefe")


def test_ja_pago_no_tiny_nao_baixa(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, situacao="pago")

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["ja_pago_no_tiny"] == 1
    assert api.chamadas_post == []
    assert [b["resultado"] for b in baixas(engine)] == ["ja_pago_no_tiny"]


def test_tiny_diz_ja_pago_no_post(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, posts=("ja_pago",))

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["ja_pago_no_tiny"] == 1
    [b] = baixas(engine)
    assert b["resultado"] == "ja_pago_no_tiny" and "já foi paga" in b["detalhe"]


def test_valor_diferente_e_divergente(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1600)

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["divergente"] == 1
    assert api.chamadas_post == []
    [b] = baixas(engine)
    assert b["resultado"] == "divergente"
    assert "1600" in b["detalhe"] and "1500" in b["detalhe"]


def test_situacao_parcial_no_tiny_e_divergente(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, situacao="parcial")

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["divergente"] == 1 and api.chamadas_post == []
    assert "parcial" in baixas(engine)[0]["detalhe"]


def test_timeout_com_baixa_feita_conta_como_baixado(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, posts=("perdida_feita",))

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens == {"baixado": 1, "ja_pago_no_tiny": 0, "divergente": 0, "erro": 0}
    assert len(api.chamadas_post) == 1  # sem segundo POST: a releitura mostrou pago
    assert api.chamadas_obter == [id_tiny, id_tiny]
    [b] = baixas(engine)
    assert b["resultado"] == "baixado" and "confirmado relendo" in b["detalhe"]


def test_timeout_e_continua_aberto_tenta_mais_uma_vez(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, posts=("perdida", "ok"))

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["baixado"] == 1
    assert len(api.chamadas_post) == 2
    assert [b["resultado"] for b in baixas(engine)] == ["baixado"]


def test_timeout_duas_vezes_e_erro_sem_terceiro_post(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, posts=("perdida", "perdida"))

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["erro"] == 1
    assert len(api.chamadas_post) == 2
    [b] = baixas(engine)
    assert b["resultado"] == "erro" and "desconhecido" in b["detalhe"]


def test_erro_num_nao_para_os_outros(conta, titulos, db, engine, mapa):  # noqa: F811
    from app.jobs import baixar_receber
    extrato_, item, cid = conta
    extrato_.lanc(cid, item, date(2026, 12, 1), 1500)
    extrato_.lanc(cid, item, date(2026, 12, 2), 700)
    a = titulos.receber(1500, date(2026, 12, 1))
    b = titulos.receber(700, date(2026, 12, 2))
    rodar()
    api = ApiFalsa()
    api.conta(id_tiny_de(engine, a), 1500, posts=("erro",))
    api.conta(id_tiny_de(engine, b), 700)

    contagens = baixar_receber.processar(db, api, pedido(db, [a, b]), "chefe")

    assert contagens == {"baixado": 1, "ja_pago_no_tiny": 0, "divergente": 0, "erro": 1}
    por_titulo = {x["titulo_id"]: x for x in baixas(engine)}
    assert por_titulo[a]["resultado"] == "erro"
    assert "Conta destino não encontrada" in por_titulo[a]["detalhe"]
    assert por_titulo[b]["resultado"] == "baixado"


def test_falha_ao_reler_antes_do_post_e_erro_sem_post(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo

    class ApiQueNaoLe(ApiFalsa):
        def obter_conta(self, tipo, id_tiny):
            raise TinyAPIError("API fora do ar")

    api = ApiQueNaoLe()
    api.conta(id_tiny, 1500)
    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["erro"] == 1 and api.chamadas_post == []


def test_id_que_saiu_da_elegibilidade_e_divergente(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    with engine.begin() as c:
        c.execute(text("UPDATE tiny.contas_receber SET situacao = 'pago' WHERE id = :i"),
                  {"i": tit})
    api = ApiFalsa()
    api.conta(id_tiny, 1500)

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["divergente"] == 1
    assert api.chamadas_post == [] and api.chamadas_obter == []
    [b] = baixas(engine)
    assert b["resultado"] == "divergente"
    assert b["detalhe"].startswith("deixou de ser elegível desde a prévia")
    assert (b["id_tiny"], b["valor"]) == (id_tiny, 1500)


def test_id_que_nem_existe_e_divergente(um_titulo, db, engine):
    from app.jobs import baixar_receber
    contagens = baixar_receber.processar(db, ApiFalsa(), pedido(db, [987654]), "chefe")
    assert contagens["divergente"] == 1
    [b] = baixas(engine)
    assert b["titulo_id"] == 987654 and b["resultado"] == "divergente"


def test_conta_sem_destino_e_divergente(um_titulo, db, engine, monkeypatch):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    monkeypatch.setattr(settings, "TINY_CONTA_DESTINO_POR_CONTA", "{}")
    api = ApiFalsa()
    api.conta(id_tiny, 1500)

    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["divergente"] == 1 and api.chamadas_post == []
    assert baixas(engine)[0]["detalhe"] == "conta sem nome do Tiny configurado"


def test_rodar_duas_vezes_nao_baixa_de_novo(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, posts=("ok", "ok"))

    primeiro = pedido(db, [tit])
    baixar_receber.processar(db, api, primeiro, "chefe")
    from app.services import pedidos_atualizacao as fila
    fila.concluir(db, primeiro, "sucesso")
    segunda = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert len(api.chamadas_post) == 1
    assert segunda["baixado"] == 0 and segunda["divergente"] == 1
    assert [b["resultado"] for b in baixas(engine)] == ["baixado", "divergente"]


def test_ids_repetidos_no_pedido_contam_uma_vez(um_titulo, db, engine):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, posts=("ok", "ok"))
    contagens = baixar_receber.processar(db, api, pedido(db, [tit, tit]), "chefe")
    assert contagens["baixado"] == 1 and len(api.chamadas_post) == 1


def test_pedido_sem_parametros_levanta(db):
    from app.jobs import baixar_receber
    from app.services import pedidos_atualizacao as fila
    pid = fila.pedir(db, "chefe", "baixar_receber")["id"]
    with pytest.raises(baixar_receber.PedidoSemTitulos):
        baixar_receber.processar(db, ApiFalsa(), pid, "chefe")


@pytest.fixture
def rodar_main(monkeypatch):
    """`rodar_main(api, *args)` executa `main` e devolve (código, registro)."""
    from app.jobs import baixar_receber
    registros: list[Registro] = []

    @contextmanager
    def registrar(job, argumentos=""):
        assert job == "baixar_receber"
        registro = Registro()
        registros.append(registro)
        yield registro

    def _rodar(api, *args, token="token-de-teste"):
        monkeypatch.setattr(baixar_receber, "TinyAPI", lambda *a, **k: api)
        monkeypatch.setattr(baixar_receber, "registrar_execucao", registrar)
        monkeypatch.setattr(settings, "TINY_TOKEN", token)
        codigo = baixar_receber.main(list(args))
        return codigo, (registros[-1] if registros else None)

    return _rodar


def test_main_codigos_de_saida(um_titulo, db, engine, rodar_main):
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500)
    pid = pedido(db, [tit], usuario="erick")

    codigo, registro = rodar_main(api, "--pedido", str(pid))
    assert codigo == 0
    assert registro.contagens == {"baixado": 1, "ja_pago_no_tiny": 0, "divergente": 0, "erro": 0}
    assert registro.falhou is False
    assert baixas(engine)[0]["pedido_por"] == "erick"

    from app.services import pedidos_atualizacao as fila
    fila.concluir(db, pid, "sucesso")
    pid2 = pedido(db, [tit])
    codigo, registro = rodar_main(api, "--pedido", str(pid2))
    assert codigo == 4  # já baixado: divergente
    assert registro.contagens["divergente"] == 1


def test_main_com_erro_marca_falha_no_registro(um_titulo, db, rodar_main):
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500, posts=("erro",))
    codigo, registro = rodar_main(api, "--pedido", str(pedido(db, [tit])))
    assert codigo == 4
    assert registro.erros == 1 and registro.falhou is True


def test_main_sem_token_ou_sem_parametros_sai_1(db, rodar_main):
    from app.services import pedidos_atualizacao as fila
    pid = fila.pedir(db, "chefe", "baixar_receber")["id"]
    assert rodar_main(ApiFalsa(), "--pedido", str(pid), token="")[0] == 1
    assert rodar_main(ApiFalsa(), "--pedido", str(pid))[0] == 1
    assert rodar_main(ApiFalsa(), "--pedido", str(2**31 - 1))[0] == 1


def test_outra_execucao_rodando_sai_1_sem_post(um_titulo, db, engine, rodar_main):
    """Timer e execução manual ao mesmo tempo releriam `aberto` os dois e mandariam dois
    POSTs; o índice único só barra a segunda linha, não a segunda baixa no Tiny."""
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    api = ApiFalsa()
    api.conta(id_tiny, 1500)
    pid = pedido(db, [tit])
    with engine.connect() as outra:
        assert outra.execute(text("SELECT pg_try_advisory_lock(:k)"),
                             {"k": baixar_receber.TRAVA}).scalar() is True
        codigo, _ = rodar_main(api, "--pedido", str(pid))
        outra.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": baixar_receber.TRAVA})
    assert codigo == 1
    assert api.chamadas_post == [] and api.chamadas_obter == []
    assert baixas(engine) == []
    # a trava é solta ao fim: a próxima execução roda
    assert rodar_main(api, "--pedido", str(pid))[0] == 0


def test_token_nao_vaza_no_detalhe(um_titulo, db, engine, monkeypatch):
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo
    monkeypatch.setattr(settings, "TINY_TOKEN", "OUTROSEGREDO")

    class ApiQueVaza(ApiFalsa):
        def obter_conta(self, tipo, id_tiny):
            raise TinyAPIError("500 Server Error for url: https://api.tiny.com.br/api2/"
                               "conta.receber.obter.php?token=SEGREDO123&formato=json"
                               " (token OUTROSEGREDO)")

    api = ApiQueVaza()
    api.conta(id_tiny, 1500)
    baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    [b] = baixas(engine)
    assert "token=***" in b["detalhe"]
    assert "SEGREDO123" not in b["detalhe"] and "OUTROSEGREDO" not in b["detalhe"]


def test_baixado_sem_linha_gravada_nao_conta_como_baixado(um_titulo, db, engine):
    """Outra execução gravou o `baixado` no meio (índice único barra o nosso INSERT):
    a contagem não pode dizer `baixado` para uma linha que não existe."""
    from app.jobs import baixar_receber
    _, tit, id_tiny = um_titulo

    class ApiConcorrente(ApiFalsa):
        def baixar_conta_receber(self, *a, **k):
            super().baixar_conta_receber(*a, **k)
            with engine.begin() as c:
                c.execute(text("INSERT INTO operacao.baixas_tiny (titulo_id, id_tiny, valor,"
                               " resultado) VALUES (:i, :t, 1500, 'baixado')"),
                          {"i": tit, "t": id_tiny})

    api = ApiConcorrente()
    api.conta(id_tiny, 1500)
    contagens = baixar_receber.processar(db, api, pedido(db, [tit]), "chefe")

    assert contagens["baixado"] == 0 and contagens["erro"] == 1
    assert len(baixas(engine)) == 1
