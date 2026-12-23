# Supermercado Bom Preço (demonstração)

Cliente fictício para demonstrar o Company Copilot a donos de supermercado. Todos os dados são inventados
pelo gerador `conectores/demo_supermercado.py`; nada aqui vem de cliente real.

## O que tem nos dados
14 meses até hoje (dá para comparar com a mesma semana do ano passado), ~60 cupons num dia comum,
59 produtos em 10 setores, 8 operadores em 2 turnos + delivery, 6 caixas e 150 clientes no clube.

| O dono pergunta | O que os dados trazem |
|---|---|
| O que vai acabar esta semana? | Leite, arroz, cerveja lata, café e papel higiênico com menos de 7 dias de estoque; óleo e ovos zerados |
| O que está parado há 60 dias? | Azeite, ração de gato e desinfetante sem venda há mais de 60 dias (vinho há 40), com estoque |
| O que vence nos próximos dias? | Iogurte, presunto, pão de forma, queijo minas, carne moída e alface vencendo em até 4 dias; muçarela já vencida |
| Vende muito e dá pouco lucro? | Cerveja, leite, arroz, óleo e açúcar com margem de 7% a 12% |
| Qual margem caiu com o reajuste? | Leite, café, alcatra, óleo e cerveja lata: custo subiu e o preço não acompanhou |
| Comparativos | Setores, caixas, operadores e turnos; sábado forte; picos no almoço e fim de tarde; crescimento de ~7% ao ano em cupons, mais inflação |
| Gráfico na hora | Cerveja e carne em alta no verão e nos fins de semana; panetone e chester no Natal |

Fora dos dados: o **resumo diário automático às 8h** é funcionalidade do produto (alertas e resumo
ficam para a v2, ver `docs/requisitos.md`), não da fonte de dados.

## Como usar
Num banco próprio (`supermercado_demo`), sem misturar com outra demonstração:

```
make demo-supermercado
```

Isso gera as planilhas e cria, migra e importa o banco. Para o painel, o agente e o sincronizador
usarem esse banco, no `.env`:

```
DB_DATABASE=supermercado_demo
AGENTE_PROMPT_CLIENTE=clientes/supermercado-demo/prompt.md
SINC_PASTA_HOST=./clientes/supermercado-demo/dados
```

e `docker compose up -d` (recria os serviços com as variáveis novas). Para voltar à loja de roupas,
desfaça as três linhas.

**Não pule `SINC_PASTA_HOST`:** o sincronizador grava no banco de `DB_DATABASE` o que estiver na pasta dele.
Sem essa linha, ele lê `./dados` e importa as planilhas da loja de roupas (`make demo-planilhas`) para dentro
do banco do supermercado. A pasta `clientes/supermercado-demo/dados/` pode ficar vazia (o git a ignora):
quem importa o supermercado é o `make demo-supermercado`.

Opções: `make demo-supermercado DEMO_ARGS="--ate 2026-12-17 --meses 14 --cupons-por-dia 60 --semente 11"`.
A importação de ~150 mil itens leva alguns minutos.
