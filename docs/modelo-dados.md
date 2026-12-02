# Modelo de dados — Company Copilot

Núcleo do MVP. **Toda tabela tem `tenant_id`** (com Row Level Security) e uma coluna JSON **`extras`** para campos específicos de cliente. Migrations em `db/`.

## Tabelas

| Tabela | Campos |
|---|---|
| `produtos` | `codigo`, `nome`, `categoria`, `unidade`, `preco_venda`, `custo`, `ativo` |
| `vendas` | `numero`, `data_hora`, `cliente`, `vendedor`, `canal`, `valor_total`, `desconto`, `acrescimo`, `status` (`concluida`, `cancelada`, `pendente`) |
| `itens_venda` | `venda`, `produto`, `quantidade`, `preco_unitario`, `desconto`, `acrescimo` |
| `estoque` | `produto`, `quantidade_atual`, `estoque_minimo`, `atualizado_em` |
| `clientes` | `codigo`, `nome`, `cidade` |
| `vendedores` | `codigo`, `nome` |

Todas também têm `tenant_id` e `extras`.

## Obrigatórios × opcionais
- **Obrigatórios:** código, nome, data, quantidade, valor.
- **Opcionais:** todo o resto. Sem o campo, o agente **avisa que não consegue responder** em vez de estimar (ex.: sem `custo`, não calcula lucro).

## Pergunta do dono → campos necessários

| Pergunta | Campos necessários |
|---|---|
| O que mais vendeu? | `itens_venda.produto`, `itens_venda.quantidade`, `vendas.data_hora` |
| Lucro por produto | `itens_venda.preco_unitario`, `itens_venda.quantidade`, `produtos.custo` |
| Faturamento vs. período anterior | `vendas.valor_total`, `vendas.data_hora`, `vendas.status` |
| Estoque baixo | `estoque.quantidade_atual`, `estoque.estoque_minimo` |
| Melhor vendedor | `vendas.vendedor`, `vendas.valor_total`, `vendas.data_hora` |
| Melhores clientes | `vendas.cliente`, `vendas.valor_total`, `vendas.data_hora` |
| Produtos parados | `produtos.codigo`, `itens_venda.produto`, `vendas.data_hora`, `estoque.quantidade_atual` |
| Vendas por canal | `vendas.canal`, `vendas.valor_total` |
| Descontos concedidos | `vendas.desconto` e/ou `itens_venda.desconto`, `vendas.data_hora` |

## Extensões futuras
- Campos específicos de um cliente (ex.: **BDI, PIS/COFINS, lote**) vão em `extras`, **nunca em coluna nova do núcleo**.
- Quando o mesmo campo se repete em vários clientes, a equipe pode decidir, por migration em `db/`, promovê-lo ao núcleo ou criar um módulo próprio (ex.: **módulo Glosas** para empresas de contrato/medição).
- Promoção é decisão de produto para todos os tenants, nunca ajuste para um cliente só.
