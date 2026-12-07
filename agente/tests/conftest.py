"""Banco temporário com dados conhecidos para testar as ferramentas do agente.

Dados gravados pelo dono do banco (só em teste); as ferramentas leem como copilot_agente.
"""

import psycopg
import pytest

from agente.banco import conectar_leitura
from db.testes import banco_temporario, url_admin

SEMENTE = """
INSERT INTO produtos (codigo, nome, ativo) VALUES
  ('P1', 'Camiseta', true), ('P2', 'Boné', true), ('P3', 'Calça', true),
  ('P4', 'Meia', false), ('P5', 'Cinto', true), ('P6', 'Bermuda', true);
INSERT INTO clientes (codigo, nome) VALUES ('C1', 'Mercado'), ('C2', 'Padaria');
INSERT INTO vendedores (codigo, nome) VALUES ('V1', 'Ana'), ('V2', 'Bruno');

INSERT INTO vendas (numero, data_hora, cliente_id, vendedor_id, canal, valor_total, status, extras)
SELECT x.numero, x.data_hora::timestamptz, c.id, vd.id, x.canal, x.valor, x.status, x.extras::jsonb
FROM (VALUES
  ('1001', '2026-12-01 10:00-03', 'C1', 'V1', 'loja',   100, 'concluida', '{}'),
  ('1002', '2026-12-02 15:00-03', 'C2', 'V2', 'online', 150, 'concluida', '{}'),
  ('1003', '2026-12-02 18:00-03', 'C1', 'V2', 'loja',    60, 'cancelada', '{"motivo": "desistência"}'),
  ('1004', '2026-12-03 09:00-03', 'C2', 'V1', 'online',  80, 'pendente',  '{}'),
  ('1005', '2026-12-05 23:30-03', 'C1', 'V1', 'loja',    40, 'cancelada', '{}'),
  ('1006', '2026-12-31 23:59-03', 'C2', 'V1', 'loja',    50, 'concluida', '{}'),
  ('0901', '2026-11-15 12:00-03', 'C1', 'V1', 'loja',   200, 'concluida', '{}'),
  ('0902', '2026-11-20 12:00-03', 'C2', 'V2', 'loja',    30, 'cancelada', '{}'),
  ('2001', '2027-01-01 00:00-03', 'C1', 'V1', 'loja',   999, 'concluida', '{}')
) AS x(numero, data_hora, cliente, vendedor, canal, valor, status, extras)
JOIN clientes c ON c.codigo = x.cliente JOIN vendedores vd ON vd.codigo = x.vendedor;

INSERT INTO itens_venda (venda_id, produto_id, quantidade, preco_unitario)
SELECT v.id, p.id, x.qtd, x.preco
FROM (VALUES
  ('1001', 'P1', 2, 40), ('1001', 'P2', 1, 20),
  ('1002', 'P3', 1, 150),
  ('1003', 'P1', 1, 60),
  ('1004', 'P2', 4, 20),
  ('1005', 'P1', 1, 40),
  ('1006', 'P1', 1, 50),
  ('0901', 'P2', 10, 20),
  ('2001', 'P3', 1, 999)
) AS x(numero, produto, qtd, preco)
JOIN vendas v ON v.numero = x.numero JOIN produtos p ON p.codigo = x.produto;

INSERT INTO estoque (produto_id, quantidade_atual, estoque_minimo)
SELECT p.id, x.atual, x.minimo
FROM (VALUES ('P1', 0, 5), ('P2', 3, 5), ('P3', 10, 5), ('P4', 0, 5), ('P5', 1, NULL), ('P6', 5, 5))
  AS x(produto, atual, minimo)
JOIN produtos p ON p.codigo = x.produto;
"""


@pytest.fixture
def banco():
    url = url_admin()
    if not url:
        pytest.fail("Defina DATABASE_URL apontando para um Postgres (ver CLAUDE.md).")
    with banco_temporario(url) as url_banco:
        yield url_banco


@pytest.fixture
def banco_com_dados(banco):
    with psycopg.connect(banco, autocommit=True) as conn:
        conn.execute(SEMENTE)
    return banco


@pytest.fixture
def agente(banco_com_dados):
    """Conexão do agente: papel copilot_agente, só leitura."""
    with conectar_leitura(banco_com_dados) as conn:
        yield conn
