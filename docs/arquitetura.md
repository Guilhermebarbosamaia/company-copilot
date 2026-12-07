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
- **Ferramentas prontas** (function calling) em `agente/ferramentas/`, registradas em `registro.py` (função + schema no formato `tools` da API do Claude):
  - `top_produtos(inicio, fim, limite, por, incluir_pendentes)`: ranking por quantidade ou faturamento;
  - `faturamento(inicio, fim, comparar, incluir_pendentes)`: total, vendas, ticket médio, dia a dia e comparação com o período anterior de mesmo tamanho;
  - `estoque_baixo(limite)`: produtos ativos com quantidade ≤ mínimo, zerados primeiro;
  - `vendas_canceladas(inicio, fim, agrupar_por, limite)`: lista, valor perdido, taxa de cancelamento, motivo (de `extras`) e ranking por cliente/vendedor/canal/produto.
- Canceladas nunca entram em faturamento e rankings; pendentes só com `incluir_pendentes`. Períodos são inclusivos, no fuso do cliente.
- Toda ferramenta devolve o mesmo formato (`Resultado`): `dados`, `resumo`, `fonte` (tabelas, período, filtros), `grafico` (spec) e `avisos` (ex.: período sem vendas).
- Conexão em `agente/banco.py`: papel `copilot_agente`, transação só leitura, `statement_timeout` de 5 s.
- **Text-to-SQL como fallback**, com:
  - papel de banco `copilot_agente` (só SELECT, transação só leitura);
  - `LIMIT` e timeout obrigatórios.
- Perguntas frequentes que caem no fallback viram ferramentas novas.
- Nunca escreve, altera ou apaga dados.

### `conectores/` — Python + pandas
- Leem a fonte do cliente e convertem para o modelo padrão.
- São os únicos que escrevem dados, e só nas tabelas do modelo padrão.
- MVP: conector de planilha (`conectores/planilha/`), CSV e `.xlsx`:
  - um arquivo por tipo de dado (`produtos.xlsx`, `vendas.csv`...), importados em ordem de dependência;
  - mapeamento configurável de nomes de arquivo e colunas (JSON, em `clientes/<nome>/`); colunas não mapeadas vão para `extras`;
  - relações por código (cliente, vendedor, venda, produto) convertidas em ids;
  - upsert pela chave natural: reimportar atualiza em vez de duplicar; célula vazia não apaga valor existente;
  - linha inválida é rejeitada sem derrubar o resto; o relatório lista inseridas, atualizadas e rejeitadas (linha e motivo);
  - formato brasileiro: `49,90`, `1.234,56`, `dd/mm/aaaa`; datas no fuso do cliente (padrão America/Sao_Paulo);
  - grava com o papel `copilot_conector` (nunca apaga).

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
