# Modelo de dados — Company Copilot

Núcleo do MVP. **Um banco por cliente** (sem `tenant_id`). Toda tabela tem uma coluna JSONB **`extras`** para campos específicos do cliente. Migrations em `db/migrations/`, aplicadas por `db/migrar.py`.

## Tabelas

| Tabela | Campos |
|---|---|
| `produtos` | `codigo`, `nome`, `categoria`, `unidade`, `preco_venda`, `custo`, `ativo` |
| `vendas` | `numero`, `data_hora`, `cliente_id`, `vendedor_id`, `canal`, `valor_total`, `desconto`, `acrescimo`, `status` (`concluida`, `cancelada`, `pendente`) |
| `itens_venda` | `venda_id`, `produto_id`, `quantidade`, `preco_unitario`, `desconto`, `acrescimo` |
| `estoque` | `produto_id` (um registro por produto), `quantidade_atual`, `estoque_minimo`, `atualizado_em` |
| `clientes` | `codigo`, `nome`, `cidade` |
| `vendedores` | `codigo`, `nome` |
| `sincronizacoes` | registro do conector: `conector`, `origem`, `iniciada_em`, `terminada_em`, `verificada_em`, `assinatura`, `status` (`ok`, `com_rejeicoes`, `erro`), `inseridas`, `atualizadas`, `rejeitadas`, `detalhes` |

Todas também têm `id` e `extras`. Códigos são únicos (`produtos.codigo`, `clientes.codigo`, `vendedores.codigo`, `vendas.numero`), um produto aparece uma vez por venda (`itens_venda`: venda + produto; se a planilha repetir o produto na mesma venda, o conector soma as linhas e `preco_unitario` vira a média ponderada) e as relações são chaves estrangeiras.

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
- Campos específicos de um cliente (ex.: **BDI, PIS/COFINS, lote**) vão em `extras`, e as regras dele em `clientes/<nome>/`, **nunca em coluna nova do núcleo**.
- Quando o mesmo campo se repete em vários clientes, a equipe pode decidir, por migration em `db/`, promovê-lo ao núcleo ou criar um módulo próprio (ex.: **módulo Glosas** para empresas de contrato/medição).
- Promoção é decisão de produto para todas as instalações, nunca ajuste para um cliente só.
