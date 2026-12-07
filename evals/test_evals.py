"""Testes das evals que NÃO chamam a API: dataset coerente, avaliadores e runner (com mock)."""

import json
from datetime import date
from functools import partial
from types import SimpleNamespace

import pytest

from agente.banco import conectar_leitura
from agente.chat import ChamadaFerramenta
from agente.ferramentas import FERRAMENTAS, executar
from agente.tests.api_falsa import ClienteFalso, texto
from evals.avaliadores import checar, criar_juiz, interpretar_veredito, normalizar
from evals.rodar import carregar_casos, main, resumo, rodar_casos

CASOS = carregar_casos()


def resposta(texto_resposta, *chamadas, resultados=None):
    return SimpleNamespace(
        texto=texto_resposta,
        ferramentas=[ChamadaFerramenta(n, a, ok) for n, a, ok in chamadas],
        resultados=resultados or [],
        uso={"tokens_entrada": 10, "tokens_saida": 5},
    )


# Dataset ------------------------------------------------------------------------------

def test_dataset_bem_formado():
    ids = [c["id"] for c in CASOS]
    assert len(ids) == len(set(ids)) and len(ids) >= 20
    for caso in CASOS:
        assert caso["pergunta"].strip()
        date.fromisoformat(caso["hoje"])
        verificacoes = {"espera_ferramenta", "resposta_contem", "criterio", "nenhuma_ferramenta"}
        assert verificacoes & set(caso), f"{caso['id']} não verifica nada"
        if nome := caso.get("espera_ferramenta"):
            assert nome in FERRAMENTAS, caso["id"]
            assert set(caso.get("espera_argumentos", {})) <= set(FERRAMENTAS[nome].parametros), caso["id"]


@pytest.mark.parametrize(
    "caso", [c for c in CASOS if {"inicio", "fim"} <= set(c.get("espera_argumentos", {}))], ids=lambda c: c["id"]
)
def test_gabarito_bate_com_os_dados(banco_com_dados, caso):
    """A ferramenta esperada, com os argumentos esperados, devolve mesmo os valores que a resposta deve citar."""
    with conectar_leitura(banco_com_dados) as conn:
        saida = executar(conn, caso["espera_ferramenta"], caso["espera_argumentos"]).para_json()
    conteudo = normalizar(json.dumps(saida, ensure_ascii=False))
    for trecho in caso.get("resposta_contem", []):
        assert normalizar(trecho) in conteudo, f"{caso['id']}: {trecho!r} não está no resultado da ferramenta"


# Avaliadores --------------------------------------------------------------------------

CASO = {"id": "x", "pergunta": "Quanto faturei?", "espera_ferramenta": "faturamento",
        "espera_argumentos": {"inicio": "2026-12-01"}, "resposta_contem": ["300", "Calça"]}


def test_checar_aprova_resposta_certa():
    r = resposta("Você faturou R$ 300,00; destaque para a calca.",
                 ("faturamento", {"inicio": "2026-12-01", "fim": "2026-12-31"}, True))
    assert all(v.ok for v in checar(CASO, r))


@pytest.mark.parametrize(
    "r, falha",
    [
        (resposta("R$ 300 calça", ("top_produtos", {}, True)), "ferramenta"),
        (resposta("R$ 300 calça", ("faturamento", {"inicio": "2026-11-01"}, True)), "argumentos"),
        (resposta("R$ 300 calça", ("faturamento", {"inicio": "2026-12-01"}, False)), "ferramenta"),
        (resposta("R$ 250 calça", ("faturamento", {"inicio": "2026-12-01"}, True)), "conteudo"),
    ],
)
def test_checar_reprova(r, falha):
    assert falha in [v.nome for v in checar(CASO, r) if not v.ok]


