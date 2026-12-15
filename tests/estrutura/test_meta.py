"""docs/meta.md é a fonte da verdade: confere que a tabela de itens está coerente com testes e evals."""

import json
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
META = RAIZ / "docs" / "meta.md"
SITUACAO = re.compile(r"^(feito|parcial #\d+|pendente #\d+)$")
MINIMO_CASOS = 3


def itens() -> dict[str, dict]:
    resultado = {}
    for linha in META.read_text(encoding="utf-8").splitlines():
        colunas = [c.strip() for c in linha.strip().strip("|").split("|")]
        if len(colunas) == 4 and re.fullmatch(r"M\d+", colunas[0]):
            id_, descricao, verificado, situacao = colunas
            assert id_ not in resultado, f"{id_} repetido em docs/meta.md"
            resultado[id_] = {"descricao": descricao, "situacao": situacao,
                              "evals": "evals" in verificado,
                              "arquivos": re.findall(r"`([^`]+)`", verificado)}
    return resultado


ITENS = itens()
CASOS = json.loads((RAIZ / "evals" / "dataset.json").read_text(encoding="utf-8"))["casos"]


def test_meta_curta_e_com_itens():
    assert len(META.read_text(encoding="utf-8").splitlines()) <= 200
    assert len(ITENS) >= 5


@pytest.mark.parametrize("id_", ITENS)
def test_situacao_valida(id_):
    assert SITUACAO.match(ITENS[id_]["situacao"]), f"{id_}: use feito, 'parcial #issue' ou 'pendente #issue'"


@pytest.mark.parametrize("id_", [i for i, item in ITENS.items() if item["situacao"] == "feito"])
def test_item_feito_tem_prova(id_):
    item = ITENS[id_]
    assert item["evals"] or item["arquivos"], f"{id_} está feito sem dizer o que prova"
    for arquivo in item["arquivos"]:
        assert (RAIZ / arquivo).is_file(), f"{id_} cita {arquivo}, que não existe"
    if item["evals"]:
        casos = [c["id"] for c in CASOS if c.get("meta") == id_]
        assert len(casos) >= MINIMO_CASOS, f"{id_} tem só {len(casos)} casos de eval (mínimo {MINIMO_CASOS})"


def test_todo_caso_de_eval_aponta_para_um_item():
    sem_item = [c["id"] for c in CASOS if c.get("meta") not in ITENS]
    assert not sem_item, f"casos sem item válido de docs/meta.md: {sem_item}"


def test_itens_com_evals_tem_casos():
    for id_, item in ITENS.items():
        if item["evals"]:
            assert any(c.get("meta") == id_ for c in CASOS), f"{id_} diz 'evals' mas não tem casos"
