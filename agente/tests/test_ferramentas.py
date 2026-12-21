"""Critérios de pronto da tarefa 3: ferramentas do agente."""

import json
from decimal import Decimal

import psycopg
import pytest

from agente.banco import conectar_leitura
from agente.ferramentas import definicoes, executar
from agente.ferramentas.base import Periodo
from agente.ferramentas.vendas import estoque_baixo, faturamento, top_produtos, vendas_canceladas

DEZ = ("2026-12-01", "2026-12-31")
FEV_VAZIO = ("2027-02-01", "2027-02-28")


def codigos(resultado):
    return [d["codigo"] for d in resultado.dados]


# Toda resposta tem fonte e gráfico ------------------------------------------------------

@pytest.mark.parametrize(
    "nome, args",
    [
        ("top_produtos", {"inicio": DEZ[0], "fim": DEZ[1]}),
        ("faturamento", {"inicio": DEZ[0], "fim": DEZ[1]}),
        ("estoque_baixo", {}),
        ("vendas_canceladas", {"inicio": DEZ[0], "fim": DEZ[1]}),
    ],
)
def test_toda_resposta_traz_fonte_grafico_e_vira_json(agente, nome, args):
    resultado = executar(agente, nome, args)
    assert resultado.fonte["tabelas"] and resultado.fonte["periodo"] and resultado.fonte["filtros"]
    assert resultado.grafico["tipo"] in ("barras", "linha")
    assert resultado.grafico["dados"]
    json.dumps(resultado.para_json())  # serializável para mandar ao Claude e ao painel


# top_produtos -------------------------------------------------------------------------

def test_top_produtos_por_quantidade(agente):
    r = top_produtos(agente, *DEZ)
    assert codigos(r) == ["P1", "P2", "P3"]  # P1: 2 + 1; empate P2/P3 resolvido pelo código
    assert r.dados[0]["quantidade"] == Decimal("3")
    assert r.dados[0]["posicao"] == 1


def test_top_produtos_por_faturamento(agente):
    r = top_produtos(agente, *DEZ, por="faturamento")
    assert codigos(r) == ["P3", "P1", "P2"]
    assert [d["faturamento"] for d in r.dados] == [Decimal("150"), Decimal("130"), Decimal("20")]


def test_top_produtos_ignora_canceladas_e_pendentes_por_padrao(agente):
    # P1 também está nas canceladas 1003 e 1005 e P2 na pendente 1004
    r = top_produtos(agente, *DEZ)
    assert r.dados[0]["quantidade"] == Decimal("3")
    com_pendentes = top_produtos(agente, *DEZ, incluir_pendentes=True)
    assert codigos(com_pendentes)[0] == "P2"  # 1 + 4 da pendente


def test_top_produtos_respeita_limite_e_bordas_do_periodo(agente):
    assert codigos(top_produtos(agente, *DEZ, limite=1)) == ["P1"]
    # venda de 31/12 23:59 entra; a de 01/01 00:00 não
    r = top_produtos(agente, "2026-12-31", "2026-12-31")
    assert codigos(r) == ["P1"]


def test_top_produtos_menores_inclui_ativos_sem_venda(agente):
    r = top_produtos(agente, *DEZ, ordem="menores")
    # P5 (Cinto) e P6 (Bermuda) não venderam; P4 (Meia) é inativa e fica de fora
    assert codigos(r) == ["P5", "P6", "P2", "P3", "P1"]
    assert [d["quantidade"] for d in r.dados] == [0, 0, 1, 1, 3]
    assert any("Cinto, Bermuda" in a for a in r.avisos)
    assert r.resumo["ordem"] == "menores" and r.grafico["tipo"] == "barras"


def test_top_produtos_menores_por_faturamento_e_limite(agente):
    r = top_produtos(agente, *DEZ, ordem="menores", por="faturamento", limite=3)
    assert codigos(r) == ["P5", "P6", "P2"]


