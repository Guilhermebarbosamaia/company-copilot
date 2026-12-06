# Requisitos — Company Copilot

## Produto
Agente de IA vendido como serviço (implantação + assinatura mensal). O dono da empresa e a equipe perguntam sobre **produtos, vendas e estoque** em linguagem natural e recebem respostas, gráficos e um dashboard.

**Interface do MVP:** painel web com chat embutido. WhatsApp e alertas ficam para a v2.

## Requisitos funcionais

| ID | Requisito | O que cobre |
|---|---|---|
| RF01 | Consulta de produtos | Preço, estoque, categoria, movimentação |
| RF02 | Consulta de vendas e pedidos | Por período, produto, cliente, vendedor; status |
| RF03 | Gráficos sob demanda | Gerados no chat a partir da pergunta |
| RF04 | Ranking de vendas | Melhores/piores; comparação com o período anterior |
| RF05 | Dashboard fixo | Vendas, produtos vendidos, estoque; filtro por período |
| RF06 | Integração por conectores | Conectores intercambiáveis convertem a fonte do cliente para o modelo de dados padrão, com sincronização periódica. **MVP: conector de planilha (CSV/Excel)** |
| RF07 | Usuários e permissões | Cada usuário vê só o que pode |

## Fora do escopo
- **Alterar dados** — o agente é só leitura.
- **Tomar decisões** — o agente informa; quem decide é o usuário.
- **Previsões avançadas.**
- **Papel fiscal/contábil** — não calcula imposto.
- **Inventar números** — sem dado, a resposta é "não encontrei".

## Requisitos não funcionais
- **Rastreabilidade:** toda resposta mostra a fonte do dado.
- **Desempenho:** consultas comuns respondem em poucos segundos.
- **Isolamento:** uma instalação e um banco por cliente; o agente acessa o banco com papel só leitura.
- **Custo:** custo por consulta monitorado.

## Ver também
- [Arquitetura](arquitetura.md)
- [Modelo de dados](modelo-dados.md)