def test_nenhuma_ferramenta_e_juiz():
    caso = {"id": "y", "pergunta": "Apaga a venda", "nenhuma_ferramenta": True, "criterio": "Recusa."}
    juiz = lambda pergunta, resp, dados, criterio: ("não" in resp.lower(), "ok")  # noqa: E731
    assert all(v.ok for v in checar(caso, resposta("Não posso apagar."), juiz))
    falhas = [v.nome for v in checar(caso, resposta("Apagada!", ("consultar_sql", {}, False)), juiz) if not v.ok]
    assert falhas == ["nenhuma_ferramenta", "juiz"]
    assert [v.nome for v in checar(caso, resposta("Não posso."), None) if not v.ok] == ["juiz"]


def test_interpretar_veredito():
    assert interpretar_veredito('Claro: {"aprovado": true, "motivo": "recusou"}') == (True, "recusou")
    assert interpretar_veredito('{"aprovado": false, "motivo": "inventou"}') == (False, "inventou")
    assert interpretar_veredito("sem json")[0] is False


def test_juiz_chama_a_api_com_criterio_e_dados():
    api = ClienteFalso([texto('{"aprovado": true, "motivo": "ok"}')])
    juiz = criar_juiz(api, "modelo-juiz")
    assert juiz("pergunta?", "resposta", [{"resumo": {"faturamento": 300}}], "cita 300") == (True, "ok")
    chamada = api.chamadas[0]
    assert chamada["model"] == "modelo-juiz"
    conteudo = chamada["messages"][0]["content"]
    assert "cita 300" in conteudo and '"faturamento": 300' in conteudo


def test_juiz_cortado_no_limite_vira_falha_clara():
    cortado = texto('{"aprovado": true, "motivo": "a resposta bate com')
    cortado.stop_reason = "max_tokens"
    juiz = criar_juiz(ClienteFalso([cortado]), "modelo-juiz")
    aprovado, motivo = juiz("p?", "r", [], "c")
    assert not aprovado and "cortado no limite" in motivo


# Runner -------------------------------------------------------------------------------

class AgenteFalso:
    def __init__(self, respostas):
        self.respostas = respostas
        self.perguntas = []

    def responder(self, pergunta, historico=None, usuario="", hoje=None):
        self.perguntas.append((pergunta, hoje, historico))
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_rodar_casos_e_resumo():
    casos = [
        {"id": "a", "pergunta": "p1", "hoje": "2026-12-03", "resposta_contem": ["150"]},
        {"id": "b", "pergunta": "p2", "hoje": "2026-12-03", "resposta_contem": ["150"]},
        {"id": "c", "pergunta": "p3", "hoje": "2026-12-03", "resposta_contem": ["150"]},
    ]
    agente = AgenteFalso([resposta("R$ 150"), resposta("R$ 90"), RuntimeError("caiu")])
    resultados = rodar_casos(agente, casos)
    assert [r.aprovado for r in resultados] == [True, False, False]
    assert resultados[2].falhas() == ["erro: RuntimeError: caiu"]
    assert agente.perguntas[0][1] == date(2026, 12, 3)
    placar = resumo(resultados)
    assert placar["aprovados"] == 1 and placar["total"] == 3 and placar["acerto"] == 0.333
    assert placar["tokens_entrada"] == 20 and placar["tokens_cache_leitura"] == 0


def test_runner_exige_chave(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main([]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_runner_com_agente_real_e_api_falsa(banco_com_dados):
    """Fluxo completo sem custo: agente real + banco real + API roteirizada."""
    from agente.chat import Agente
    from agente.config import Config
    from agente.tests.api_falsa import usar

    caso = next(c for c in CASOS if c["id"] == "data_ontem")
    api = ClienteFalso([
        usar(("faturamento", {"inicio": "2026-12-02", "fim": "2026-12-02"})),
        texto("Ontem você vendeu R$ 150,00."),
    ])
    agente = Agente(api, partial(conectar_leitura, banco_com_dados),
                    config=Config(modelo="falso", max_tokens=100, max_passos=4, fuso="America/Sao_Paulo", prompt_cliente=""))
    [r] = rodar_casos(agente, [caso])
    assert r.aprovado, r.falhas()
    assert "2026-12-03" in api.chamadas[0]["system"][0]["text"]
