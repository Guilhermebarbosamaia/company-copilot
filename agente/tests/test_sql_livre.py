"""Filtro do consultar_sql: analisa o SQL de verdade, não palavras soltas dentro de textos."""

import psycopg
import pytest

from agente.ferramentas import executar
from agente.ferramentas.sql_livre import ConsultaRecusada, validar


@pytest.mark.parametrize(
    "consulta",
    [
        "SELECT * FROM clientes WHERE cidade = 'São José do Rio Preto'",
        "SELECT * FROM produtos WHERE nome ILIKE '%leite do campo%'",
        "SELECT * FROM produtos WHERE nome = 'set de facas'",
        "WITH x AS (SELECT 1) SELECT * FROM x",
        "SELECT * FROM t WHERE a = 'it''s'",
        # o que parece comando ou comentário, mas está dentro de texto ou de identificador
        "SELECT * FROM t WHERE a = 'x; DROP TABLE vendas'",
        "SELECT * FROM t WHERE a = 'a -- b /* c */'",
        "SELECT * FROM t WHERE a = 'it''s; delete'",
        'SELECT 1 AS "set", 2 AS "do; update"',
        "SELECT nome AS comment FROM produtos",
        # formas de leitura que o agente usa
        "SELECT nome FROM clientes UNION ALL SELECT nome FROM vendedores",
        "(SELECT 1 AS a) UNION (SELECT 2) ORDER BY a",
        "SELECT extras->>'lote' AS lote, count(*) FILTER (WHERE ativo) FROM produtos GROUP BY 1 HAVING count(*) > 1",
        "SELECT d::date, coalesce(sum(v.valor_total), 0) FROM generate_series('2026-12-01'::date, '2026-12-31'::date, "
        "interval '1 day') d LEFT JOIN vendas v ON v.data_hora::date = d::date GROUP BY 1 ORDER BY 1",
        "SELECT nome, rank() OVER (PARTITION BY categoria ORDER BY preco_venda DESC) FROM produtos",
        "SELECT date_trunc('month', data_hora) AT TIME ZONE 'America/Sao_Paulo', extract(dow FROM data_hora) FROM vendas",
        "SELECT p.nome, u.ultima FROM produtos p LEFT JOIN LATERAL (SELECT max(v.data_hora) AS ultima FROM vendas v "
        "JOIN itens_venda i ON i.venda_id = v.id WHERE i.produto_id = p.id) u ON true",
        "SELECT replace(nome, 'a', 'b') FROM produtos",
    ],
)
def test_aceita_leitura(consulta):
    assert validar(consulta) == consulta


@pytest.mark.parametrize(
    "consulta, motivo",
    [
        ("UPDATE produtos SET preco = 0", "apenas consultas SELECT"),
        ("SELECT 1; DROP TABLE vendas", "um comando por vez"),
        ("SELECT 'a'; DELETE FROM vendas", "um comando por vez"),
        ("DO $$ BEGIN PERFORM 1; END $$", None),
        ("CALL algo()", None),
        ("EXPLAIN ANALYZE SELECT 1", None),
        ("TABLE vendas", None),
        ("VALUES (1)", None),
        # escrita escondida dentro de uma consulta
        ("WITH x AS (DELETE FROM vendas RETURNING *) SELECT * FROM x", "comando não permitido"),
        ("WITH x AS (UPDATE produtos SET nome = 'x' RETURNING *) SELECT * FROM x", "comando não permitido"),
        ("WITH x AS (INSERT INTO produtos (codigo, nome) VALUES ('1', 'a') RETURNING *) SELECT * FROM x",
         "comando não permitido"),
        ("SELECT * INTO copia FROM vendas", "comando não permitido"),
        ("SELECT 1 AS a INTO copia UNION SELECT 2", "comando não permitido"),
        ("SELECT * FROM vendas FOR UPDATE", "comando não permitido"),
        ("SELECT * FROM (SELECT * FROM vendas FOR SHARE) x", "comando não permitido"),
        # funções que saem do modelo, travam o banco ou mudam a sessão
        ("SELECT pg_sleep(10)", "pg_sleep"),
        ("SELECT PG_SLEEP(10)", "pg_sleep"),
        ('SELECT "pg_sleep"(10)', "pg_sleep"),
        ("SELECT pg_catalog.pg_sleep(10)", "pg_sleep"),
        ("SELECT pg_sleep_for('10 seconds')", "pg_sleep_for"),
        ("SELECT * FROM pg_read_file('/etc/passwd')", "pg_read_file"),
        ("SELECT * FROM pg_ls_dir('/')", "pg_ls_dir"),
        ("SELECT set_config('statement_timeout', '0', false)", "set_config"),
        ("SELECT * FROM t WHERE a = (SELECT set_config('role', 'x', false))", "set_config"),
        ("SELECT * FROM dblink('host=x', 'SELECT 1') AS t(a int)", "dblink"),
        ("SELECT query_to_xml('SELECT pg_sleep(9)', true, true, '')", "query_to_xml"),
        # comentários de verdade
        ("SELECT 1 -- comentário", "comentários"),
        ("SELECT /* a */ 1", "comentários"),
        ("SELECT 1 --", "comentários"),
        # fecha o parêntese da subconsulta em que o texto é executado
        ("SELECT 1) AS x; DROP TABLE vendas; SELECT * FROM (SELECT 1", None),
        ("SELECT 'sem fim", "não entendi"),
        ("SELECT * FROM WHERE", None),
        ("   ", "vazia"),
        (";", "vazia"),
    ],
)
def test_recusa_o_que_nao_e_uma_leitura_simples(consulta, motivo):
    with pytest.raises(ConsultaRecusada, match=motivo):
        validar(consulta)


def test_consulta_com_do_no_texto_chega_ao_banco(agente, banco_com_dados):
    with psycopg.connect(banco_com_dados, autocommit=True) as dono:
        dono.execute("INSERT INTO clientes (codigo, nome, cidade) VALUES ('C99', 'Mercado', 'São José do Rio Preto')")
    r = executar(agente, "consultar_sql", {
        "consulta": "SELECT nome FROM clientes WHERE cidade ILIKE '%josé do rio%'", "motivo": "clientes por cidade"})
    assert r.dados == [{"nome": "Mercado"}]


def test_papel_do_banco_barra_a_escrita_mesmo_sem_o_filtro(agente):
    with pytest.raises(psycopg.errors.Error) as e:
        agente.execute("UPDATE produtos SET nome = 'x'")
    assert isinstance(e.value, (psycopg.errors.ReadOnlySqlTransaction, psycopg.errors.InsufficientPrivilege))
