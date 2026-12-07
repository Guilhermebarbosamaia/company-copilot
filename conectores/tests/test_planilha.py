"""Critérios de pronto da tarefa 2: conector de planilha."""

import shutil
from datetime import date
from decimal import Decimal

import pytest

from conectores.planilha import importar
from conectores.planilha.__main__ import main
from conectores.planilha.conversao import para_data, para_decimal, para_status
from conectores.planilha.importador import Mapeamento

TABELAS = ["vendedores", "clientes", "produtos", "vendas", "itens_venda", "estoque"]
# Linhas válidas nas fixtures (ver fixtures/planilha_exemplo/LEIAME.md).
ESPERADO = {"vendedores": 2, "clientes": 3, "produtos": 4, "vendas": 3, "itens_venda": 4, "estoque": 3}


def contagens(conn) -> dict[str, int]:
    return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABELAS}


def um(conn, consulta, *params):
    return conn.execute(consulta, params).fetchone()


# 1. Importar CSV e XLSX popula as 6 tabelas ------------------------------------------

def test_importa_fixtures_csv_e_xlsx(conector, leitura, exemplo):
    relatorio = importar(conector, exemplo)

    assert contagens(leitura) == ESPERADO
    assert relatorio.inseridas == sum(ESPERADO.values())
    assert {a.arquivo for a in relatorio.arquivos} >= {"produtos.xlsx", "vendas.csv"}

    nome, preco, custo, ativo = um(
        leitura, "SELECT nome, preco_venda, custo, ativo FROM produtos WHERE codigo = 'P001'"
    )
    assert (nome, preco, custo, ativo) == ("Camiseta Básica P", Decimal("49.90"), Decimal("22.00"), True)
    assert um(leitura, "SELECT ativo FROM produtos WHERE codigo = 'P004'")[0] is False
    # preço digitado como número no Excel
    assert um(leitura, "SELECT preco_venda FROM produtos WHERE codigo = 'P003'")[0] == Decimal("129.90")


def test_relacoes_por_codigo_viram_ids(conector, leitura, exemplo):
    importar(conector, exemplo)
    cliente, vendedor, status, desconto = um(
        leitura,
        "SELECT c.codigo, vd.codigo, v.status, v.desconto FROM vendas v "
        "JOIN clientes c ON c.id = v.cliente_id JOIN vendedores vd ON vd.id = v.vendedor_id "
        "WHERE v.numero = '1003'",
    )
    assert (cliente, vendedor, status, desconto) == ("C003", "V01", "pendente", Decimal("10.00"))
    # "concluída" com acento é aceito
    assert um(leitura, "SELECT status FROM vendas WHERE numero = '1002'")[0] == "concluida"

    itens = leitura.execute(
        "SELECT p.codigo, i.quantidade FROM itens_venda i JOIN vendas v ON v.id = i.venda_id "
        "JOIN produtos p ON p.id = i.produto_id WHERE v.numero = '1001' ORDER BY p.codigo"
    ).fetchall()
    assert itens == [("P001", Decimal("1.000")), ("P002", Decimal("1.000"))]
    assert um(
        leitura,
        "SELECT e.quantidade_atual FROM estoque e JOIN produtos p ON p.id = e.produto_id WHERE p.codigo = 'P002'",
    )[0] == Decimal("3.000")


# 2. Reimportar não duplica ----------------------------------------------------------

def test_reimportar_nao_duplica(conector, leitura, exemplo):
    importar(conector, exemplo)
    segundo = importar(conector, exemplo)

    assert contagens(leitura) == ESPERADO
    assert segundo.inseridas == 0
    assert segundo.atualizadas == sum(ESPERADO.values())


# 3. Mudar o preço e reimportar atualiza ----------------------------------------------

def test_reimportar_com_preco_novo_atualiza(conector, leitura, exemplo, tmp_path):
    importar(conector, exemplo)
    (tmp_path / "produtos.csv").write_text(
        "codigo;nome;preco_venda\nP001;Camiseta Básica P;59,90\n", encoding="utf-8"
    )
    relatorio = importar(conector, tmp_path)

    assert relatorio.atualizadas == 1 and relatorio.inseridas == 0
    preco, custo, extras = um(leitura, "SELECT preco_venda, custo, extras FROM produtos WHERE codigo = 'P001'")
    assert preco == Decimal("59.90")
    # colunas que não vieram na planilha nova continuam como estavam
    assert custo == Decimal("22.00")
    assert extras == {"lote": "L-10"}


# 4. Coluna desconhecida vai para extras ----------------------------------------------

def test_coluna_desconhecida_vai_para_extras(conector, leitura, exemplo):
    importar(conector, exemplo)
    assert um(leitura, "SELECT extras FROM produtos WHERE codigo = 'P003'")[0] == {"lote": "L-12"}
    assert um(leitura, "SELECT extras FROM clientes WHERE codigo = 'C001'")[0] == {}


# 5. Linhas com erro vão para o relatório; as válidas entram ---------------------------

