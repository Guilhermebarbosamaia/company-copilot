"""Formato numérico decidido por coluna: '1.234' nunca vira 1,234 em silêncio."""

import logging
from decimal import Decimal

import pandas as pd
import pytest

from conectores.planilha import importar
from conectores.sincronizador import rodar_uma_vez, sincronizar


def gravar_precos(pasta, precos, extensao="csv"):
    dados = {"codigo": [f"P{i}" for i in range(1, len(precos) + 1)], "nome": "Produto", "preco_venda": precos}
    df = pd.DataFrame(dados, dtype=object)
    if extensao == "xlsx":
        df.to_excel(pasta / "produtos.xlsx", index=False)
    else:
        df.to_csv(pasta / "produtos.csv", sep=";", index=False)


def precos_no_banco(leitura):
    return [p for (p,) in leitura.execute("SELECT preco_venda FROM produtos ORDER BY id").fetchall()]


@pytest.mark.parametrize("extensao", ["csv", "xlsx"])
@pytest.mark.parametrize(
    "precos, esperado",
    [
        (["1.234", "1,50"], ["1234", "1.50"]),
        (["1,50", "1.234"], ["1.50", "1234"]),  # o indício pode vir antes ou depois
        (["1.234,00"], ["1234"]),
        (["1,234.56", "1.5"], ["1234.56", "1.5"]),
        (["1.234", "1.5"], ["1.234", "1.5"]),  # ponto decimal claro: 1.234 é decimal
        (["1,234", "1.5"], ["1234", "1.5"]),
        (["R$ 1.234,00"], ["1234"]),
        (["R$\u00a01.234,00"], ["1234"]),
        (["-1.234,50"], ["-1234.50"]),
        (["1.234.567"], ["1234567"]),
        (["0.532", "1.250"], ["0.532", "1.250"]),  # zero à esquerda só pode ser decimal
        (["10", "250"], ["10", "250"]),
    ],
)
def test_formato_decidido_pela_coluna(conector, leitura, tmp_path, extensao, precos, esperado):
    # quantidade aceita negativo e 3 casas; usa estoque para não esbarrar nas regras de preço
    gravar_precos(tmp_path, ["1"] * len(precos))
    dados = {"produto": [f"P{i}" for i in range(1, len(precos) + 1)], "quantidade_atual": precos}
    df = pd.DataFrame(dados, dtype=object)
    if extensao == "xlsx":
        df.to_excel(tmp_path / "estoque.xlsx", index=False)
    else:
        df.to_csv(tmp_path / "estoque.csv", sep=";", index=False)
    relatorio = importar(conector, tmp_path)

    assert relatorio.rejeicoes == [] and relatorio.avisos == []
    lidos = [q for (q,) in leitura.execute("SELECT quantidade_atual FROM estoque ORDER BY id").fetchall()]
    assert lidos == [Decimal(e) for e in esperado]


@pytest.mark.parametrize("texto, lido, no_aviso", [("1.234", "1234", "1234"), ("12.500", "12500", "12500"), ("1,234", "1.234", "1,234")])
def test_so_valores_ambiguos_assume_brasileiro_e_avisa(conector, leitura, tmp_path, texto, lido, no_aviso):
    gravar_precos(tmp_path, ["1"])
    (tmp_path / "estoque.csv").write_text(f"produto;quantidade_atual\nP1;{texto}\n", encoding="utf-8")
    relatorio = importar(conector, tmp_path)

    assert leitura.execute("SELECT quantidade_atual FROM estoque").fetchone()[0] == Decimal(lido)
    [aviso] = relatorio.avisos
    assert "estoque.csv" in aviso and "'quantidade_atual'" in aviso and "linha 2" in aviso
    assert "formato brasileiro" in aviso and f"'{texto}' lido como {no_aviso}" in aviso
    assert aviso in relatorio.texto()


