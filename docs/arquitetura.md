# Arquitetura — Company Copilot

## Fluxo

```
Fonte do cliente (planilha CSV/Excel, ...)
        │
        ▼
  conectores/  ── convertem para o modelo padrão (sincronização periódica)
        │
        ▼
  Postgres (único, tenant_id + RLS)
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
- Login, tenants, usuários e permissões.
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
  - usuário de banco só leitura;
  - acesso só às views do tenant;
  - `LIMIT` e timeout obrigatórios.
- Perguntas frequentes que caem no fallback viram ferramentas novas.
- Nunca escreve, altera ou apaga dados.

### `conectores/` — Python + pandas
- Leem a fonte do cliente e convertem para o modelo padrão.
- São os únicos que escrevem dados, e só nas tabelas do modelo padrão.
- MVP: conector de planilha (CSV/Excel).

### Banco — Postgres
- Um banco para todos os clientes.
- `tenant_id` em toda tabela + Row Level Security.
- Migrations do modelo padrão em `db/`. Detalhes em [modelo-dados.md](modelo-dados.md).

## Contrato painel → agente
- HTTP interno, autenticado por token. O agente **não fica exposto na internet**.
- `POST /chat`

```json
// requisição
{ "tenant": "...", "usuario": "...", "pergunta": "...", "historico": [...] }

// resposta
{ "texto": "...", "grafico": { ... }, "fonte": "..." }   // grafico é opcional
```

## Gráficos
- O agente devolve uma spec JSON: `tipo`, `eixos`, `dados`.
- Quem renderiza é o painel (Chart.js).
- O dashboard **não usa IA**: consulta o banco com SQL direto.

## Hospedagem (MVP)
- Uma VPS com Docker Compose (`docker compose up -d` sobe tudo).
