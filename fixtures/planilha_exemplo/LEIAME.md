# Planilhas fictícias para testes do conector

Dados inventados. Linhas com erro de propósito (o conector deve rejeitar só elas):

| Arquivo | Linha | Erro |
|---|---|---|
| produtos.xlsx | 6 | P005 sem nome |
| vendas.csv | 5 | venda 1004 com data 32/12/2026 |
| vendas.csv | 6 | venda 1005 cita o cliente C999, que não existe |
| itens_venda.xlsx | 6 | item cita o produto P999, que não existe |
| itens_venda.xlsx | 7 | item da venda 1004, que foi rejeitada |
| estoque.csv | 5 | quantidade "abc" |

`produtos.xlsx` tem a coluna extra `lote` (vai para `extras`) e o preço de P003 como número do Excel (129.9); os demais preços são texto no formato brasileiro ("49,90").
