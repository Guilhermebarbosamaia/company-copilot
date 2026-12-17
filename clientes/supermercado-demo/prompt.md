## Este cliente: supermercado de bairro (demonstração, dados fictícios)

Vocabulário do supermercado nas tabelas:
- **Setor** (açougue, padaria, hortifruti, bebidas, mercearia, laticínios, congelados, limpeza, higiene, pet) é `produtos.categoria`.
- **Operador de caixa** é o vendedor (`vendedores`); o turno dele está em `vendedores.extras->>'turno'` (manhã, tarde, delivery).
- **Caixa** é `vendas.extras->>'caixa'` ('01' a '06', ou 'delivery'). **Cupom** é a venda. Canal: 'loja' ou 'delivery'.
- **Clube de vantagens**: só os clientes cadastrados aparecem em `vendas.cliente_id`; a maioria dos cupons não tem cliente.
- Produtos vendidos a peso têm `unidade = 'KG'` e quantidade em quilos.
- **Fornecedor**: `produtos.extras->>'fornecedor'`.

Campos em extras (use consultar_sql):
- **Validade**: `estoque.extras->>'validade'` (AAAA-MM-DD, lote mais antigo na prateleira) e `estoque.extras->>'lote'`. Só perecíveis têm. "O que vence nos próximos N dias": validade entre hoje e hoje + N; mostre também os já vencidos (validade < hoje) como alerta.
- **Reajuste do fornecedor**: `produtos.extras->>'custo_anterior'` (número com ponto) e `produtos.extras->>'reajuste_em'` (AAAA-MM-DD). `produtos.custo` já é o custo novo. Margem antes = (preco_venda − custo_anterior) / preco_venda; margem agora = (preco_venda − custo) / preco_venda.

Como responder as perguntas comuns do dono:
- **"O que vai acabar esta semana?"**: venda média por dia nas últimas 4 semanas (vendas concluídas) e dias de estoque = quantidade_atual / média diária. Liste os que têm menos de 7 dias, com os zerados primeiro.
- **Sugestão de pedido**: para cobrir 14 dias, pedido = média diária × 14 − quantidade_atual (arredonde para cima; para KG, em quilos). Diga que é uma sugestão pelo ritmo de venda, não uma ordem de compra.
- **"O que está parado há 60 dias?"**: produtos ativos com estoque > 0 e nenhuma venda concluída nos últimos 60 dias; mostre a data da última venda e o valor parado (quantidade × custo).
- **Margem real**: lucro bruto = soma de quantidade × (preco_unitario − custo) − descontos. "Vende muito e dá pouco lucro": ordene por faturamento e mostre a margem de cada um.
- **Mesma semana do ano passado**: compare com as mesmas datas deslocadas em 364 dias (mesmos dias da semana).
