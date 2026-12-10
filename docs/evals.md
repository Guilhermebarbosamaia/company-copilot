# Evals: histórico de rodadas

Cada rodada de `make evals` grava o JSON completo em `evals/resultados/` (fora do git). Aqui fica o resumo e o que se aprendeu.

## 2026-12-10 (2ª rodada): 15 casos novos, 14/15 (93%)

O dataset foi de 22 para 37 casos: RF01 (preço, categoria, estoque de um produto, movimentação, produto inexistente, produto inativo), RF02 (por vendedor, por cliente, pendentes, por canal), RF03 (gráfico diário, gráfico por vendedor), RF04 (menos vendido, campeão de um mês para o outro) e mês contra mês anterior. A semente ganhou preço, categoria e unidade nos produtos (custo continua vazio). Novo avaliador `espera_grafico` (a resposta precisa trazer a spec com `tipo` e `dados`). Os fatos que os critérios afirmam são conferidos direto na semente por `test_fatos_dos_criterios_batem_com_a_semente`.

- **Agente:** `claude-haiku-5-5` | **Juiz:** `claude-opus-5-5`
- **Arquivo:** `evals/resultados/2026-12-10_1730_claude-haiku-5-5.json`
- **Rodado só nos casos novos:** `make evals ARGS="--casos produto_preco,..."`

### Resultado

- **Falhou `grafico_por_vendedor` (RF03):** os números estavam certos (Ana R$ 150,00 e Bruno R$ 150,00), mas a resposta saiu sem gráfico. A resposta veio do `consultar_sql`, e essa ferramenta sempre devolve `grafico=None`. Qualquer pergunta fora das ferramentas prontas fica sem gráfico.
- **10 dos 15 casos usaram `consultar_sql`:** todo o RF01, todo o RF02 e o `menos_vendido`. Acertou todos, mas com uma semente de 9 vendas. Em dados reais isso custa mais, demora mais e tem mais chance de errar do que uma ferramenta pronta. O próprio agente avisa "não há ferramenta pronta para vendas por vendedor".
- **`mes_vs_mes_anterior` passou porque o agente contornou a ferramenta:** chamou `faturamento` duas vezes, uma para dezembro e outra para novembro. Mesmo assim, citou o intervalo de 31/10 como ressalva. A correção de `Periodo.anterior()` continua valendo.
- **`menos_vendido`:** a resposta apontou o Boné (1 unidade, empatado com a Calça) e avisou que só considerou produtos com venda; não citou Cinto e Bermuda, que não venderam nada. Passou pelo critério alternativo.
- **`grafico_faturamento_diario`:** gerou o gráfico, mas também listou os valores dia a dia no texto, contra a regra do prompt "não descreva o gráfico".

### Próximos passos (revisados)

1. **Gráfico para o `consultar_sql`** (RF03): deixar a ferramenta devolver uma spec quando o resultado tiver um rótulo e um número (ex.: vendedor × faturamento). Fecha o caso que falhou.
2. **Comparar mês com mês** em `Periodo.anterior()`.
3. **Ferramentas prontas para o que hoje cai no `consultar_sql`:** consulta de produto (RF01) e vendas com filtros de vendedor, cliente, canal e status (RF02). A meta aqui é custo e segurança, não acerto.
4. **Prompt:** não repetir no texto o que o gráfico mostra, não perguntar o ano quando a data resolve e não comentar respostas anteriores.
5. Decidir a taxa de cancelamento com ou sem pendentes.

## 2026-12-10: 22/22 (100%)

- **Agente:** `claude-haiku-5-5` | **Juiz:** `claude-opus-5-5` (via `EVALS_MODELO_JUIZ` no `.env`; o padrão do código é `claude-sonnet-5-5`)
- **Tokens:** 124 de entrada sem cache, 9.192 de saída, 40.262 gravados em cache e 105.675 lidos do cache
- **Arquivo:** `evals/resultados/2026-12-10_1712_claude-haiku-5-5.json`