def test_linhas_com_erro_aparecem_no_relatorio(conector, leitura, exemplo):
    relatorio = importar(conector, exemplo)

    rejeitadas = {(r.arquivo, r.linha): r.motivo for r in relatorio.rejeicoes}
    assert set(rejeitadas) == {
        ("produtos.xlsx", 6),
        ("vendas.csv", 5),
        ("vendas.csv", 6),
        ("itens_venda.xlsx", 6),
        ("itens_venda.xlsx", 7),
        ("estoque.csv", 5),
    }
    assert "nome" in rejeitadas[("produtos.xlsx", 6)]
    assert "data inválida" in rejeitadas[("vendas.csv", 5)]
    assert "cliente 'C999' não encontrado" in rejeitadas[("vendas.csv", 6)]
    assert "produto 'P999' não encontrado" in rejeitadas[("itens_venda.xlsx", 6)]
    assert "venda '1004' não encontrada" in rejeitadas[("itens_venda.xlsx", 7)]
    assert "número inválido" in rejeitadas[("estoque.csv", 5)]

    # as válidas do mesmo arquivo entraram
    assert contagens(leitura)["vendas"] == 3
    texto = relatorio.texto()
    assert "vendas.csv (vendas): 3 inseridas, 0 atualizadas, 2 rejeitadas" in texto
    assert "linha 6: cliente 'C999' não encontrado" in texto


def test_arquivo_sem_coluna_obrigatoria_e_rejeitado_inteiro(conector, leitura, tmp_path):
    (tmp_path / "clientes.csv").write_text("codigo;cidade\nC001;Palmas\n", encoding="utf-8")
    relatorio = importar(conector, tmp_path)
    assert "colunas obrigatórias ausentes: nome" in relatorio.rejeicoes[0].motivo
    assert contagens(leitura)["clientes"] == 0


def test_erro_do_banco_rejeita_so_a_linha(conector, leitura, tmp_path):
    # quantidade gigante estoura numeric(14,3): o banco recusa só essa linha
    (tmp_path / "produtos.csv").write_text("codigo;nome\nP1;A\n", encoding="utf-8")
    (tmp_path / "estoque.csv").write_text(
        "produto;quantidade_atual\nP1;99999999999999999\nP1;5\n", encoding="utf-8"
    )
    relatorio = importar(conector, tmp_path)
    assert relatorio.da_entidade("estoque").rejeicoes[0].linha == 2
    assert "recusada pelo banco" in relatorio.da_entidade("estoque").rejeicoes[0].motivo
    assert um(leitura, "SELECT quantidade_atual FROM estoque")[0] == Decimal("5.000")


def test_arquivos_desconhecidos_geram_aviso(conector, tmp_path):
    (tmp_path / "notas_fiscais.csv").write_text("a;b\n1;2\n", encoding="utf-8")
    (tmp_path / "antigo.xls").write_bytes(b"")
    relatorio = importar(conector, tmp_path)
    assert relatorio.arquivos == []
    assert any("notas_fiscais.csv" in a for a in relatorio.avisos)
    assert any(".xls não é suportado" in a for a in relatorio.avisos)


# 6. Formato brasileiro --------------------------------------------------------------

@pytest.mark.parametrize(
    "texto, esperado",
    [("49,90", "49.90"), ("1.234,56", "1234.56"), ("R$ 10,00", "10.00"), ("129.9", "129.9"), ("10", "10")],
)
def test_decimal_brasileiro(texto, esperado):
    assert para_decimal(texto) == Decimal(esperado)


@pytest.mark.parametrize("texto", ["abc", "1,2,3", "NaN"])
def test_decimal_invalido(texto):
    with pytest.raises(ValueError):
        para_decimal(texto)


def test_data_brasileira():
    assert para_data("31/12/2026").date() == date(2026, 12, 31)
    d = para_data("01/12/2026 10:15")
    assert (d.day, d.month, d.hour, d.minute) == (1, 12, 10, 15)
    assert para_data("2026-12-31 00:00:00").date() == date(2026, 12, 31)  # célula de data do Excel
    with pytest.raises(ValueError):
        para_data("32/12/2026")


def test_status_com_acento():
    assert para_status("Concluída") == "concluida"
    with pytest.raises(ValueError):
        para_status("perdida")


def test_data_da_planilha_fica_no_fuso_do_cliente(conector, leitura, exemplo):
    importar(conector, exemplo)
    leitura.execute("SET TIME ZONE 'America/Sao_Paulo'")
    hora = um(leitura, "SELECT to_char(data_hora, 'DD/MM/YYYY HH24:MI') FROM vendas WHERE numero = '1001'")[0]
    assert hora == "01/12/2026 10:15"


# Mapeamento por cliente e linha de comando --------------------------------------------

def test_mapeamento_do_cliente(conector, leitura, tmp_path):
    (tmp_path / "Cadastro de Produtos.csv").write_text(
        "Cód.;Descrição;Preço de Venda;Cor\nX1;Garrafa;25,00;azul\n", encoding="utf-8"
    )
    mapeamento = {
        "arquivos": {"Cadastro de Produtos": "produtos"},
        "colunas": {"produtos": {"Cód.": "codigo", "Descrição": "nome", "Preço de Venda": "preco_venda"}},
    }
    relatorio = importar(conector, tmp_path, mapeamento)
    assert relatorio.inseridas == 1
    assert um(leitura, "SELECT nome, preco_venda, extras FROM produtos WHERE codigo = 'X1'") == (
        "Garrafa", Decimal("25.00"), {"Cor": "azul"},
    )


def test_mapeamento_invalido_e_recusado():
    with pytest.raises(ValueError, match="não tem o campo"):
        Mapeamento({"colunas": {"produtos": {"X": "inexistente"}}})
    with pytest.raises(ValueError, match="desconhecido"):
        Mapeamento({"arquivos": {"x": "notas"}})


def test_linha_de_comando(banco, leitura, exemplo, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("DATABASE_URL", banco)
    pasta = tmp_path / "cliente"
    shutil.copytree(exemplo, pasta)
    assert main([str(pasta)]) == 0
    saida = capsys.readouterr().out
    assert "Total: 19 inseridas, 0 atualizadas, 6 rejeitadas" in saida
    assert contagens(leitura) == ESPERADO
