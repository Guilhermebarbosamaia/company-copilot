"""Listas cortadas pelo limite: totais vêm do SQL e a resposta diz que foi cortada."""

from decimal import Decimal

import psycopg
import pytest

from agente.banco import conectar_leitura
from agente.ferramentas import definicoes, executar
from agente.ferramentas.vendas import estoque_baixo, faturamento, top_produtos, vendas_canceladas

NOV = ("2026-11-01", "2026-11-30")


@pytest.fixture
def montar(banco):
    """Grava dados como dono do banco e devolve a conexão só leitura do agente."""
    conexoes = []

    def _montar(*comandos):
        with psycopg.connect(banco, autocommit=True) as dono:
            for comando in comandos:
                dono.execute(comando)
        contexto = conectar_leitura(banco)
        conexoes.append(contexto)
        return contexto.__enter__()

    yield _montar
    for contexto in conexoes:
        contexto.__exit__(None, None, None)


def produtos(n, quantidade=0):
    return (
        f"INSERT INTO produtos (codigo, nome) SELECT 'X' || lpad(n::text, 3, '0'), 'Produto ' || n FROM generate_series(1, {n}) n",
        f"INSERT INTO estoque (produto_id, quantidade_atual, estoque_minimo) SELECT id, {quantidade}, 5 FROM produtos",
    )


CANCELADAS = """INSERT INTO vendas (numero, data_hora, valor_total, status, canal)
    SELECT n::text, timestamptz '2026-11-01 12:00-03' + (n % 30) * interval '1 day', 10, 'cancelada', 'canal ' || n % 60
    FROM generate_series(1, 300) n"""


# estoque_baixo -------------------------------------------------------------------------

def test_estoque_baixo_conta_todos_os_produtos(montar):
    r = estoque_baixo(montar(*produtos(200)))
    assert (r.total, r.truncado, len(r.dados)) == (200, True, 50)
    assert r.resumo == {"produtos_abaixo_do_minimo": 200, "zerados": 200}
    assert "Mostrando 50 de 200 produtos." in r.avisos
    saida = r.para_json()
    assert saida["total"] == 200 and saida["truncado"] is True


def test_estoque_baixo_sem_corte(montar):
    r = estoque_baixo(montar(*produtos(10, quantidade=2)))
    assert (r.total, r.truncado, len(r.dados)) == (10, False, 10)
    assert r.resumo == {"produtos_abaixo_do_minimo": 10, "zerados": 0}
    assert not any("Mostrando" in a for a in r.avisos)


def test_estoque_baixo_no_limite_exato_nao_e_corte(montar):
    r = estoque_baixo(montar(*produtos(50)))
    assert (r.total, r.truncado, len(r.dados)) == (50, False, 50)


# vendas_canceladas ----------------------------------------------------------------------

def test_grafico_de_cancelamentos_por_dia_soma_todos(montar):
    r = vendas_canceladas(montar(CANCELADAS), *NOV)
    pontos = r.grafico["dados"]
    assert sum(p["canceladas"] for p in pontos) == 300
    assert len(pontos) == 30 and [p["rotulo"] for p in pontos] == sorted(p["rotulo"] for p in pontos)
    assert (r.total, r.truncado, len(r.dados)) == (300, True, 50)
    assert "Mostrando os 50 cancelamentos mais recentes de 300." in r.avisos


def test_cancelamento_perto_da_meia_noite_fica_no_dia_do_cliente(montar):
    conn = montar("""INSERT INTO vendas (numero, data_hora, valor_total, status)
                     VALUES ('1', '2026-11-05 23:30-03', 10, 'cancelada')""")
    [ponto] = vendas_canceladas(conn, *NOV).grafico["dados"]
    assert str(ponto["rotulo"]) == "2026-11-05"


