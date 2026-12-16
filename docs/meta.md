# Meta: o produto pronto

Fonte da verdade do projeto. Toda issue diz qual item (M1…) avança; um item só é `feito` quando o que está em "Verificado por" passa.
Mudar este arquivo é decisão do dono do projeto: o hook `proteger_meta.py` pede confirmação.

## Em uma frase

O comerciante (dono e equipe) entra no painel ou manda mensagem no WhatsApp, pergunta em português sobre a loja e recebe a resposta certa, com gráfico quando ajuda, e acompanha vendas, estoque e produtos num dashboard, com os dados chegando sozinhos da planilha ou do ERP.

## Itens

| ID | O produto pronto… | Verificado por | Situação |
|----|-------------------|----------------|----------|
| M1 | Tem um agente funcional: a pergunta feita no chat do painel chega ao agente e a resposta volta | `painel/tests/Feature/ChatTest.php`, `agente/tests/test_chat.py` | feito |
| M2 | Responde sobre vendas: faturamento, comparações, ticket médio, vendedores, clientes, canais, cancelamentos | evals | feito |
| M3 | Responde sobre produtos: preço, categoria, mais e menos vendidos, inativos | evals | feito |
| M4 | Responde sobre estoque: o que está baixo, zerado, quanto tem de um produto | evals | feito |
| M5 | Mostra gráfico no chat quando ajuda (o agente manda a spec, o painel desenha) | evals, `painel/tests/Feature/ChatTest.php`, `painel/tests/Unit/GraficoChartJsTest.php` | feito |
| M6 | Respeita limites: não altera dados, recusa o que não é da loja, não inventa número | evals, `tests/db/test_banco.py` | feito |
| M7 | Dashboard de vendas (faturamento, comparação, canais, vendedores) | `painel/tests/Feature/DashboardVendasTest.php`, `painel/tests/Unit/PeriodoTest.php` | feito |
| M8 | Dashboard de estoque (abaixo do mínimo, zerado, parado) | `painel/tests/Feature/DashboardEstoqueTest.php`, `painel/tests/Feature/DashboardEstoqueVazioTest.php` | feito |
| M9 | Dashboard de produtos (mais e menos vendidos, margem) | `painel/tests/Feature/DashboardProdutosTest.php`, `painel/tests/Feature/DashboardProdutosVazioTest.php` | feito |
| M10 | Recebe os dados da planilha, com sincronização periódica | `conectores/tests/test_planilha.py`, `conectores/tests/test_sincronizador.py` | feito |
| M11 | Recebe os dados do ERP do cliente | | pendente #23 |
| M12 | Responde pelo WhatsApp: quem o dono cadastra pergunta pelo número da loja e recebe texto e gráfico como imagem | `painel/tests/Feature/WhatsAppTest.php`, `painel/tests/Unit/WhatsAppFormatoTest.php`, `painel/tests/Feature/UsuariosTest.php` | feito |

"evals" quer dizer: os casos de `evals/dataset.json` com esse `meta` passam com acerto ≥ 90% em `make evals ARGS="--meta Mx"`.

## Regras

- O produto pronto é todos os itens `feito`, `make verify` passando e `make evals` com acerto ≥ 90%.
- Situações: `feito`, `parcial #issue` ou `pendente #issue`. Um item `feito` cita os testes que o provam, e um item que usa evals tem pelo menos 3 casos.
- Todo caso de eval aponta para um item (`"meta": "M2"`), e `tests/estrutura/test_meta.py` confere tudo isso.
- Uma issue fecha quando o critério dela passa. Não se baixa a régua (apagar caso, afrouxar critério) para passar.

## E mais… (a decidir juntos)

- Alertas sem precisar perguntar (estoque acabando, queda de vendas)?
- Resumo automático no WhatsApp toda manhã?
- Metas de venda por vendedor ou por mês?
- Respostas sobre o financeiro do ERP (contas a receber, notas)?
