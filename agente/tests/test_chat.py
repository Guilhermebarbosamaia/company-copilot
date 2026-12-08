"""Critérios de pronto da tarefa 5 (parte sem API real): loop do agente, /chat, SQL de reserva, traces."""

import json
from datetime import date
from functools import partial

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agente.banco import conectar_leitura
from agente.chat import Agente, ErroAgente
from agente.config import Config
from agente.ferramentas.sql_livre import ConsultaRecusada, validar
from agente.prompt import montar_prompt
from agente.tests.api_falsa import ClienteFalso, ClienteQueFalha, texto, usar

HOJE = date(2026, 12, 15)
DEZ = {"inicio": "2026-12-01", "fim": "2026-12-31"}
CONFIG = Config(modelo="modelo-de-teste", max_tokens=500, max_passos=4, fuso="America/Sao_Paulo", prompt_cliente="")


@pytest.fixture
def novo_agente(banco_com_dados):
    def fabricar(roteiro, config=CONFIG, tracer=None, repetir_ultimo=False):
        cliente = ClienteFalso(list(roteiro), repetir_ultimo=repetir_ultimo)
        agente = Agente(cliente, partial(conectar_leitura, banco_com_dados), config=config, tracer=tracer)
        return agente, cliente
    return fabricar


def resultado_enviado(chamada) -> list[dict]:
    """Blocos tool_result que o agente mandou de volta ao Claude nesta chamada."""
    return chamada["messages"][-1]["content"]


# Loop ---------------------------------------------------------------------------------

def test_pergunta_com_ferramenta(novo_agente):
    agente, cliente = novo_agente([
        usar(("faturamento", DEZ), entrada=1000, saida=50),
        texto("Você faturou R$ 300,00 em dezembro, 50% a mais que o período anterior.", entrada=1500, saida=40),
    ])
    r = agente.responder("Quanto faturei em dezembro?", hoje=HOJE)

    assert r.texto.startswith("Você faturou R$ 300,00")
    assert [(f.nome, f.ok) for f in r.ferramentas] == [("faturamento", True)]
    assert r.grafico["tipo"] == "linha"
    assert r.fonte[0]["tabelas"] == ["vendas"]
    assert r.uso["tokens_entrada"] == 2500 and r.uso["tokens_saida"] == 90 and r.uso["passos"] == 2
    assert r.uso["modelo"] == "modelo-de-teste"
    assert r.uso["tokens_cache_escrita"] == 0 and r.uso["tokens_cache_leitura"] == 0

    # o resultado real do banco voltou para o Claude
    bloco = resultado_enviado(cliente.chamadas[1])[0]
    assert bloco["type"] == "tool_result" and not bloco.get("is_error")
    assert json.loads(bloco["content"])["resumo"]["faturamento"] == 300.0


def test_thinking_volta_inteiro_para_a_api(novo_agente):
    # modelos com thinking: a API exige o bloco com texto e assinatura no turno seguinte
    agente, cliente = novo_agente([
        usar(("faturamento", DEZ), pensamento="Dezembro é 01/12 a 31/12."),
        texto("Você faturou R$ 300,00."),
    ])
    agente.responder("Quanto faturei em dezembro?", hoje=HOJE)

    enviado = cliente.chamadas[1]["messages"][-2]
    assert enviado["role"] == "assistant"
    assert enviado["content"][0] == {"type": "thinking", "thinking": "Dezembro é 01/12 a 31/12.",
                                     "signature": "assinatura-falsa"}
    assert enviado["content"][1]["type"] == "tool_use"


def test_chamada_a_api_usa_modelo_prompt_e_ferramentas(novo_agente):
    agente, cliente = novo_agente([texto("Olá!")])
    agente.responder("oi", hoje=HOJE)
    chamada = cliente.chamadas[0]
    assert chamada["model"] == "modelo-de-teste" and chamada["max_tokens"] == 500
    [sistema] = chamada["system"]
    assert "2026-12-15" in sistema["text"] and "terça-feira" in sistema["text"]
    assert {t["name"] for t in chamada["tools"]} == {
        "top_produtos", "faturamento", "estoque_baixo", "vendas_canceladas", "consultar_sql"}