### Conferência manual

Conferi contra `fixtures/semente_agente.sql`: faturamento de dezembro (R$ 300,00 em 3 vendas), mais vendido (Camiseta: 3 unidades, R$ 130,00), maior faturamento (Calça: R$ 150,00), canceladas (2 vendas, R$ 100,00), melhor cliente (Padaria: R$ 200,00), ontem (R$ 150,00), semana passada (R$ 250,00) e estoque baixo (Camiseta, Boné e Bermuda; a Meia, inativa, e o Cinto, sem mínimo, ficam de fora). Todos os números batem, e os 10 vereditos do juiz são coerentes com os dados.

### O que a nota não mostra

1. **O "período anterior" de um mês não é o mês anterior.** `Periodo.anterior()` (`agente/ferramentas/base.py`) volta o mesmo número de dias. Dezembro vira 31/10 a 30/11, e fevereiro de 2027 vira 04/01 a 31/01. Nos dados de teste o resultado não muda, mas o agente chegou a explicar ao usuário que comparou com "31/10/2026 a 30/11/2026". Para um dono de empresa, "mês vs. mês anterior" é o esperado.
2. **Dúvida sem motivo.** Em `canceladas_motivo`, o agente escreveu "não sei se você quis dizer dezembro de 2026 ou outro mês", mesmo com a data de hoje no contexto.
3. **Comentário sobre a própria resposta anterior.** Em `conversa_continua`, ele disse "na minha resposta anterior, eu ainda não tinha consultado o sistema". É desnecessário, e o usuário pode achar que a resposta anterior estava errada.
4. **Taxa de cancelamento:** 2 de 6 vendas (33,3%), com a pendente no denominador. Ninguém definiu se pendentes entram na conta; vale decidir e registrar no `docs/modelo-dados.md`.

### Leitura

Com 100% em 22 casos, o conjunto não separa mais um agente bom de um ruim: ele só cobre o que já foi construído (faturamento, ranking, estoque baixo, cancelamentos, datas relativas e recusas). Não há nenhum caso para o que os requisitos pedem e ainda falta:

| Requisito | Pergunta típica sem caso no dataset |
|---|---|
| RF01 Produtos | "Quanto custa a Calça?", "Quais produtos da categoria X?", "Como foi a movimentação do Boné?" |
| RF02 Vendas | "Quanto a Ana vendeu?", "Vendas do Mercado em dezembro", "Quais pedidos estão pendentes?" |
| RF03 Gráficos | "Faz um gráfico do faturamento diário de dezembro" (spec com `tipo`, `eixos`, `dados`) |
| RF04 Ranking | "Quais produtos venderam menos?" (piores) |
| Rastreabilidade | toda resposta mostra a fonte |

### Próximos passos (a partir desta rodada)

1. **Ampliar o dataset antes de mexer no agente:** casos para RF01, RF02 por vendedor/cliente/status, RF03 (gráfico), RF04 piores e a pergunta "o produto existe?" (nome inexistente → "não encontrei"). É o que vai mostrar onde o Haiku falha, provavelmente caindo no `consultar_sql`.
2. **Comparar mês com mês:** quando o período é um mês inteiro, `Periodo.anterior()` deve devolver o mês anterior inteiro. Adicionar teste em `agente/tests/` e um caso de eval que verifique "comparado a novembro".
3. **Ajustar o prompt do agente** (`agente/prompt.py`) para os itens 2 e 3 acima: não pedir confirmação do ano quando a data de hoje resolve, e não comentar respostas anteriores. Adicionar critério de juiz nesses casos.
4. **Definir a taxa de cancelamento** (com ou sem pendentes) e registrar em `docs/modelo-dados.md`.
5. **Depois disso**, rodar de novo e só então decidir o que precisa de ferramenta nova (RF01, RF02, RF04) com base nas falhas.