def test_top_produtos_menores_sem_vendas_no_periodo(agente):
    r = top_produtos(agente, *FEV_VAZIO, ordem="menores")
    assert all(d["vendas"] == 0 for d in r.dados)
    assert r.grafico is None and any("Nenhuma venda" in a for a in r.avisos)


def test_top_produtos_ordem_invalida(agente):
    with pytest.raises(ValueError, match="ordem"):
        top_produtos(agente, *DEZ, ordem="piores")


# faturamento --------------------------------------------------------------------------

def test_faturamento_e_comparacao_com_periodo_anterior(agente):
    r = faturamento(agente, *DEZ)
    assert r.resumo["faturamento"] == Decimal("300")
    assert r.resumo["vendas"] == 3
    assert r.resumo["ticket_medio"] == Decimal("100.00")
    # mês inteiro: compara com novembro inteiro (só a venda 0901, de 200)
    assert r.resumo["periodo_anterior"] == "01/11/2026 a 30/11/2026"
    assert r.resumo["faturamento_anterior"] == Decimal("200")
    assert r.resumo["variacao_percentual"] == Decimal("50.0")


def test_faturamento_dia_a_dia(agente):
    r = faturamento(agente, *DEZ, comparar=False)
    assert len(r.dados) == 31
    por_dia = {str(d["dia"]): d["faturamento"] for d in r.dados}
    assert por_dia["2026-12-02"] == Decimal("150")  # a cancelada do mesmo dia não soma
    assert por_dia["2026-12-31"] == Decimal("50")
    assert por_dia["2026-12-04"] == 0
    assert "periodo_anterior" not in r.resumo


def test_faturamento_com_pendentes(agente):
    assert faturamento(agente, *DEZ, incluir_pendentes=True).resumo["faturamento"] == Decimal("380")


def test_periodo_sem_vendas_avisa_em_vez_de_zero_enganoso(agente):
    r = faturamento(agente, *FEV_VAZIO)
    assert r.resumo["vendas"] == 0
    assert any("Nenhuma venda" in a for a in r.avisos)
    assert r.grafico is None
    # fevereiro inteiro é comparado com janeiro inteiro, que tem a venda 2001 (R$ 999)
    assert r.resumo["periodo_anterior"] == "01/01/2027 a 31/01/2027"
    assert r.resumo["variacao_percentual"] == Decimal("-100.0")


def test_sem_vendas_nos_dois_periodos_nao_calcula_variacao(agente):
    r = faturamento(agente, "2027-03-01", "2027-03-10")  # anterior: 01/02 a 10/02, também vazio
    assert r.resumo["variacao_percentual"] is None
    assert any("não dá para calcular a variação" in a for a in r.avisos)

    t = top_produtos(agente, *FEV_VAZIO)
    assert t.dados == [] and any("Nenhuma venda" in a for a in t.avisos)


# estoque_baixo -----------------------------------------------------------------------

def test_estoque_baixo(agente):
    r = estoque_baixo(agente)
    # zerado primeiro; depois maior falta; P6 (5 de 5) entra; P3 ok; P4 inativo; P5 sem mínimo
    assert codigos(r) == ["P1", "P2", "P6"]
    assert r.resumo == {"produtos_abaixo_do_minimo": 3, "zerados": 1}
    assert any("1 produto(s) ativo(s) sem estoque mínimo" in a for a in r.avisos)
    assert r.grafico["series"] == ["quantidade_atual", "estoque_minimo"]


# vendas_canceladas -------------------------------------------------------------------

def test_vendas_canceladas_lista_e_totais(agente):
    r = vendas_canceladas(agente, *DEZ)
    assert [d["numero"] for d in r.dados] == ["1005", "1003"]  # mais recente primeiro
    assert r.resumo["canceladas"] == 2
    assert r.resumo["valor_cancelado"] == Decimal("100")
    assert r.resumo["vendas_no_periodo"] == 6
    assert r.resumo["taxa_cancelamento_percentual"] == Decimal("33.3")
    assert r.grafico["tipo"] == "linha"


