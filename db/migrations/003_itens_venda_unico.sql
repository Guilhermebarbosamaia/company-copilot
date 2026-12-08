-- Um produto aparece uma vez por venda. Permite ao conector reimportar itens sem
-- duplicar (upsert por venda + produto), já que copilot_conector não tem DELETE.
-- Se a planilha repetir o mesmo produto na mesma venda, a última linha prevalece.
ALTER TABLE itens_venda
    ADD CONSTRAINT itens_venda_venda_produto_unico UNIQUE (venda_id, produto_id);