def test_cache_de_prompt_ligado_e_contabilizado(novo_agente):
    agente, cliente = novo_agente([
        usar(("faturamento", DEZ), entrada=50, saida=30, cache_escrita=4000),
        texto("Você faturou R$ 300,00.", entrada=200, saida=20, cache_escrita=300, cache_leitura=4000),
    ])
    r = agente.responder("Quanto faturei em dezembro?", hoje=HOJE)

    for chamada in cliente.chamadas:
        # um ponto no fim do prompt de sistema (comum às perguntas do dia) e o automático no fim
        assert chamada["system"][-1]["cache_control"] == {"type": "ephemeral"}
        assert chamada["cache_control"] == {"type": "ephemeral"}
    assert cliente.chamadas[0]["system"] == cliente.chamadas[1]["system"]  # prefixo estável no loop
    assert r.uso["tokens_entrada"] == 250  # só a parte fora do cache
    assert r.uso["tokens_cache_escrita"] == 4300 and r.uso["tokens_cache_leitura"] == 4000


def parada(msg, motivo):
    msg.stop_reason = motivo
    return msg


def test_resposta_cortada_no_limite_avisa(novo_agente):
    agente, _ = novo_agente([
        usar(("faturamento", DEZ)),
        parada(texto("Você faturou R$ 300,00. Detalhando por semana: na primeira"), "max_tokens"),
    ])
    r = agente.responder("Quanto faturei em dezembro, semana a semana?", hoje=HOJE)

    assert r.texto.startswith("Você faturou R$ 300,00")
    assert "foi interrompida" in r.texto  # nunca parece uma resposta completa
    assert r.avisos[-1] == "resposta cortada no limite de 500 tokens"


def test_corte_no_meio_da_chamada_nao_executa_ferramenta(novo_agente):
    agente, cliente = novo_agente([parada(usar(("faturamento", {"inicio": "2026-12-01"})), "max_tokens")])
    r = agente.responder("Quanto faturei?", hoje=HOJE)

    assert r.ferramentas == [] and len(cliente.chamadas) == 1
    assert r.texto.startswith("Não consegui concluir a resposta")
    assert "cortada no limite" in r.avisos[-1]


def test_recusa_do_modelo_vira_resposta_educada(novo_agente):
    agente, _ = novo_agente([parada(texto(""), "refusal")])
    r = agente.responder("...", hoje=HOJE)

    assert r.texto.startswith("Não posso ajudar com esse pedido")
    assert r.avisos == ["o modelo recusou o pedido"]


def test_varias_ferramentas_na_mesma_resposta(novo_agente):
    agente, cliente = novo_agente([
        usar(("estoque_baixo", {}), ("top_produtos", DEZ)),
        texto("Resumo pronto."),
    ])
    r = agente.responder("Como está o estoque e o que mais vendeu?", hoje=HOJE)
    assert [f.nome for f in r.ferramentas] == ["estoque_baixo", "top_produtos"]
    assert len(resultado_enviado(cliente.chamadas[1])) == 2
    assert r.grafico["eixos"]["y"] == "quantidade"  # gráfico da última ferramenta
    assert len(r.fonte) == 2


def test_erro_da_ferramenta_volta_para_o_claude(novo_agente):
    agente, cliente = novo_agente([
        usar(("faturamento", {"inicio": "2026-12-01"})),  # falta "fim"
        texto("Preciso saber o fim do período."),
    ])
    r = agente.responder("faturamento?", hoje=HOJE)
    bloco = resultado_enviado(cliente.chamadas[1])[0]
    assert bloco["is_error"] is True and "faltam argumentos" in bloco["content"]
    assert r.ferramentas[0].ok is False