def test_vendas_canceladas_traz_motivo_de_extras(agente):
    motivos = {d["numero"]: d["motivo"] for d in vendas_canceladas(agente, *DEZ).dados}
    assert motivos == {"1003": "desistência", "1005": None}


@pytest.mark.parametrize(
    "agrupar_por, esperado",
    [
        ("vendedor", [("Bruno", 1, Decimal("60")), ("Ana", 1, Decimal("40"))]),
        ("cliente", [("Mercado", 2, Decimal("100"))]),
        ("canal", [("loja", 2, Decimal("100"))]),
        ("produto", [("Camiseta", 2, Decimal("100"))]),
    ],
)
def test_vendas_canceladas_agrupadas(agente, agrupar_por, esperado):
    r = vendas_canceladas(agente, *DEZ, agrupar_por=agrupar_por)
    assert [(g["grupo"], g["canceladas"], g["valor_cancelado"]) for g in r.resumo["grupos"]] == esperado
    assert r.grafico["tipo"] == "barras" and r.grafico["eixos"]["x"] == agrupar_por


def test_periodo_sem_cancelamentos_avisa(agente):
    r = vendas_canceladas(agente, *FEV_VAZIO)
    assert r.dados == [] and r.resumo["canceladas"] == 0
    assert any("Nenhuma venda cancelada" in a for a in r.avisos)


# Segurança e contrato com o Claude -----------------------------------------------------

@pytest.mark.parametrize("comando", ["DELETE FROM vendas", "INSERT INTO clientes (codigo, nome) VALUES ('X', 'X')"])
def test_conexao_do_agente_nao_escreve(agente, comando):
    with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.ReadOnlySqlTransaction)):
        agente.execute(comando)


def test_definicoes_no_formato_da_api_do_claude():
    defs = {d["name"]: d for d in definicoes()}
    assert set(defs) == {"top_produtos", "faturamento", "estoque_baixo", "vendas_canceladas", "consultar_sql"}
    for d in defs.values():
        assert d["description"] and d["input_schema"]["type"] == "object"
    assert defs["vendas_canceladas"]["input_schema"]["required"] == ["inicio", "fim"]


def test_executar_valida_argumentos(agente):
    with pytest.raises(ValueError, match="desconhecida"):
        executar(agente, "apagar_tudo", {})
    with pytest.raises(ValueError, match="argumentos desconhecidos"):
        executar(agente, "estoque_baixo", {"sql": "DROP"})
    with pytest.raises(ValueError, match="faltam argumentos"):
        executar(agente, "faturamento", {"inicio": "2026-12-01"})
    with pytest.raises(ValueError, match="agrupar_por"):
        executar(agente, "vendas_canceladas", {"inicio": DEZ[0], "fim": DEZ[1], "agrupar_por": "cor"})


@pytest.mark.parametrize(
    "inicio, fim, anterior",
    [
        ("2026-12-01", "2026-12-31", ("2026-11-01", "2026-11-30")),  # mês inteiro → mês anterior inteiro
        ("2026-03-01", "2026-03-31", ("2026-02-01", "2026-02-28")),  # 31 dias → fevereiro de 28
        ("2024-03-01", "2024-03-31", ("2024-02-01", "2024-02-29")),  # ano bissexto
        ("2027-01-01", "2027-01-31", ("2026-12-01", "2026-12-31")),  # vira o ano
        ("2027-02-01", "2027-02-28", ("2027-01-01", "2027-01-31")),  # 28 dias → janeiro de 31
        ("2026-01-01", "2026-03-31", ("2025-10-01", "2025-12-31")),  # trimestre → trimestre anterior
        ("2026-12-01", "2026-12-10", ("2026-11-01", "2026-11-10")),  # começa no dia 1: mesmos dias do mês anterior
        ("2026-11-30", "2026-12-06", ("2026-11-23", "2026-11-29")),  # semana
        ("2026-12-02", "2026-12-02", ("2026-12-01", "2026-12-01")),  # um dia
    ],
)
def test_periodo_anterior(inicio, fim, anterior):
    assert Periodo.de(inicio, fim).anterior() == Periodo.de(*anterior)


