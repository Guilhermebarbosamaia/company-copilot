-- Muda a regra descrita na 003: se a planilha repetir o mesmo produto na mesma venda, as linhas são
-- somadas pelo conector (antes a última prevalecia e as outras se perdiam). A restrição continua:
-- um produto por venda, para reimportar sem duplicar.
COMMENT ON CONSTRAINT itens_venda_venda_produto_unico ON itens_venda IS
    'Um produto aparece uma vez por venda. Linhas repetidas na planilha são somadas pelo conector (quantidade, valor, desconto e acréscimo).';

-- Com preços diferentes nas linhas somadas, preco_unitario é a média ponderada: 4 casas perderiam
-- centavos em quantidades grandes.
ALTER TABLE itens_venda ALTER COLUMN preco_unitario TYPE numeric(22, 12);
