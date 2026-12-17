"""Supermercado de demonstração: determinístico, importa sem rejeição e tem os padrões que a demo mostra."""

import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from conectores.demo_supermercado import (
    ACABANDO, PARADOS, PRODUTOS, REAJUSTES, VENCENDO, ZERADOS, fator_dia, gerar, importar_em_banco, main, salvar,
)
from conectores.planilha import importar
from db.testes import url_admin

ATE = date(2026, 12, 17)
POR_CODIGO = {p.codigo: p for p in PRODUTOS}


def dec(texto: str) -> Decimal:
    return Decimal(texto.replace(",", "."))


def quando(venda: dict) -> datetime:
    return datetime.strptime(venda["data_hora"], "%d/%m/%Y %H:%M")


@pytest.fixture(scope="module")
def planilhas():
    return gerar(ATE)  # tamanho padrão: 14 meses, ~26 mil cupons


@pytest.fixture(scope="module")
def itens_concluidos(planilhas):
    """(data, código, quantidade, preço) dos itens de cupons concluídos."""
    vendas = {v["numero"]: quando(v).date() for v in planilhas.vendas if v["status"] == "concluida"}
    return [(vendas[i["venda_numero"]], i["produto_codigo"], dec(i["quantidade"]), dec(i["preco_unitario"]))
            for i in planilhas.itens_venda if i["venda_numero"] in vendas]


def test_mesma_semente_mesmos_dados():
    a = gerar(ATE, meses=1, cupons_por_dia=10)
    assert a == gerar(ATE, meses=1, cupons_por_dia=10)
    assert gerar(ATE, meses=1, cupons_por_dia=10, semente=12).vendas != a.vendas


def test_periodo_de_14_meses_permite_comparar_com_o_ano_passado(planilhas):
    datas = sorted(quando(v).date() for v in planilhas.vendas)
    assert datas[0] == date(2025, 11, 1) and datas[-1] == ATE
    mesma_semana_ano_passado = {ATE - timedelta(days=364 + d) for d in range(7)}
    assert mesma_semana_ano_passado <= set(datas)


def test_cresce_de_um_ano_para_o_outro(planilhas):
    por_mes = defaultdict(Decimal)
    for v in planilhas.vendas:
        if v["status"] == "concluida":
            dia = quando(v)
            por_mes[(dia.year, dia.month)] += dec(v["valor_total"])
    assert por_mes[(2026, 11)] > por_mes[(2025, 11)] * Decimal("1.04")
    assert por_mes[(2025, 12)] > por_mes[(2026, 3)] * Decimal("1.15")  # dezembro é o mês forte


def test_sabado_forte_e_picos_de_horario(planilhas):
    por_dia_semana, por_hora = defaultdict(int), defaultdict(int)
    for v in planilhas.vendas:
        dia = quando(v)
        por_dia_semana[dia.weekday()] += 1
        por_hora[dia.hour] += 1
    assert por_dia_semana[5] > por_dia_semana[1] * 1.5
    assert por_hora[18] > por_hora[15] * 1.5 and por_hora[11] > por_hora[15] * 1.5


def test_ruptura_quem_acaba_esta_semana(planilhas, itens_concluidos):
    vendido = defaultdict(Decimal)
    for dia, codigo, qtd, _ in itens_concluidos:
        if (ATE - dia).days < 28:
            vendido[codigo] += qtd
    estoque = {e["produto"]: dec(e["quantidade_atual"]) for e in planilhas.estoque}
    acabando = {c for c, atual in estoque.items() if vendido[c] and atual / (vendido[c] / 28) < 7}
    assert acabando == set(ACABANDO) | ZERADOS
    assert all(estoque[c] == 0 for c in ZERADOS)
    minimos = {e["produto"]: dec(e["estoque_minimo"]) for e in planilhas.estoque}
    assert all(estoque[c] < minimos[c] for c in ACABANDO)


def test_parados_ha_mais_de_60_dias_com_estoque(planilhas, itens_concluidos):
    ultima = {}
    for dia, codigo, _, _ in itens_concluidos:
        ultima[codigo] = max(ultima.get(codigo, dia), dia)
    estoque = {e["produto"]: dec(e["quantidade_atual"]) for e in planilhas.estoque}
    parados_60 = {c for c in POR_CODIGO if estoque[c] > 0 and (ATE - ultima[c]).days > 60}
    assert parados_60 == {c for c, dias in PARADOS.items() if dias > 60}
    assert 30 < (ATE - ultima["BEB007"]).days <= 60
    vendem_toda_semana = set(POR_CODIGO) - set(PARADOS)
    assert all((ATE - ultima[c]).days <= 7 for c in vendem_toda_semana)


def test_pereciveis_com_validade_e_alguns_vencendo(planilhas):
    validade = {e["produto"]: e["validade"] for e in planilhas.estoque}
    for codigo, p in POR_CODIGO.items():
        assert bool(validade[codigo]) == bool(p.validade_dias), codigo
    dias = {c: (date.fromisoformat(v) - ATE).days for c, v in validade.items() if v}
    vencendo = {c for c, d in dias.items() if d <= 4}
    assert vencendo == set(VENCENDO)
    assert dias["LAT003"] < 0  # um já vencido, para o alerta


