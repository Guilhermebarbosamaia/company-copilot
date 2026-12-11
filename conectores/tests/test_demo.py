"""Dados de demonstração (#22): determinísticos, importam sem rejeição e têm os padrões que o vídeo mostra."""

from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from conectores.demo import fator_data_comercial, gerar, main, salvar
from conectores.planilha import importar
from conectores.planilha.leitura import ler

ATE = date(2026, 12, 10)


@pytest.fixture(scope="module")
def planilhas():
    return gerar(ATE)


@pytest.fixture
def importado(conector, leitura, planilhas, tmp_path):
    salvar(planilhas, tmp_path)
    relatorio = importar(conector, tmp_path)
    leitura.execute("SET TIME ZONE 'America/Sao_Paulo'")  # dias contados no fuso da loja
    return relatorio, leitura


def um(leitura, consulta, *params):
    return leitura.execute(consulta, params).fetchone()


def test_mesma_semente_mesmos_dados(tmp_path, planilhas):
    salvar(planilhas, tmp_path / "a")
    salvar(gerar(ATE), tmp_path / "b")
    for arquivo in sorted((tmp_path / "a").iterdir()):
        # .xlsx guarda a hora de criação; o que importa é o conteúdo
        pd.testing.assert_frame_equal(ler(arquivo), ler(tmp_path / "b" / arquivo.name))
    assert gerar(ATE, semente=8).vendas != planilhas.vendas


def test_periodo_vai_do_primeiro_mes_ate_a_data_final(planilhas):
    datas = sorted(pd.to_datetime([v["data_hora"] for v in planilhas.vendas], format="%d/%m/%Y %H:%M"))
    assert datas[0].date() >= date(2026, 7, 1) and datas[0].date() <= date(2026, 7, 3)
    assert datas[-1].date() == ATE
    assert len(gerar(ATE, meses=1).vendas) < len(planilhas.vendas)


def test_importa_sem_nenhuma_rejeicao(importado, planilhas):
    relatorio, leitura = importado
    assert relatorio.rejeicoes == [] and relatorio.avisos == []
    assert um(leitura, "SELECT count(*) FROM vendas")[0] == len(planilhas.vendas)
    assert um(leitura, "SELECT count(*) FROM itens_venda")[0] == len(planilhas.itens_venda)
    assert um(leitura, "SELECT count(*) FROM produtos WHERE custo IS NULL")[0] == 0  # dá para falar de lucro


def test_valor_da_venda_bate_com_os_itens(importado):
    _, leitura = importado
    divergentes = um(leitura, """
        SELECT count(*) FROM vendas v
        JOIN (SELECT venda_id, sum(quantidade * preco_unitario - desconto) AS itens FROM itens_venda GROUP BY 1) i
          ON i.venda_id = v.id
        WHERE abs(v.valor_total - i.itens) > 0.01""")[0]
    assert divergentes == 0


def test_padroes_para_os_graficos(importado):
    _, leitura = importado
    concluida = "status = 'concluida'"
    fim_de_semana, dia_util = um(leitura, f"""
        SELECT avg(n) FILTER (WHERE dow IN (4, 5)), avg(n) FILTER (WHERE dow BETWEEN 0 AND 3)
        FROM (SELECT data_hora::date AS dia, extract(isodow FROM data_hora) - 1 AS dow, count(*) AS n
              FROM vendas WHERE {concluida} GROUP BY 1, 2) d""")
    assert fim_de_semana > dia_util * Decimal("1.3")  # sexta e sábado bem mais fortes

    julho, novembro = (um(leitura, f"SELECT sum(valor_total) FROM vendas WHERE {concluida} "
                                   "AND date_trunc('month', data_hora) = %s", mes)[0]
                       for mes in (date(2026, 7, 1), date(2026, 11, 1)))
    assert novembro > julho * Decimal("1.15")  # crescimento ao longo dos meses

    black_friday = um(leitura, "SELECT count(*) FROM vendas WHERE data_hora::date = '2026-11-27'")[0]
    sexta_comum = um(leitura, "SELECT count(*) FROM vendas WHERE data_hora::date = '2026-11-20'")[0]
    assert black_friday > 2 * sexta_comum

    canais = {c for (c,) in leitura.execute("SELECT DISTINCT canal FROM vendas").fetchall()}
    assert canais == {"loja", "online", "whatsapp"}


def test_produtos_parados_e_estoque_para_repor(importado):
    _, leitura = importado
    parados = um(leitura, """SELECT count(*) FROM produtos p WHERE p.ativo
                             AND NOT EXISTS (SELECT 1 FROM itens_venda i WHERE i.produto_id = p.id)""")[0]
    assert parados >= 3
    zerados, abaixo = um(leitura, """SELECT count(*) FILTER (WHERE quantidade_atual = 0),
                                            count(*) FILTER (WHERE quantidade_atual > 0
                                                             AND quantidade_atual < estoque_minimo)
                                     FROM estoque""")
    assert zerados == 2 and abaixo == 4


def test_cancelamentos_com_motivo_e_pendentes_recentes(importado):
    _, leitura = importado
    canceladas, com_motivo = um(leitura, """SELECT count(*), count(*) FILTER (WHERE extras->>'motivo' <> '')
                                            FROM vendas WHERE status = 'cancelada'""")
    total = um(leitura, "SELECT count(*) FROM vendas")[0]
    assert 0.02 < canceladas / total < 0.08 and com_motivo > 0
    primeira_pendente = um(leitura, "SELECT min(data_hora)::date FROM vendas WHERE status = 'pendente'")[0]
    assert primeira_pendente is not None and (ATE - primeira_pendente).days <= 2


def test_datas_comerciais():
    assert fator_data_comercial(date(2026, 11, 27)) > 3  # 4ª sexta de novembro
    assert fator_data_comercial(date(2026, 5, 10)) == 2.0  # Dia das Mães (2º domingo de maio)
    assert fator_data_comercial(date(2026, 12, 20)) > 2
    assert fator_data_comercial(date(2026, 12, 25)) < 1
    assert fator_data_comercial(date(2026, 8, 12)) == 1.0


def test_main_grava_as_seis_planilhas(tmp_path, capsys):
    assert main(["--saida", str(tmp_path), "--ate", "2026-12-10", "--meses", "2"]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "clientes.csv", "estoque.csv", "itens_venda.csv", "produtos.xlsx", "vendas.csv", "vendedores.csv"]
    assert "dados fictícios" in capsys.readouterr().out
