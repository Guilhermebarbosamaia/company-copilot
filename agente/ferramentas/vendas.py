"""Ferramentas de consulta do agente. Só leitura: recebem uma conexão de agente/banco.py.

Regra comum: vendas canceladas nunca entram em faturamento e rankings; pendentes entram
só com incluir_pendentes=True. vendas_canceladas é a única que olha para as canceladas.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from psycopg import sql
from psycopg.rows import dict_row

from agente.ferramentas.base import Periodo, Resultado, grafico, status_considerados, variacao_percentual

ZERO = Decimal("0")
# valor de um item = quantidade × preço − desconto + acréscimo
VALOR_ITEM = "(i.quantidade * i.preco_unitario - i.desconto + i.acrescimo)"


def _linhas(conn, consulta, params) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(consulta, params).fetchall()


def _filtro_status(incluir_pendentes: bool) -> str:
    return "status " + ("concluída ou pendente" if incluir_pendentes else "concluída") + " (canceladas excluídas)"


# top_produtos ---------------------------------------------------------------------------

def top_produtos(
    conn, inicio: date | str, fim: date | str, limite: int = 10, por: str = "quantidade",
    incluir_pendentes: bool = False, ordem: str = "maiores",
) -> Resultado:
    if por not in ("quantidade", "faturamento"):
        raise ValueError("por deve ser 'quantidade' ou 'faturamento'")
    if ordem not in ("maiores", "menores"):
        raise ValueError("ordem deve ser 'maiores' ou 'menores'")
    limite = max(1, min(int(limite), 100))
    periodo = Periodo.de(inicio, fim)
    vendidos = f"""SELECT i.produto_id, SUM(i.quantidade) AS quantidade, SUM({VALOR_ITEM}) AS faturamento,
                          COUNT(DISTINCT v.id) AS vendas
                   FROM itens_venda i JOIN vendas v ON v.id = i.venda_id
                   WHERE v.status = ANY(%s) AND v.data_hora >= %s AND v.data_hora < %s
                   GROUP BY i.produto_id"""
    if ordem == "maiores":
        # só produtos que venderam no período (ativos ou não)
        modelo = f"""SELECT p.codigo, p.nome, s.quantidade, s.faturamento, s.vendas
                     FROM ({vendidos}) s JOIN produtos p ON p.id = s.produto_id
                     ORDER BY {{criterio}} DESC, p.codigo LIMIT %s"""
    else:
        # todos os produtos ativos, inclusive os que não venderam nada no período
        modelo = f"""SELECT p.codigo, p.nome, COALESCE(s.quantidade, 0) AS quantidade,
                            COALESCE(s.faturamento, 0) AS faturamento, COALESCE(s.vendas, 0) AS vendas
                     FROM produtos p LEFT JOIN ({vendidos}) s ON s.produto_id = p.id
                     WHERE p.ativo
                     ORDER BY {{criterio}} ASC, p.codigo LIMIT %s"""
    consulta = sql.SQL(modelo).format(criterio=sql.Identifier(por))
    dados = _linhas(conn, consulta, (list(status_considerados(incluir_pendentes)), *periodo.limites, limite))
    for posicao, linha in enumerate(dados, 1):
        linha["posicao"] = posicao

    avisos = [] if any(d["vendas"] for d in dados) else [f"Nenhuma venda no período {periodo.texto()}."]
    sem_venda = [d["nome"] for d in dados if not d["vendas"]]
    if sem_venda and ordem == "menores":
        avisos.append(f"Produtos ativos sem nenhuma venda no período: {', '.join(sem_venda)}.")
    return Resultado(
        ferramenta="top_produtos",
        dados=dados,
        resumo={"periodo": periodo.texto(), "ordenado_por": por, "ordem": ordem, "produtos": len(dados)},
        fonte={
            "tabelas": ["itens_venda", "vendas", "produtos"],
            "periodo": periodo.texto(),
            "filtros": _filtro_status(incluir_pendentes),
            "calculo": "faturamento do item = quantidade × preço unitário − desconto + acréscimo",
        },
        grafico=grafico("barras", "produto", por, [(d["nome"], d[por]) for d in dados])
        if any(d["vendas"] for d in dados) else None,
        avisos=avisos,
    )


# faturamento ----------------------------------------------------------------------------

def _totais(conn, periodo: Periodo, status) -> dict:
    return _linhas(
        conn,
        """SELECT COALESCE(SUM(valor_total), 0) AS faturamento, COUNT(*) AS vendas
           FROM vendas WHERE status = ANY(%s) AND data_hora >= %s AND data_hora < %s""",
        (list(status), *periodo.limites),
    )[0]


def faturamento(
    conn, inicio: date | str, fim: date | str, comparar: bool = True, incluir_pendentes: bool = False,
    hoje: date | None = None,
) -> Resultado:
    periodo = Periodo.de(inicio, fim)
    status = status_considerados(incluir_pendentes)
    atual = _totais(conn, periodo, status)
    resumo = {
        "periodo": periodo.texto(),
        "faturamento": atual["faturamento"],
        "vendas": atual["vendas"],
        "ticket_medio": (atual["faturamento"] / atual["vendas"]).quantize(Decimal("0.01")) if atual["vendas"] else None,
    }
    avisos = []
    if not atual["vendas"]:
        avisos.append(f"Nenhuma venda no período {periodo.texto()}.")

    if comparar:
        anterior_p = periodo.anterior(hoje)
        anterior = _totais(conn, anterior_p, status)
        resumo["periodo_anterior"] = anterior_p.texto()
        resumo["faturamento_anterior"] = anterior["faturamento"]
        resumo["vendas_anterior"] = anterior["vendas"]
        resumo["variacao_percentual"] = variacao_percentual(atual["faturamento"], anterior["faturamento"])
        if resumo["variacao_percentual"] is None:
            avisos.append(f"Sem faturamento em {anterior_p.texto()}: não dá para calcular a variação.")

    dados = _linhas(
        conn,
        """SELECT d::date AS dia, COALESCE(x.faturamento, 0) AS faturamento, COALESCE(x.vendas, 0) AS vendas
           FROM generate_series(%s::date, %s::date, interval '1 day') AS d
           LEFT JOIN (
               SELECT data_hora::date AS dia, SUM(valor_total) AS faturamento, COUNT(*) AS vendas
               FROM vendas WHERE status = ANY(%s) AND data_hora >= %s AND data_hora < %s
               GROUP BY 1
           ) x ON x.dia = d::date
           ORDER BY 1""",
        (periodo.inicio, periodo.fim, list(status), *periodo.limites),
    )
    return Resultado(
        ferramenta="faturamento",
        dados=dados,
        resumo=resumo,
        fonte={
            "tabelas": ["vendas"],
            "periodo": periodo.texto() + (f" (comparado a {resumo['periodo_anterior']})" if comparar else ""),
            "filtros": _filtro_status(incluir_pendentes),
            "calculo": "soma de vendas.valor_total",
        },
        grafico=grafico("linha", "dia", "faturamento", [(d["dia"], d["faturamento"]) for d in dados])
        if atual["vendas"] else None,
        avisos=avisos,
    )


# estoque_baixo --------------------------------------------------------------------------

def estoque_baixo(conn, limite: int = 50) -> Resultado:
    limite = max(1, min(int(limite), 500))
    dados = _linhas(
        conn,
        """SELECT p.codigo, p.nome, e.quantidade_atual, e.estoque_minimo,
                  e.estoque_minimo - e.quantidade_atual AS falta, e.atualizado_em
           FROM estoque e JOIN produtos p ON p.id = e.produto_id
           WHERE p.ativo AND e.estoque_minimo IS NOT NULL AND e.quantidade_atual <= e.estoque_minimo
           ORDER BY (e.quantidade_atual = 0) DESC, falta DESC, p.codigo
           LIMIT %s""",
        (limite,),
    )
    sem_minimo = _linhas(
        conn,
        """SELECT COUNT(*) AS n FROM estoque e JOIN produtos p ON p.id = e.produto_id
           WHERE p.ativo AND e.estoque_minimo IS NULL""",
        (),
    )[0]["n"]
    avisos = []
    if not dados:
        avisos.append("Nenhum produto ativo está abaixo do estoque mínimo.")
    if sem_minimo:
        avisos.append(f"{sem_minimo} produto(s) ativo(s) sem estoque mínimo cadastrado não foram avaliados.")
    zerados = sum(1 for d in dados if d["quantidade_atual"] == 0)
    return Resultado(
        ferramenta="estoque_baixo",
        dados=dados,
        resumo={"produtos_abaixo_do_minimo": len(dados), "zerados": zerados},
        fonte={
            "tabelas": ["estoque", "produtos"],
            "periodo": "posição atual do estoque",
            "filtros": "produtos ativos com quantidade atual ≤ estoque mínimo",
        },
        grafico=grafico(
            "barras", "produto", "quantidade",
            [(d["nome"], d["quantidade_atual"], d["estoque_minimo"]) for d in dados],
            series=["quantidade_atual", "estoque_minimo"],
        ) if dados else None,
        avisos=avisos,
    )


# vendas_canceladas ----------------------------------------------------------------------

AGRUPAMENTOS = {
    "cliente": ("COALESCE(c.nome, 'sem cliente')", "LEFT JOIN clientes c ON c.id = v.cliente_id"),
    "vendedor": ("COALESCE(vd.nome, 'sem vendedor')", "LEFT JOIN vendedores vd ON vd.id = v.vendedor_id"),
    "canal": ("COALESCE(v.canal, 'sem canal')", ""),
}
# o motivo vem da planilha do cliente, em extras (nome da coluna varia)
MOTIVO = ("COALESCE(v.extras->>'motivo', v.extras->>'Motivo', v.extras->>'motivo_cancelamento', "
          "v.extras->>'Motivo do cancelamento', v.extras->>'Motivo do Cancelamento')")


def vendas_canceladas(
    conn, inicio: date | str, fim: date | str, agrupar_por: str | None = None, limite: int = 50,
) -> Resultado:
    if agrupar_por not in (None, "cliente", "vendedor", "canal", "produto"):
        raise ValueError("agrupar_por deve ser cliente, vendedor, canal, produto ou vazio")
    limite = max(1, min(int(limite), 500))
    periodo = Periodo.de(inicio, fim)
    janela = (*periodo.limites,)

    totais = _linhas(
        conn,
        """SELECT COUNT(*) FILTER (WHERE status = 'cancelada') AS canceladas,
                  COALESCE(SUM(valor_total) FILTER (WHERE status = 'cancelada'), 0) AS valor_cancelado,
                  COUNT(*) AS vendas_no_periodo
           FROM vendas WHERE data_hora >= %s AND data_hora < %s""",
        janela,
    )[0]
    taxa = (
        (Decimal(totais["canceladas"]) / totais["vendas_no_periodo"] * 100).quantize(Decimal("0.1"))
        if totais["vendas_no_periodo"] else None
    )
    lista = _linhas(
        conn,
        f"""SELECT v.numero, v.data_hora, c.nome AS cliente, vd.nome AS vendedor, v.canal,
                   v.valor_total, {MOTIVO} AS motivo
            FROM vendas v
            LEFT JOIN clientes c ON c.id = v.cliente_id
            LEFT JOIN vendedores vd ON vd.id = v.vendedor_id
            WHERE v.status = 'cancelada' AND v.data_hora >= %s AND v.data_hora < %s
            ORDER BY v.data_hora DESC, v.numero
            LIMIT %s""",
        (*janela, limite),
    )

    grupos = None
    if agrupar_por == "produto":
        grupos = _linhas(
            conn,
            f"""SELECT p.nome AS grupo, COUNT(DISTINCT v.id) AS canceladas, SUM({VALOR_ITEM}) AS valor_cancelado
                FROM vendas v JOIN itens_venda i ON i.venda_id = v.id JOIN produtos p ON p.id = i.produto_id
                WHERE v.status = 'cancelada' AND v.data_hora >= %s AND v.data_hora < %s
                GROUP BY p.nome ORDER BY canceladas DESC, valor_cancelado DESC, p.nome LIMIT %s""",
            (*janela, limite),
        )
    elif agrupar_por:
        expressao, juncao = AGRUPAMENTOS[agrupar_por]
        grupos = _linhas(
            conn,
            f"""SELECT {expressao} AS grupo, COUNT(*) AS canceladas, SUM(v.valor_total) AS valor_cancelado
                FROM vendas v {juncao}
                WHERE v.status = 'cancelada' AND v.data_hora >= %s AND v.data_hora < %s
                GROUP BY 1 ORDER BY canceladas DESC, valor_cancelado DESC, 1 LIMIT %s""",
            (*janela, limite),
        )

    avisos = []
    if not totais["canceladas"]:
        avisos.append(f"Nenhuma venda cancelada no período {periodo.texto()}.")
    elif totais["canceladas"] > len(lista):
        avisos.append(f"Lista limitada às {len(lista)} cancelamentos mais recentes de {totais['canceladas']}.")

    if grupos:
        spec = grafico("barras", agrupar_por, "canceladas", [(g["grupo"], g["canceladas"]) for g in grupos])
    elif lista:
        por_dia: dict = {}
        for venda in lista:
            dia = venda["data_hora"].date()
            por_dia[dia] = por_dia.get(dia, 0) + 1
        spec = grafico("linha", "dia", "canceladas", sorted(por_dia.items()))
    else:
        spec = None

    resumo = {
        "periodo": periodo.texto(),
        "canceladas": totais["canceladas"],
        "valor_cancelado": totais["valor_cancelado"],
        "vendas_no_periodo": totais["vendas_no_periodo"],
        "taxa_cancelamento_percentual": taxa,
    }
    if grupos is not None:
        resumo["agrupado_por"] = agrupar_por
        resumo["grupos"] = grupos
    return Resultado(
        ferramenta="vendas_canceladas",
        dados=lista,
        resumo=resumo,
        fonte={
            "tabelas": ["vendas", "clientes", "vendedores"] + (["itens_venda", "produtos"] if agrupar_por == "produto" else []),
            "periodo": periodo.texto(),
            "filtros": "status cancelada; taxa = canceladas ÷ todas as vendas do período",
            "calculo": "motivo lido de extras, quando a planilha do cliente traz essa coluna",
        },
        grafico=spec,
        avisos=avisos,
    )
