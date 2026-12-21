-- Dados extras da eval estoque_baixo_total (evals/dataset.json, "semente_extra"), aplicados depois de
-- semente_agente.sql: 197 produtos ativos abaixo do mínimo, que com os 3 da semente somam 200.
INSERT INTO produtos (codigo, nome, categoria, unidade, preco_venda, ativo)
SELECT 'E' || lpad(n::text, 3, '0'), 'Produto ' || lpad(n::text, 3, '0'), 'Diversos', 'UN', 10, true
FROM generate_series(1, 197) AS n;

INSERT INTO estoque (produto_id, quantidade_atual, estoque_minimo)
SELECT id, 1, 4 FROM produtos WHERE codigo LIKE 'E%';
