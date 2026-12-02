# Company Copilot

Agente de IA vendido como serviço: o dono da empresa e a equipe perguntam sobre produtos, vendas e estoque em linguagem natural e recebem respostas, gráficos e um dashboard. Multi-tenant, um banco para todos os clientes.

## Estrutura
- `painel/` — Laravel + Livewire: login, tenants, chat, dashboard, gráficos (Chart.js)
- `agente/` — Python + FastAPI: Claude API, ferramentas, text-to-SQL só leitura
- `conectores/` — Python + pandas: importam fontes do cliente (planilha primeiro) para o modelo padrão
- `db/` — migrations do modelo padrão (produtos, vendas, itens_venda, estoque, clientes, vendedores)
- `fixtures/` — planilhas e dados de teste (nunca dados reais de clientes)

## Como rodar e testar
- Primeira vez: `cp .env.example .env`
- Subir tudo: `docker compose up -d` (painel em http://localhost:8000; o agente só é acessível pela rede interna, em `http://agente:8001`)
- Verificar tudo: `make verify` — sobe os containers e roda os três abaixo dentro deles; falha se qualquer um falhar
- Painel: `docker compose exec painel php artisan test`
- Agente e conectores: `docker compose exec -e ANTHROPIC_API_KEY= agente pytest`
- Evals do agente: `docker compose exec -e ANTHROPIC_API_KEY= agente pytest evals/`
- Hooks (no host): `pytest tests/hooks`

Nenhum teste pode depender de `ANTHROPIC_API_KEY` nem de internet.

Proibições são aplicadas por hooks em `.claude/hooks/`.

Uma tarefa só está pronta quando `make verify` passa.

## Regras
1. O agente é só leitura: nunca escreve, altera ou apaga dados. Só os conectores escrevem, e apenas nas tabelas do modelo padrão.
2. Toda tabela tem `tenant_id` e Row Level Security; todo teste novo de dados verifica isolamento entre tenants.
3. Só o `agente/` chama a Claude API. O painel fala com o agente por HTTP interno (`POST /chat`), autenticado por token.
4. Gráficos: o agente devolve uma spec em JSON (`tipo`, `eixos`, `dados`); quem renderiza é o painel. O dashboard usa SQL direto, sem IA.
5. Campos específicos de um cliente vão na coluna JSON `extras`, nunca em coluna nova do núcleo.

## Onde está o resto
- Arquitetura: `docs/arquitetura.md`
- Requisitos (RF01–RF07 e fora do escopo): `docs/requisitos.md`
- Modelo de dados: `docs/modelo-dados.md`
