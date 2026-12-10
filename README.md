# Company Copilot

Agente de IA para pequenas e médias empresas: o dono e a equipe perguntam sobre **produtos, vendas e estoque** em português, do jeito que falariam com um colega, e recebem respostas com a fonte do dado, gráficos e um dashboard.

> "Quais foram os 5 produtos mais vendidos em novembro?"
> "Quanto faturamos esta semana comparado com a anterior?"
> "O que está com estoque baixo?"

O produto é vendido como serviço (implantação + assinatura). Cada cliente tem **sua própria instalação e seu próprio banco**; este repositório é o núcleo, igual para todos.

## Como funciona

```
Fonte do cliente (planilha CSV/Excel, ...)
        │
        ▼
  conectores/  ── convertem para o modelo de dados padrão
        │
        ▼
  Postgres (um por cliente)
        │
        ├──► Dashboard (painel/) ── SQL direto, sem IA
        │
        └──► Chat (painel/) ── POST /chat ──► agente/ ──► Claude API
                                                 ├─ ferramentas prontas (ranking, faturamento, estoque, cancelamentos)
                                                 └─ text-to-SQL só leitura (fallback)
```

Princípios do projeto:

- **O agente só lê.** Ele acessa o banco com um papel de banco só leitura, em transação só leitura e com tempo limite. Quem grava são os conectores.
- **Sem número inventado.** Toda resposta mostra de onde veio o dado; quando não há dado, a resposta é "não encontrei".
- **Um banco por cliente.** As personalizações de cada cliente ficam em `clientes/<nome>/`, fora do núcleo.
- **Gráficos como dados.** O agente devolve uma especificação em JSON e o painel desenha o gráfico com Chart.js.

## Ferramentas e tecnologias

| Parte | Pasta | Tecnologia |
|---|---|---|
| Painel web (login, usuários, chat, dashboard) | `painel/` | PHP 8.3, Laravel 13, Livewire 4, Chart.js |
| Agente de IA | `agente/` | Python 3.13, FastAPI, SDK da Anthropic (Claude) |
| Conectores (importação de planilhas) | `conectores/` | Python, pandas |
| Banco de dados | `db/` | PostgreSQL 17, migrations SQL |
| Avaliação do agente | `evals/` | dataset de perguntas + juiz automático |
| Observabilidade | `agente/telemetria.py` | OpenTelemetry (compatível com Phoenix) |
| Infraestrutura | raiz | Docker Compose, Makefile, GitHub Actions |

## Estado atual (MVP)

| Requisito | Status |
|---|---|
| Login, usuários e papéis (`dono` / `equipe`) | ✅ pronto |
| Chat com o agente, com fontes e avisos | ✅ pronto |
| Ferramentas: ranking de produtos, faturamento, estoque baixo, vendas canceladas | ✅ pronto |
| Text-to-SQL só leitura | ✅ pronto |
| Conector de planilha (CSV/Excel) com relatório de erros | ✅ pronto |
| Evals do agente | ✅ pronto |
| Gráficos no chat | 🚧 em andamento |
| Dashboard fixo | 🚧 em andamento |
| WhatsApp e alertas | ⏳ versão 2 |

Requisitos completos em [docs/requisitos.md](docs/requisitos.md).

## Como baixar e rodar

### Pré-requisitos

- [Git](https://git-scm.com/)
- [Docker](https://www.docker.com/) com Docker Compose
- `make` (no Windows, use pelo WSL ou Git Bash; também dá para rodar os comandos `docker compose` do Makefile à mão)
- Uma chave da [API do Claude](https://console.anthropic.com/) para conversar com o agente. Os testes **não** precisam dela.

### 1. Clonar

```bash
git clone https://github.com/Guilhermebarbosamaia/company-copilot.git
cd company-copilot
```

### 2. Configurar

```bash
cp .env.example .env
```

Edite o `.env` e troque todas as senhas e o `AGENTE_TOKEN` por valores seus. Coloque sua chave em `ANTHROPIC_API_KEY`. **O `.env` nunca vai para o git.**

### 3. Subir

```bash
docker compose up -d
make migrar            # cria as tabelas de negócio e os papéis do banco
make importar-exemplo  # opcional: carrega dados fictícios de fixtures/planilha_exemplo
```

O painel abre em http://localhost:8000. O agente não é exposto no host: só o painel fala com ele, pela rede interna do Docker.

### 4. Criar o primeiro usuário

```bash
docker compose exec painel php artisan painel:usuario voce@empresa.com --nome="Seu Nome" --papel=dono
```

O comando pede a senha. Depois disso, o dono cadastra os demais usuários em `/usuarios`.

### Importar as planilhas de um cliente

```bash
python -m conectores.planilha <pasta-ou-arquivo> [--mapeamento clientes/<nome>/mapeamento.json]
```

Precisa de `DATABASE_URL` no ambiente. O mapeamento traduz os nomes de arquivos e colunas do cliente para o modelo padrão; colunas sem correspondência vão para o campo `extras`.

## Testes

```bash
make verify
```

Sobe os containers e roda tudo: testes do painel, do agente, dos conectores, do banco, das evals (sem API), dos hooks e da estrutura. Uma tarefa só está pronta quando esse comando passa. O mesmo comando roda no GitHub Actions a cada pull request.

Nenhum teste chama a API do Claude nem depende de internet: eles usam uma API falsa (`agente/tests/api_falsa.py`).

Para medir a qualidade do agente com a API de verdade (tem custo):

```bash
make evals
make evals ARGS="--modelo claude-sonnet-5-5"
```

A meta é acertar pelo menos 90% das perguntas de `evals/dataset.json`.

## Estrutura do repositório

```
painel/        Laravel + Livewire: login, chat, dashboard
agente/        FastAPI: Claude API, ferramentas, text-to-SQL só leitura
conectores/    importação de fontes do cliente (planilha primeiro)
db/            migrations SQL das tabelas de negócio e db/migrar.py
evals/         dataset e avaliadores do agente
fixtures/      dados de teste fictícios (nunca dados reais de clientes)
tests/         testes do banco, dos hooks e da estrutura
docs/          arquitetura, requisitos e modelo de dados
.claude/       hooks que bloqueiam ações proibidas ao trabalhar com o Claude Code
```

## Segurança e dados

- Segredos ficam só no `.env`, que está no `.gitignore`. Use o `.env.example` como modelo.
- Planilhas, dumps de banco e exportações ficam fora do git, exceto os dados fictícios de `fixtures/`.
- O agente usa um papel de banco só leitura (`copilot_agente`); os conectores usam outro papel, sem permissão para apagar (`copilot_conector`).
- O chat do painel e o agente se autenticam com um token interno, e o agente não fica exposto na internet.

## Documentação

- [Arquitetura](docs/arquitetura.md)
- [Requisitos](docs/requisitos.md)
- [Modelo de dados](docs/modelo-dados.md)