def test_avisos_das_ferramentas_chegam_na_resposta(novo_agente):
    agente, _ = novo_agente([
        usar(("faturamento", {"inicio": "2027-02-01", "fim": "2027-02-28"})),
        texto("Não houve vendas em fevereiro."),
    ])
    r = agente.responder("e fevereiro?", hoje=HOJE)
    assert any("Nenhuma venda" in a for a in r.avisos)
    assert r.grafico is None


def test_limite_de_passos(novo_agente):
    agente, cliente = novo_agente([usar(("estoque_baixo", {}))], repetir_ultimo=True)
    r = agente.responder("loop", hoje=HOJE)
    assert len(cliente.chamadas) == CONFIG.max_passos
    assert "limite de etapas" in r.texto


def test_historico_vira_mensagens(novo_agente):
    agente, cliente = novo_agente([texto("Certo.")])
    agente.responder("e em novembro?", hoje=HOJE, historico=[
        {"papel": "assistente", "texto": "Olá! Como posso ajudar?"},  # descartada: a API começa pelo usuário
        {"papel": "usuario", "texto": "Quanto vendi em dezembro?"},
        {"papel": "assistente", "texto": "R$ 300,00."},
    ])
    papeis = [m["role"] for m in cliente.chamadas[0]["messages"]]
    assert papeis == ["user", "assistant", "user"]


def test_falha_da_api_vira_erro_do_agente(banco_com_dados):
    agente = Agente(ClienteQueFalha(), partial(conectar_leitura, banco_com_dados), config=CONFIG)
    with pytest.raises(ErroAgente):
        agente.responder("oi", hoje=HOJE)


def test_prompt_do_cliente_entra_no_sistema():
    texto_prompt = montar_prompt(HOJE, "America/Sao_Paulo", "Aqui 'pedido' significa venda.")
    assert "## Sobre este cliente" in texto_prompt and "'pedido' significa venda" in texto_prompt
    assert "## Sobre este cliente" not in montar_prompt(HOJE, "America/Sao_Paulo")


# SQL de reserva ----------------------------------------------------------------------

def test_consulta_livre_pelo_loop(novo_agente):
    consulta = ("SELECT c.nome, SUM(v.valor_total) AS total FROM vendas v JOIN clientes c ON c.id = v.cliente_id "
                "WHERE v.status = 'concluida' AND v.data_hora >= '2026-12-01' AND v.data_hora < '2027-01-01' "
                "GROUP BY c.nome ORDER BY total DESC")
    agente, cliente = novo_agente([
        usar(("consultar_sql", {"consulta": consulta, "motivo": "melhor cliente"})),
        texto("Seu melhor cliente é a Padaria."),
    ])
    r = agente.responder("Quem é meu melhor cliente?", hoje=HOJE)
    saida = json.loads(resultado_enviado(cliente.chamadas[1])[0]["content"])
    assert saida["dados"][0]["nome"] == "Padaria"
    assert any("consulta livre" in a for a in r.avisos)


@pytest.mark.parametrize(
    "consulta",
    [
        "DELETE FROM vendas",
        "SELECT 1; DROP TABLE vendas",
        "UPDATE produtos SET nome = 'x'",
        "SELECT pg_sleep(10)",
        "SELECT * FROM vendas -- comentário",
        "WITH x AS (SELECT 1) SELECT * FROM x FOR UPDATE",
        "SET ROLE postgres",
        "",
    ],
)
def test_consulta_livre_recusa_o_que_nao_e_leitura(consulta):
    with pytest.raises(ConsultaRecusada):
        validar(consulta)


def test_consulta_livre_aceita_select_e_with():
    assert validar("select 1;") == "select 1"
    assert validar("WITH t AS (SELECT 1 AS a) SELECT a FROM t").startswith("WITH")


def test_consulta_livre_nao_le_tabelas_fora_do_modelo(agente):
    from agente.ferramentas import executar

    with pytest.raises(ConsultaRecusada, match="o banco recusou"):
        executar(agente, "consultar_sql", {"consulta": "SELECT * FROM db_migracoes", "motivo": "teste"})


