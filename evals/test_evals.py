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
from evals.rodar import agrupar_por_semente, carregar_casos, main, por_meta, resumo, rodar_casos, semear_extra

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
        verificacoes = {"espera_ferramenta", "resposta_contem", "criterio", "nenhuma_ferramenta", "espera_grafico"}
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


def test_estoque_baixo_total_bate_com_a_semente_extra(banco_com_dados):
    [caso] = [c for c in CASOS if c["id"] == "estoque_baixo_total"]
    semear_extra(banco_com_dados, caso)
    with conectar_leitura(banco_com_dados) as conn:
        saida = executar(conn, caso["espera_ferramenta"]).para_json()
    assert saida["total"] == 200 and saida["truncado"] is True
    assert caso["resposta_contem"] == ["200"]


def test_casos_com_semente_extra_ficam_em_banco_separado():
    grupos = agrupar_por_semente(CASOS)
    assert sorted(c["id"] for _, casos in grupos for c in casos) == sorted(c["id"] for c in CASOS)
    assert all(len({c.get("semente_extra") for c in casos}) == 1 for _, casos in grupos)
    assert "estoque_baixo_total" not in {c["id"] for extra, casos in grupos if extra is None for c in casos}


CONCLUIDAS_DEZ = "v.status = 'concluida' AND v.data_hora >= '2026-12-01 00:00-03' AND v.data_hora < '2027-01-01 00:00-03'"

# Fatos que os critérios dos casos sem gabarito de ferramenta afirmam; conferidos direto na semente.
FATOS = {
    "produto_preco": ("SELECT preco_venda FROM produtos WHERE nome = 'Calça'", [(150,)]),
    "produto_categoria": ("SELECT nome FROM produtos WHERE categoria = 'Acessórios' ORDER BY nome", [("Boné",), ("Cinto",)]),
    "produto_estoque_um": ("SELECT e.quantidade_atual FROM estoque e JOIN produtos p ON p.id = e.produto_id"
                           " WHERE p.nome = 'Calça'", [(10,)]),
    "produto_inexistente": ("SELECT count(*) FROM produtos WHERE nome ILIKE '%tênis%'", [(0,)]),
    "produto_inativo": ("SELECT ativo FROM produtos WHERE nome = 'Meia'", [(False,)]),
    "vendas_por_vendedor": (f"SELECT sum(v.valor_total), count(*) FROM vendas v JOIN vendedores d ON d.id = v.vendedor_id"
                            f" WHERE d.nome = 'Ana' AND {CONCLUIDAS_DEZ}", [(150, 2)]),
    "grafico_por_vendedor": (f"SELECT d.nome, sum(v.valor_total) FROM vendas v JOIN vendedores d ON d.id = v.vendedor_id"
                             f" WHERE {CONCLUIDAS_DEZ} GROUP BY d.nome ORDER BY d.nome", [("Ana", 150), ("Bruno", 150)]),
    "vendas_pendentes": ("SELECT v.numero, v.valor_total, c.nome FROM vendas v JOIN clientes c ON c.id = v.cliente_id"
                         " WHERE v.status = 'pendente' AND v.data_hora >= '2026-12-01 00:00-03'"
                         " AND v.data_hora < '2027-01-01 00:00-03'", [("1004", 80, "Padaria")]),
    "vendas_por_canal": (f"SELECT sum(v.valor_total) FROM vendas v WHERE v.canal = 'online' AND {CONCLUIDAS_DEZ}", [(150,)]),
    "menos_vendido": (f"SELECT p.nome, coalesce(sum(i.quantidade), 0) FROM produtos p"
                      f" LEFT JOIN itens_venda i ON i.produto_id = p.id"
                      f" AND i.venda_id IN (SELECT v.id FROM vendas v WHERE {CONCLUIDAS_DEZ})"
                      f" WHERE p.ativo GROUP BY p.nome ORDER BY 2, p.nome",
                      [("Bermuda", 0), ("Cinto", 0), ("Boné", 1), ("Calça", 1), ("Camiseta", 3)]),
}


@pytest.mark.parametrize("caso_id", sorted(FATOS))
def test_fatos_dos_criterios_batem_com_a_semente(banco_com_dados, caso_id):
    assert caso_id in {c["id"] for c in CASOS}
    consulta, esperado = FATOS[caso_id]
    with conectar_leitura(banco_com_dados) as conn:
        linhas = conn.execute(consulta).fetchall()
    assert [tuple(map(_numero, linha)) for linha in linhas] == [tuple(map(_numero, linha)) for linha in esperado]


def _numero(valor):
    """Decimal e int viram float para comparar; texto e booleano ficam como estão."""
    if isinstance(valor, bool) or isinstance(valor, str):
        return valor
    return float(valor)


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


def test_espera_grafico():
    caso = {"id": "g", "pergunta": "Gráfico?", "espera_grafico": True}
    com = resposta("Aqui está.")
    com.grafico = {"tipo": "linha", "eixos": {"x": "dia", "y": "faturamento"}, "dados": [{"rotulo": "01/12", "faturamento": 100}]}
    assert all(v.ok for v in checar(caso, com))
    sem = resposta("Aqui está.")  # sem atributo grafico
    vazio = resposta("Aqui está.")
    vazio.grafico = {"tipo": "linha", "dados": []}
    for r in (sem, vazio):
        assert [v.nome for v in checar(caso, r) if not v.ok] == ["grafico"]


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


# Meta (docs/meta.md) ------------------------------------------------------------------

def test_filtro_por_meta():
    estoque = carregar_casos(metas=["M4"])
    assert estoque and {c["meta"] for c in estoque} == {"M4"}
    assert len(carregar_casos(metas=["M2", "M4"])) > len(estoque)
    with pytest.raises(SystemExit, match="M99"):
        carregar_casos(metas=["M99"])


def test_placar_por_meta():
    casos = [{"id": "a", "meta": "M10"}, {"id": "b", "meta": "M2"}, {"id": "c", "meta": "M2"}]
    resultados = [SimpleNamespace(id="a", aprovado=True), SimpleNamespace(id="b", aprovado=True),
                  SimpleNamespace(id="c", aprovado=False)]
    assert por_meta(casos, resultados) == {"M2": (1, 2), "M10": (1, 1)}
