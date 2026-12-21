"""O mesmo produto em duas linhas da mesma venda vira um item só, com quantidades e valores somados."""

from decimal import Decimal

import pytest

from conectores.planilha import importar
from conectores.sincronizador import sincronizar

CABECALHO = "venda;produto;quantidade;preco_unitario;desconto;acrescimo;lote\n"
VALOR = "i.quantidade * i.preco_unitario - i.desconto + i.acrescimo"


@pytest.fixture
def pasta(tmp_path):
    (tmp_path / "produtos.csv").write_text("codigo;nome\nA;Arroz\nB;Feijão\n", encoding="utf-8")
    (tmp_path / "vendas.csv").write_text(
        "numero;data_hora;valor_total\n1;01/12/2026 10:00;50,00\n2;01/12/2026 11:00;20,00\n", encoding="utf-8")
    return tmp_path


def gravar_itens(pasta, *linhas, nome="itens_venda"):
    completas = [linha + ";" * (6 - linha.count(";")) for linha in linhas]
    (pasta / f"{nome}.csv").write_text(CABECALHO + "\n".join(completas) + "\n", encoding="utf-8")


def itens(leitura):
    """[(venda, produto, quantidade, valor)] gravados."""
    return leitura.execute(
        f"""SELECT v.numero, p.codigo, i.quantidade, round({VALOR}, 6) FROM itens_venda i
            JOIN vendas v ON v.id = i.venda_id JOIN produtos p ON p.id = i.produto_id ORDER BY 1, 2"""
    ).fetchall()


def test_linhas_repetidas_somam_quantidade_e_valor(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;2;10,00", "1;A;3;10,00")
    relatorio = importar(conector, pasta)

    assert itens(leitura) == [("1", "A", 5, 50)]
    assert leitura.execute("SELECT preco_unitario FROM itens_venda").fetchone()[0] == 10
    resultado = relatorio.da_entidade("itens_venda")
    assert (resultado.inseridas, resultado.atualizadas, resultado.somadas) == (1, 0, 1)
    assert "1 linha repetida somada" in relatorio.texto()


def test_produtos_diferentes_nao_mudam(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;2;10,00", "1;B;1;30,00", "2;A;2;10,00")
    relatorio = importar(conector, pasta)

    assert itens(leitura) == [("1", "A", 2, 20), ("1", "B", 1, 30), ("2", "A", 2, 20)]
    assert relatorio.da_entidade("itens_venda").somadas == 0
    assert "somada" not in relatorio.texto()


def test_reimportar_nao_soma_de_novo(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;2;10,00", "1;A;3;10,00")
    sincronizar(conector, pasta)
    sincronizar(conector, pasta, forcar=True)
    importar(conector, pasta)

    assert itens(leitura) == [("1", "A", 5, 50)]


def test_total_do_dia_bate_com_a_soma_das_linhas(conector, leitura, pasta):
    # linhas repetidas separadas, com preços, descontos e acréscimos diferentes
    gravar_itens(pasta, "1;A;2;10,00;1,00;", "1;B;1;7,50", "1;A;1;9,99;;0,50", "2;A;0,333;11,37", "2;A;0,667;12,01;0,10;")
    esperado = (Decimal("20.00") - 1) + Decimal("7.50") + (Decimal("9.99") + Decimal("0.50")) \
        + Decimal("0.333") * Decimal("11.37") + (Decimal("0.667") * Decimal("12.01") - Decimal("0.10"))
    for _ in range(2):  # antes e depois de sincronizar de novo
        sincronizar(conector, pasta, forcar=True)
        total, faturamento = leitura.execute(
            f"""SELECT (SELECT round(sum({VALOR}), 6) FROM itens_venda i), sum(valor_total)
                FROM vendas WHERE data_hora::date = '2026-12-01'""").fetchone()
        assert total == esperado
        assert faturamento == 70
    desconto, acrescimo = leitura.execute(
        "SELECT i.desconto, i.acrescimo FROM itens_venda i JOIN produtos p ON p.id = i.produto_id "
        "JOIN vendas v ON v.id = i.venda_id WHERE v.numero = '1' AND p.codigo = 'A'").fetchone()
    assert (desconto, acrescimo) == (Decimal("1.00"), Decimal("0.50"))


def test_preco_medio_nao_perde_centavos_em_quantidade_grande(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;10000;0,01", "1;A;20000;0,02")
    importar(conector, pasta)
    assert itens(leitura) == [("1", "A", 30000, 500)]


def test_linha_invalida_e_rejeitada_e_as_outras_somam(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;2;10,00", "1;A;abc;10,00", "1;A;3;10,00")
    relatorio = importar(conector, pasta)
    assert [r.linha for r in relatorio.rejeicoes] == [3]
    assert itens(leitura) == [("1", "A", 5, 50)]


def test_devolucao_na_mesma_venda(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;3;10,00", "1;A;-1;10,00", "2;B;2;10,00", "2;B;-2;10,00")
    assert importar(conector, pasta).rejeicoes == []
    assert itens(leitura) == [("1", "A", 2, 20), ("2", "B", 0, 0)]


def test_quantidade_zerada_com_valor_e_rejeitada_com_motivo(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;2;10,00", "1;B;1;5,00", "1;A;-2;8,00")
    relatorio = importar(conector, pasta)

    assert [r.linha for r in relatorio.rejeicoes] == [2, 4]
    assert all("quantidades se anulam" in r.motivo for r in relatorio.rejeicoes)
    assert itens(leitura) == [("1", "B", 1, 5)]


def test_erro_do_banco_no_item_somado_rejeita_todas_as_linhas(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;99999999999;1", "1;A;1;1", "1;B;1;5,00")
    relatorio = importar(conector, pasta)
    assert [r.linha for r in relatorio.rejeicoes] == [2, 3]
    assert all("recusada pelo banco" in r.motivo for r in relatorio.rejeicoes)
    assert itens(leitura) == [("1", "B", 1, 5)]


def test_extras_diferentes_ficam_juntos(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;2;10,00;;;L1", "1;A;3;10,00;;;L2", "1;A;1;10,00;;;L1", "1;A;1;10,00")
    importar(conector, pasta)
    importar(conector, pasta)
    assert leitura.execute("SELECT extras FROM itens_venda").fetchone()[0] == {"lote": "L1; L2"}


def test_mesmo_item_em_dois_arquivos_vale_o_ultimo_e_avisa(conector, leitura, pasta):
    gravar_itens(pasta, "1;A;2;10,00", nome="itens_dezembro")
    gravar_itens(pasta, "1;A;2;10,00", "1;B;1;5,00", nome="itens_ultimos_30_dias")
    mapeamento = {"arquivos": {"itens_dezembro": "itens_venda", "itens_ultimos_30_dias": "itens_venda"}}
    relatorio = importar(conector, pasta, mapeamento)

    assert itens(leitura) == [("1", "A", 2, 20), ("1", "B", 1, 5)]
    [aviso] = relatorio.avisos
    assert aviso.startswith("itens_ultimos_30_dias.csv: 1 item já veio de itens_dezembro.csv")
    assert "valeu este arquivo" in aviso


def test_regra_documentada_no_banco(leitura):
    comentario = leitura.execute(
        "SELECT obj_description(oid, 'pg_constraint') FROM pg_constraint WHERE conname = 'itens_venda_venda_produto_unico'"
    ).fetchone()[0]
    assert "somadas" in comentario