def test_campeoes_com_margem_baixa_e_reajustes(planilhas, itens_concluidos):
    faturamento = defaultdict(Decimal)
    for _, codigo, qtd, preco in itens_concluidos:
        faturamento[codigo] += qtd * preco
    top = sorted(faturamento, key=faturamento.get, reverse=True)[:8]
    margens = {p["codigo"]: 1 - dec(p["custo"]) / dec(p["preco_venda"]) for p in planilhas.produtos}
    assert sum(margens[c] < Decimal("0.125") for c in top) >= 3  # 12% com o custo arredondado

    for p in planilhas.produtos:
        if p["codigo"] in REAJUSTES:
            preco, anterior = dec(p["preco_venda"]), Decimal(p["custo_anterior"])
            assert (preco - anterior) / preco > margens[p["codigo"]] + Decimal("0.05")  # margem caiu
            assert (ATE - date.fromisoformat(p["reajuste_em"])).days <= 60
        else:
            assert p["custo_anterior"] == "" and p["reajuste_em"] == ""


def test_cerveja_no_verao_e_natal(itens_concluidos):
    por_mes = defaultdict(Decimal)
    for dia, codigo, qtd, preco in itens_concluidos:
        por_mes[(codigo, dia.year, dia.month)] += qtd * preco
    cerveja = lambda ano, mes: sum(por_mes[(c, ano, mes)] for c in ("BEB001", "BEB002", "BEB003"))  # noqa: E731
    assert cerveja(2025, 12) > cerveja(2026, 6) * Decimal("1.5")
    assert por_mes[("PAD004", 2025, 12)] > por_mes[("PAD004", 2026, 6)] * 20
    assert por_mes[("MER011", 2026, 6)] == 0 and por_mes[("MER011", 2025, 12)] > 0  # chester só no Natal


def test_setores_caixas_e_operadores(planilhas):
    assert {p["categoria"] for p in planilhas.produtos} == {
        "Açougue", "Padaria", "Hortifruti", "Bebidas", "Mercearia", "Laticínios", "Congelados", "Limpeza",
        "Higiene", "Pet"}
    assert {v["caixa"] for v in planilhas.vendas} == {"01", "02", "03", "04", "05", "06", "delivery"}
    assert {v["turno"] for v in planilhas.vendedores} == {"manhã", "tarde", "delivery"}
    delivery = [v for v in planilhas.vendas if v["canal"] == "delivery"]
    assert delivery and all(v["cliente"] and v["caixa"] == "delivery" for v in delivery)


def test_feriados():
    assert fator_dia(date(2026, 12, 24)) > 1.5
    assert fator_dia(date(2026, 12, 25)) < 0.5
    assert fator_dia(date(2026, 8, 12)) == 1.0


def test_importa_sem_rejeicao_com_extras(conector, leitura, tmp_path):
    pequena = gerar(ATE, meses=1, cupons_por_dia=10)
    salvar(pequena, tmp_path)
    relatorio = importar(conector, tmp_path)
    assert relatorio.rejeicoes == [] and relatorio.avisos == []

    um = lambda sql: leitura.execute(sql).fetchone()  # noqa: E731
    assert um("SELECT count(*) FROM vendas")[0] == len(pequena.vendas)
    assert um("SELECT count(*) FROM itens_venda")[0] == len(pequena.itens_venda)
    assert um("""SELECT count(*) FROM vendas v
                 JOIN (SELECT venda_id, sum(round(quantidade * preco_unitario, 2) - desconto) AS t
                       FROM itens_venda GROUP BY 1) i ON i.venda_id = v.id
                 WHERE abs(v.valor_total - i.t) > 0.01""")[0] == 0
    assert um("SELECT count(*) FROM vendas WHERE extras->>'caixa' IS NULL")[0] == 0
    assert um("SELECT count(*) FROM produtos WHERE extras->>'fornecedor' IS NULL")[0] == 0
    assert um("SELECT count(*) FROM produtos WHERE (extras->>'custo_anterior')::numeric > 0")[0] == len(REAJUSTES)
    vencendo = um("""SELECT count(*) FROM estoque
                     WHERE (extras->>'validade')::date <= DATE '2026-12-17' + 4""")[0]
    assert vencendo == len(VENCENDO)


def test_main_com_banco_cria_migra_e_importa(tmp_path, capsys, monkeypatch):
    url = url_admin()
    if not url:
        pytest.fail("Defina DATABASE_URL apontando para um Postgres (ver CLAUDE.md).")
    nome = f"copilot_teste_{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("DATABASE_URL", url)
    try:
        args = ["--saida", str(tmp_path), "--ate", "2026-12-17", "--meses", "1", "--cupons-por-dia", "5",
                "--banco", nome]
        assert main(args) == 0
        assert sorted(p.name for p in tmp_path.iterdir()) == [
            "clientes.csv", "estoque.csv", "itens_venda.csv", "produtos.csv", "vendas.csv", "vendedores.csv"]
        saida = capsys.readouterr().out
        assert "dados fictícios" in saida and nome in saida
        with psycopg.connect(make_conninfo(url, dbname=nome)) as conn:
            assert conn.execute("SELECT count(*) FROM produtos").fetchone()[0] == len(PRODUTOS)
        # rodar de novo não duplica (upsert) nem falha por o banco já existir
        importar_em_banco(tmp_path, nome, url, "America/Sao_Paulo")
        with psycopg.connect(make_conninfo(url, dbname=nome)) as conn:
            assert conn.execute("SELECT count(*) FROM produtos").fetchone()[0] == len(PRODUTOS)
    finally:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)')