@pytest.mark.parametrize("extensao", ["csv", "xlsx"])
def test_formatos_conflitantes_rejeitam_o_arquivo(conector, leitura, tmp_path, extensao):
    gravar_precos(tmp_path, ["10", "1.234,00", "1,234.56"], extensao)
    relatorio = importar(conector, tmp_path)

    [rejeicao] = relatorio.rejeicoes
    assert rejeicao.linha == 4
    assert "formatos numéricos conflitantes" in rejeicao.motivo and "'preco_venda'" in rejeicao.motivo
    assert "'1.234,00' na linha 3" in rejeicao.motivo and "'1,234.56' na linha 4" in rejeicao.motivo
    assert precos_no_banco(leitura) == []


def test_numero_nativo_do_excel_passa_direto(conector, leitura, tmp_path):
    # 1.5 e 1.234 nativos não são texto: nem indicam formato americano nem viram 1234
    gravar_precos(tmp_path, [1234.5, 1.5, "1.234", "2,50", 7], "xlsx")
    dados = {"produto": ["P1", "P2"], "quantidade_atual": [1.234, 1234.5]}
    pd.DataFrame(dados).to_excel(tmp_path / "estoque.xlsx", index=False)
    relatorio = importar(conector, tmp_path)

    assert relatorio.rejeicoes == [] and relatorio.avisos == []
    assert precos_no_banco(leitura) == [Decimal(p) for p in ("1234.50", "1.50", "1234", "2.50", "7")]
    lidos = [q for (q,) in leitura.execute("SELECT quantidade_atual FROM estoque ORDER BY id").fetchall()]
    assert lidos == [Decimal("1.234"), Decimal("1234.5")]


def test_codigo_numerico_do_excel_continua_texto(conector, leitura, tmp_path):
    pd.DataFrame({"codigo": [1001, "A2"], "nome": ["Um", "Dois"], "lote": [15, "B"]}).to_excel(
        tmp_path / "produtos.xlsx", index=False)
    importar(conector, tmp_path)
    assert leitura.execute("SELECT codigo, extras FROM produtos ORDER BY id").fetchall() == [
        ("1001", {"lote": "15"}), ("A2", {"lote": "B"})]


@pytest.mark.parametrize("texto", ["abc", "1.23,45", "1,2,3", "12.34.567"])
def test_numero_invalido_rejeita_so_a_linha(conector, leitura, tmp_path, texto):
    gravar_precos(tmp_path, ["1,50", texto, "1.234"])
    relatorio = importar(conector, tmp_path)

    [rejeicao] = relatorio.rejeicoes
    assert rejeicao.linha == 3
    assert "preco_venda" in rejeicao.motivo and f"número inválido: '{texto}'" in rejeicao.motivo
    assert precos_no_banco(leitura) == [Decimal("1.50"), Decimal("1234")]


def test_aviso_aparece_na_sincronizacao(conector, leitura, tmp_path):
    gravar_precos(tmp_path, ["1.234"])
    r = sincronizar(conector, tmp_path)
    assert r.status == "ok"
    detalhes = leitura.execute("SELECT detalhes FROM sincronizacoes").fetchone()[0]
    assert "aviso: produtos.csv" in detalhes and "formato brasileiro" in detalhes


def test_aviso_nao_se_perde_quando_o_relatorio_e_cortado(conector, leitura, tmp_path):
    (tmp_path / "vendedores.csv").write_text(
        "codigo;nome\n" + "".join(f"V{i};\n" for i in range(1, 801)), encoding="utf-8")
    gravar_precos(tmp_path, ["1.234"])
    sincronizar(conector, tmp_path)
    assert "formato brasileiro" in leitura.execute("SELECT detalhes FROM sincronizacoes").fetchone()[0]


def test_aviso_aparece_no_log_do_sincronizador(banco, tmp_path, caplog):
    from conectores.planilha.importador import FUSO_PADRAO, Mapeamento

    gravar_precos(tmp_path, ["1.234"])
    with caplog.at_level(logging.WARNING, logger="conectores.sincronizador"):
        rodar_uma_vez(banco, tmp_path, Mapeamento(), FUSO_PADRAO)
    assert "formato brasileiro" in caplog.text
