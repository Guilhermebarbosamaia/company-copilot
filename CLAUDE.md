# Company Copilot

Agente de IA vendido como serviço: o dono da empresa e a equipe perguntam sobre produtos, vendas e estoque em linguagem natural e recebem respostas, gráficos e um dashboard. Um núcleo único e uma instalação por cliente (banco próprio); personalizações do cliente ficam em `clientes/<nome>/`.

## Estrutura
- `painel/` — Laravel + Livewire: login, chat, dashboard, gráficos (Chart.js)
- `agente/` — Python + FastAPI: Claude API, ferramentas (`agente/ferramentas/`, registradas em `registro.py`), text-to-SQL só leitura; conexão sempre por `agente/banco.py`
- `conectores/` — Python + pandas: importam fontes do cliente (planilha primeiro) para o modelo padrão
- `db/` — migrations SQL das tabelas de negócio (produtos, vendas, itens_venda, estoque, clientes, vendedores) e `db/migrar.py`. Tabelas do painel são do Laravel.
- `fixtures/` — planilhas e dados de teste (nunca dados reais de clientes); `fixtures/planilha_exemplo/` tem erros de propósito, descritos no LEIAME.md

## Como rodar e testar
- Primeira vez: `cp .env.example .env`
- Subir tudo: `docker compose up -d` (painel em http://localhost:8000; o agente só é acessível pela rede interna, em `http://agente:8001`)
- Primeiro acesso ao painel: `docker compose exec painel php artisan painel:usuario <email> --nome="..." --papel=dono` (pede a senha). Papéis: `dono` (tudo + cadastra usuários) e `equipe` (chat e dashboard)
- Verificar tudo: `make verify` — sobe os containers e roda os três abaixo dentro deles; falha se qualquer um falhar
- Painel: `docker compose exec painel php artisan test` (SQLite em memória, forçado em `phpunit.xml` via `<server>`; o `TestCase` aborta se o banco não for esse)
- Agente e conectores: `docker compose exec -e ANTHROPIC_API_KEY= agente pytest`
- Testes das evals (sem API, entram no verify): `docker compose exec -e ANTHROPIC_API_KEY= agente pytest evals/`
- Evals de verdade (chamam a API do Claude, têm custo; rodar só quando pedido): `make evals` — meta ≥ 90%. Dataset em `evals/dataset.json`, dados em `fixtures/semente_agente.sql`
- Migrations de negócio: `make migrar` (ou, fora do Docker, `DATABASE_URL=... python db/migrar.py`)
- Importar planilhas: `python -m conectores.planilha <pasta-ou-arquivo> [--mapeamento clientes/<nome>/mapeamento.json]` (com DATABASE_URL); planilhas com erros de propósito: `make importar-exemplo`
- Dados de demonstração (loja fictícia, 6 meses até hoje, para vídeo e apresentação): `make demo` (gera e importa no banco) ou `make demo-planilhas` (só gera as planilhas em `./dados`); gerador em `conectores/demo.py`
- Banco: `make verify` já roda; fora do Docker, `DATABASE_URL=... pytest tests/db` (usuário que cria bancos e papéis; usa bancos temporários)
- Hooks e estrutura (no host): `pytest tests/hooks tests/estrutura`

Nenhum teste pode depender de `ANTHROPIC_API_KEY` nem de internet.

Proibições são aplicadas por hooks em `.claude/hooks/`.

Uma tarefa só está pronta quando `make verify` passa.

## Regras
1. O agente é só leitura: nunca escreve, altera ou apaga dados. Só os conectores escrevem, e apenas nas tabelas do modelo padrão.
2. Um banco por cliente. Personalizações de cliente ficam em `clientes/<nome>/`, nunca no núcleo.
3. Só o `agente/` chama a Claude API. O painel fala com o agente por HTTP interno (`POST /chat`), autenticado por token.
4. Testes nunca chamam a API do Claude: usam `agente/tests/api_falsa.py`. Só `make evals` chama a API.
5. Gráficos: o agente devolve uma spec em JSON (`tipo`, `eixos`, `dados`); quem renderiza é o painel. O dashboard usa SQL direto, sem IA.
6. Campos específicos de um cliente vão na coluna JSON `extras`, nunca em coluna nova do núcleo.
7. Tabela de negócio nova: migration SQL em `db/migrations/` com GRANT para `copilot_agente` (SELECT) e `copilot_conector` (SELECT, INSERT, UPDATE). O Laravel nunca cria tabelas de negócio.

## Onde está o resto
- Arquitetura: `docs/arquitetura.md`
- Requisitos (RF01–RF07 e fora do escopo): `docs/requisitos.md`
- Modelo de dados: `docs/modelo-dados.md`
