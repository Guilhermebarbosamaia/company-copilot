-- Dados conhecidos para testes e evals do agente (dezembro/2026). Ver evals/dataset.json.
-- custo fica vazio de propósito: o agente deve dizer que não dá para calcular lucro.
INSERT INTO produtos (codigo, nome, categoria, unidade, preco_venda, ativo) VALUES
  ('P1', 'Camiseta', 'Vestuário',  'UN',  50.00, true),
  ('P2', 'Boné',     'Acessórios', 'UN',  25.00, true),
  ('P3', 'Calça',    'Vestuário',  'UN', 150.00, true),
  ('P4', 'Meia',     'Vestuário',  'PAR', 15.00, false),
  ('P5', 'Cinto',    'Acessórios', 'UN',  40.00, true),
  ('P6', 'Bermuda',  'Vestuário',  'UN',  90.00, true);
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