# consultar_sql: gráfico inferido do resultado ------------------------------------------

POR_VENDEDOR = """SELECT d.nome AS vendedor, sum(v.valor_total) AS faturamento, count(*) AS vendas
                  FROM vendas v JOIN vendedores d ON d.id = v.vendedor_id
                  WHERE v.status = 'concluida' AND v.data_hora >= '2026-12-01' AND v.data_hora < '2027-01-01'
                  GROUP BY d.nome ORDER BY d.nome"""


def test_consultar_sql_com_rotulo_e_numero_traz_grafico_de_barras(agente):
    r = executar(agente, "consultar_sql", {"consulta": POR_VENDEDOR, "motivo": "faturamento por vendedor"})
    g = r.para_json()["grafico"]
    assert g["tipo"] == "barras" and g["eixos"] == {"x": "vendedor", "y": "faturamento"}
    assert g["dados"] == [{"rotulo": "Ana", "faturamento": 150.0}, {"rotulo": "Bruno", "faturamento": 150.0}]


def test_consultar_sql_por_dia_traz_grafico_de_linha(agente):
    consulta = """SELECT v.data_hora::date AS dia, v.id AS venda_id, sum(v.valor_total) AS total FROM vendas v
                  WHERE v.status = 'concluida' GROUP BY 1, 2 ORDER BY 1"""
    g = executar(agente, "consultar_sql", {"consulta": consulta, "motivo": "por dia"}).grafico
    assert g["tipo"] == "linha" and g["eixos"] == {"x": "dia", "y": "total"}  # venda_id não vira valor


@pytest.mark.parametrize(
    "consulta",
    [
        "SELECT nome, preco_venda FROM produtos WHERE nome = 'Calça'",  # uma linha só
        "SELECT nome, categoria FROM produtos",  # nenhuma coluna numérica
        "SELECT id, preco_venda FROM produtos",  # nenhuma coluna de rótulo
        "SELECT nome FROM produtos WHERE false",  # vazio
    ],
)
def test_consultar_sql_sem_forma_de_grafico_nao_traz_grafico(agente, consulta):
    assert executar(agente, "consultar_sql", {"consulta": consulta, "motivo": "teste"}).grafico is None


def test_inferir_grafico_limita_pontos():
    from agente.ferramentas.sql_livre import MAX_PONTOS_GRAFICO, inferir_grafico

    linhas = [{"nome": f"p{i}", "qtd": i} for i in range(MAX_PONTOS_GRAFICO + 1)]
    assert inferir_grafico(linhas) is None
    assert inferir_grafico(linhas[:MAX_PONTOS_GRAFICO])["tipo"] == "barras"


def test_periodo():
    p = Periodo.de("2026-12-01", "31/12/2026")
    assert p.dias == 31 and p.meses_inteiros == 1
    assert Periodo.de("2026-12-01", "2026-12-30").meses_inteiros == 0
    with pytest.raises(ValueError):
        Periodo.de("2026-12-31", "2026-12-01")


# Integração com o conector --------------------------------------------------------------

def test_ferramentas_com_planilhas_de_exemplo(banco):
    from pathlib import Path

    from conectores.planilha import importar

    exemplo = Path(__file__).resolve().parents[2] / "fixtures" / "planilha_exemplo"
    with psycopg.connect(banco) as conn:
        conn.execute("SET ROLE copilot_conector")
        importar(conn, exemplo)
    with conectar_leitura(banco) as conn:
        top = top_produtos(conn, *DEZ)
        # 1003 é pendente: fica de fora. P002: 1 (venda 1001) + 2 (venda 1002)
        assert [(d["codigo"], d["quantidade"]) for d in top.dados] == [("P002", Decimal("3")), ("P001", Decimal("1"))]
        assert [d["codigo"] for d in estoque_baixo(conn).dados] == ["P003", "P002"]