def test_grupos_de_cancelamentos_cortados_informam_o_total(montar):
    conn = montar(CANCELADAS)
    r = vendas_canceladas(conn, *NOV, agrupar_por="canal")
    assert len(r.resumo["grupos"]) == 50
    assert (r.resumo["total_grupos"], r.resumo["grupos_truncados"]) == (60, True)
    assert "Mostrando 50 de 60 grupos (canal)." in r.avisos
    assert set(r.resumo["grupos"][0]) == {"grupo", "canceladas", "valor_cancelado"}
    completo = vendas_canceladas(conn, *NOV, agrupar_por="canal", limite=100)
    assert (completo.resumo["total_grupos"], completo.resumo["grupos_truncados"]) == (60, False)


def test_grupos_por_produto_cortados(montar):
    conn = montar(*produtos(3), CANCELADAS, """INSERT INTO itens_venda (venda_id, produto_id, quantidade, preco_unitario)
        SELECT v.id, p.id, 1, 1 FROM vendas v CROSS JOIN produtos p WHERE v.numero = '1'""")
    r = vendas_canceladas(conn, *NOV, agrupar_por="produto", limite=2)
    assert len(r.resumo["grupos"]) == 2 and r.resumo["total_grupos"] == 3 and r.resumo["grupos_truncados"]


# top_produtos ---------------------------------------------------------------------------

UMA_VENDA = ("INSERT INTO vendas (numero, data_hora, valor_total) VALUES ('V', '2026-11-02 12:00-03', 10)",
             """INSERT INTO itens_venda (venda_id, produto_id, quantidade, preco_unitario)
                SELECT v.id, p.id, 1, 5 FROM vendas v, produtos p WHERE p.codigo IN ('X100', 'X200')""")


def test_menos_vendidos_nao_diz_que_o_periodo_foi_vazio(montar):
    r = top_produtos(montar(*produtos(200), *UMA_VENDA), *NOV, ordem="menores")
    assert not any("Nenhuma venda no período" in a for a in r.avisos)
    assert any(a.startswith("198 produtos ativos sem nenhuma venda no período") for a in r.avisos)
    assert (r.total, r.truncado, len(r.dados)) == (200, True, 10)
    assert r.resumo["produtos"] == 200
    assert set(r.dados[0]) == {"codigo", "nome", "quantidade", "faturamento", "vendas", "posicao"}


def test_mais_vendidos_informa_quantos_produtos_venderam(montar):
    conn = montar(*produtos(200), *UMA_VENDA)
    r = top_produtos(conn, *NOV, limite=1)
    assert (r.total, r.truncado, len(r.dados)) == (2, True, 1)
    assert top_produtos(conn, *NOV).truncado is False


# consultar_sql --------------------------------------------------------------------------

@pytest.mark.parametrize("n, total, truncado, linhas", [(200, 200, False, 200), (201, 201, True, 200), (500, 500, True, 200)])
def test_consulta_livre_so_avisa_corte_quando_corta(montar, n, total, truncado, linhas):
    r = executar(montar(*produtos(n)), "consultar_sql", {"consulta": "SELECT codigo FROM produtos", "motivo": "x"})
    assert (r.total, r.truncado, len(r.dados)) == (total, truncado, linhas)
    assert r.resumo["linhas"] == linhas
    assert any(f"Mostrando 200 de {total} linhas." == a for a in r.avisos) is truncado


# Contrato com o Claude ------------------------------------------------------------------

def test_faturamento_nao_corta_e_nao_traz_os_campos(montar):
    r = faturamento(montar(), *NOV)
    assert r.resumo["faturamento"] == Decimal(0)
    assert "truncado" not in r.para_json() and "total" not in r.para_json()


@pytest.mark.parametrize("nome", ["estoque_baixo", "vendas_canceladas", "top_produtos", "consultar_sql"])
def test_descricao_explica_total_e_truncado(nome):
    descricao = {d["name"]: d["description"] for d in definicoes()}[nome]
    assert "truncado" in descricao and "total" in descricao
