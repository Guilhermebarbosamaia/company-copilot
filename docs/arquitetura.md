# Arquitetura — Company Copilot

## Modelo de entrega
- **Um núcleo, uma instalação por cliente.** Cada cliente tem seu próprio deploy e seu próprio banco.
- O núcleo (este repositório) é igual para todos. Personalizações do cliente (campos extras, regras, ferramentas específicas, prompt, conector) ficam em `clientes/<nome>/`, nunca no núcleo.
- O painel pode ficar fechado na rede do cliente (VPN/acesso restrito); o agente ainda precisa de saída para a API do Claude.

## Fluxo

```
Fonte do cliente (planilha CSV/Excel, ...)
        │
        ▼
  conectores/  ── convertem para o modelo padrão (sincronização periódica)
        │
        ▼
  Postgres (um por cliente)
        │
        ├──► Dashboard (painel/) ── SQL direto, sem IA
        │
        └──► Chat (painel/) ── POST /chat ──► agente/
                                                 │
                                                 ├─ ferramentas prontas
                                                 └─ text-to-SQL só leitura (fallback)
```

## Componentes

### `painel/` — Laravel + Livewire
- Login, usuários e permissões.
- Chat embutido e dashboard fixo.
- Renderiza gráficos com Chart.js (a partir da spec do agente).
- Agenda a sincronização dos conectores.
- **Não chama a Claude API**; fala só com o agente.

### `agente/` — Python + FastAPI
- Único componente que chama a Claude API.
- **Ferramentas prontas** (function calling) para as perguntas comuns, ex.:
  - `top_produtos(periodo)`
  - `faturamento(periodo, comparar_com)`
  - `estoque_baixo()`
- **Text-to-SQL como fallback**, com:
  - papel de banco `copilot_agente` (só SELECT, transação só leitura);
  - `LIMIT` e timeout obrigatórios.
- Perguntas frequentes que caem no fallback viram ferramentas novas.
- Nunca escreve, altera ou apaga dados.

### `conectores/` — Python + pandas
- Leem a fonte do cliente e convertem para o modelo padrão.
- São os únicos que escrevem dados, e só nas tabelas do modelo padrão.
- MVP: conector de planilha (CSV/Excel).

### Banco — Postgres
- Um banco por cliente (sem `tenant_id`).
- Tabelas de negócio: migrations SQL em `db/migrations/`, aplicadas por `db/migrar.py` (controle em `db_migracoes`).
- Tabelas do painel (users, sessions, cache, jobs): migrations do Laravel. Nenhuma migration do Laravel toca tabelas de negócio.
- Papéis: `copilot_agente` (só SELECT) e `copilot_conector` (SELECT, INSERT, UPDATE; sem DELETE nem DDL).
- Modelo do núcleo Detalhes em [modelo-dados.md](modelo-dados.md).

## Contrato painel → agente
- HTTP interno, autenticado por token. O agente **não fica exposto na internet**.
- `POST /chat`

```json
// requisição
{ "usuario": "...", "pergunta": "...", "historico": [...] }

// resposta
{ "texto": "...", "grafico": { ... }, "fonte": "..." }   // grafico é opcional
```

## Gráficos
- O agente devolve uma spec JSON: `tipo`, `eixos`, `dados`.
- Quem renderiza é o painel (Chart.js).
- O dashboard **não usa IA**: consulta o banco com SQL direto.

## Hospedagem (MVP)
- Por cliente: um servidor (VPS ou servidor do próprio cliente) com Docker Compose rodando núcleo + configuração do cliente.