# Traces (OpenTelemetry / OpenInference) -------------------------------------------------

def test_traces_registram_pergunta_chamadas_e_ferramentas(novo_agente):
    exportador = InMemorySpanExporter()
    provedor = TracerProvider()
    provedor.add_span_processor(SimpleSpanProcessor(exportador))
    agente, _ = novo_agente(
        [usar(("faturamento", DEZ), entrada=1000, saida=50), texto("R$ 300,00", entrada=1500, saida=40)],
        tracer=provedor.get_tracer("teste"),
    )
    agente.responder("Quanto faturei em dezembro?", hoje=HOJE)

    spans = {s.name: s for s in exportador.get_finished_spans()}
    assert set(spans) == {"chat", "claude", "ferramenta.faturamento"}
    chat = spans["chat"]
    assert chat.attributes["openinference.span.kind"] == "AGENT"
    assert chat.attributes["input.value"] == "Quanto faturei em dezembro?"
    assert chat.attributes["output.value"] == "R$ 300,00"
    assert chat.attributes["llm.token_count.total"] == 2590
    assert spans["ferramenta.faturamento"].attributes["openinference.span.kind"] == "TOOL"
    assert spans["ferramenta.faturamento"].parent.span_id == chat.context.span_id


# Endpoint /chat -----------------------------------------------------------------------

@pytest.fixture
def cliente_http(novo_agente, monkeypatch):
    from agente.main import app, obter_agente

    monkeypatch.setenv("AGENTE_TOKEN", "segredo")
    estado = {}

    def fabricar(roteiro):
        agente, api = novo_agente(roteiro)
        estado["api"] = api
        app.dependency_overrides[obter_agente] = lambda: agente
        return TestClient(app)

    yield fabricar, estado
    app.dependency_overrides.clear()


AUTH = {"Authorization": "Bearer segredo"}


def test_endpoint_chat(cliente_http):
    fabricar, _ = cliente_http
    http = fabricar([usar(("top_produtos", DEZ)), texto("A Camiseta foi a mais vendida.")])
    resposta = http.post("/chat", headers=AUTH, json={"pergunta": "O que mais vendeu?", "usuario": "dono"})
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["texto"] == "A Camiseta foi a mais vendida."
    assert corpo["grafico"]["tipo"] == "barras"
    assert corpo["fonte"][0]["tabelas"] == ["itens_venda", "vendas", "produtos"]
    assert corpo["ferramentas"][0]["nome"] == "top_produtos"
    assert corpo["uso"]["passos"] == 2


def test_endpoint_recusa_sem_token_ou_token_errado(cliente_http):
    fabricar, _ = cliente_http
    http = fabricar([texto("não deveria chegar aqui")])
    assert http.post("/chat", json={"pergunta": "oi"}).status_code == 401
    assert http.post("/chat", headers={"Authorization": "Bearer errado"}, json={"pergunta": "oi"}).status_code == 401


def test_endpoint_sem_token_configurado(cliente_http, monkeypatch):
    fabricar, _ = cliente_http
    http = fabricar([texto("x")])
    monkeypatch.delenv("AGENTE_TOKEN")
    assert http.post("/chat", headers=AUTH, json={"pergunta": "oi"}).status_code == 503


def test_endpoint_valida_pedido(cliente_http):
    fabricar, _ = cliente_http
    http = fabricar([texto("x")])
    assert http.post("/chat", headers=AUTH, json={"pergunta": ""}).status_code == 422
    assert http.post("/chat", headers=AUTH, json={"pergunta": "oi", "historico": [{"papel": "sistema", "texto": "x"}]}).status_code == 422


def test_endpoint_falha_da_api_vira_502(cliente_http):
    fabricar, _ = cliente_http
    http = fabricar([ConnectionError("sem rede")])
    resposta = http.post("/chat", headers=AUTH, json={"pergunta": "oi"})
    assert resposta.status_code == 502
    assert "Tente de novo" in resposta.json()["detail"]
