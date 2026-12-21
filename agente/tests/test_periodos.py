"""Período comparativo: a mesma tabela de casos (fixtures/periodos.json) vale para o agente e para o painel."""

import json
from datetime import date
from pathlib import Path

import pytest

from agente.ferramentas import executar
from agente.ferramentas.base import Periodo
from agente.tests.api_falsa import ClienteFalso, texto, usar

TABELA = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "periodos.json").read_text(encoding="utf-8"))
CASOS = TABELA["este_mes"] + TABELA["outros_periodos"]


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c["caso"])
def test_periodo_anterior_segue_a_tabela(caso):
    anterior = Periodo.de(*caso["atual"]).anterior(hoje=date.fromisoformat(caso["hoje"]))
    assert anterior == Periodo.de(*caso["anterior"])


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c["caso"])
def test_faturamento_compara_com_o_periodo_da_tabela(agente, caso):
    inicio, fim = caso["atual"]
    r = executar(agente, "faturamento", {"inicio": inicio, "fim": fim}, hoje=date.fromisoformat(caso["hoje"]))
    assert r.resumo["periodo_anterior"] == Periodo.de(*caso["anterior"]).texto()


def test_o_modelo_nao_informa_a_data_de_hoje(agente):
    with pytest.raises(ValueError, match="argumentos desconhecidos: hoje"):
        executar(agente, "faturamento", {"inicio": "2026-12-01", "fim": "2026-12-21", "hoje": "2026-12-21"})


def test_chat_passa_a_data_de_hoje_para_a_comparacao(banco_com_dados):
    from functools import partial

    from agente.banco import conectar_leitura
    from agente.chat import Agente
    from agente.config import Config

    cliente = ClienteFalso([usar(("faturamento", {"inicio": "2028-02-01", "fim": "2028-02-29"})), texto("ok")])
    agente = Agente(cliente, partial(conectar_leitura, banco_com_dados), config=Config(fuso="America/Sao_Paulo"))
    r = agente.responder("Quanto faturei este mês?", hoje=date(2028, 2, 29))
    assert r.resultados[0]["resumo"]["periodo_anterior"] == "01/01/2028 a 29/01/2028"
