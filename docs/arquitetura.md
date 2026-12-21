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
        ├──► Chat (painel/) ── POST /chat ──► agente/
        │                                        ▲
        └──► WhatsApp ── webhook (painel/) ── fila ┘
                                                 │
                                                 ├─ ferramentas prontas
                                                 └─ text-to-SQL só leitura (fallback)
```

## Componentes

### `painel/` — Laravel + Livewire
- Login, usuários e permissões (RF07). Sem cadastro público: o primeiro dono é criado com `php artisan painel:usuario`, e o dono cadastra os demais em `/usuarios`.
  - Papéis (`App\Enums\Papel`, coluna `users.papel`): `dono` vê tudo e gerencia usuários (gate `gerenciar-usuarios`); `equipe` usa chat e dashboard. O painel sempre mantém pelo menos um dono.
  - Login com limite de 5 tentativas por e-mail + IP.
- Chat (`App\Livewire\Chat`): envia pergunta + histórico (só perguntas e respostas, até 40) ao agente por `App\Servicos\ClienteAgente`; mostra texto (markdown, sem HTML), fontes e avisos; erros do agente viram mensagem amigável.
  - Conversas gravadas nas tabelas do painel `conversas` e `mensagens_conversa` (`App\Models\Conversa`, `MensagemConversa`): pergunta e resposta como vieram (texto, gráfico, fontes, avisos); erros do agente não são gravados. As conversas ficam numa lista lateral, só com "Nova conversa" e as 50 mais recentes, e cada usuário vê só as suas. "Nova conversa" abre uma conversa em branco, gravada só na primeira pergunta; o menu "⋯" de cada conversa tem "Excluir" (com confirmação). `/chat?conversa=<id>` abre uma conversa direto. Ao reabrir, o histórico gravado volta a ir para o agente.
- Dashboard fixo (`/dashboard`, `App\Livewire\Dashboard`, para dono e equipe), sem IA, em abas (`?aba=vendas|estoque`):
  - Vendas (M7): faturamento, número de vendas, ticket médio e variação contra o período anterior; faturamento por dia, por canal e por vendedor. Consultas em `App\Servicos\Dashboard\VendasDashboard`, com o mesmo critério do agente (só vendas `concluida`).
  - Estoque (M8): posição atual dos produtos ativos (`App\Servicos\Dashboard\EstoqueDashboard`): zerados, abaixo do mínimo (quantidade ≤ mínimo, zerados primeiro, mesmo critério da ferramenta `estoque_baixo`; produto sem mínimo cadastrado vira aviso) e parados (com estoque e sem venda concluída nos últimos 30/60/90/180 dias, padrão 60; vendas depois de hoje não contam).
  - Filtro de vendas: este mês, mês passado, últimos 7/30 dias ou intervalo (até 366 dias). Comparação (`Periodo::anterior`, a mesma regra do agente em `agente/ferramentas/base.py`; casos comuns em `fixtures/periodos.json`): mês em andamento, até hoje, com os mesmos dias do mês anterior (até o último dia dele, se for mais curto); meses inteiros já fechados, com os mesmos meses antes; outro período que começa no dia 1 e fica no mesmo mês, com os mesmos dias do mês anterior; o resto, com o mesmo número de dias imediatamente antes.
  - Conexão `negocio` (`config/database.php`): login `copilot_agente` (o papel só leitura do agente), transação só leitura, limite de 5 s e fuso `FUSO_CLIENTE`.
  - Gráficos com o mesmo `GraficoChartJs` e o componente `<x-grafico>` do chat.
- WhatsApp (RF08, M12): um número por cliente, todos na conta Meta do Company Copilot; a Meta chama o webhook do painel daquele cliente.
  - `GET /whatsapp/webhook` responde a verificação da Meta (`WHATSAPP_TOKEN_VERIFICACAO`); `POST /whatsapp/webhook` só aceita corpo assinado com o segredo do app (`X-Hub-Signature-256`, `WHATSAPP_SEGREDO_APP`), fora do CSRF (`App\Http\Controllers\WebhookWhatsApp`).
  - O webhook responde 200 na hora e põe cada mensagem na fila (tabela `jobs`, serviço `fila` do Compose). O id da mensagem fica em `whatsapp_recebidas`: reenvio da Meta não gera segunda resposta.
  - `App\Jobs\ResponderWhatsApp`: acha o usuário pelo telefone (`users.whatsapp`, cadastrado pelo dono em `/usuarios`; celular com ou sem o nono dígito), pergunta ao agente com o histórico e responde pela Cloud API (`App\Servicos\WhatsApp\ApiWhatsApp`). Número não cadastrado não recebe resposta (cada mensagem enviada tem custo). Só texto: áudio e imagem recebem um aviso.
  - A conversa é gravada como as do chat, com `conversas.canal = whatsapp`, e aparece marcada na lista lateral. Mensagens com menos de 12 h de intervalo continuam a mesma conversa.
  - Resposta: markdown convertido para a formatação do WhatsApp, com avisos e fonte (`FormatadorWhatsApp`). Com gráfico, o painel desenha um PNG da mesma spec (`App\Servicos\GraficoPng`, GD + fonte DejaVu) e manda como imagem, com o texto na legenda quando cabe (1.024 caracteres).
  - Só responde a quem escreveu (janela de 24 h da Meta); mensagens iniciadas pelo painel (resumo da manhã) ficam para depois, porque exigem modelo aprovado pela Meta.
- Renderiza gráficos com Chart.js (a partir da spec do agente).
- Não agenda a sincronização dos conectores: isso é do serviço `sincronizador`. O dashboard (issue #12) pode mostrar a última sincronização a partir da tabela `sincronizacoes`.
- **Não chama a Claude API**; fala só com o agente.

### `agente/` — Python + FastAPI
- Único componente que chama a Claude API.
- **Ferramentas prontas** (function calling) em `agente/ferramentas/`, registradas em `registro.py` (função + schema no formato `tools` da API do Claude):
  - `top_produtos(inicio, fim, limite, por, incluir_pendentes)`: ranking por quantidade ou faturamento;
  - `faturamento(inicio, fim, comparar, incluir_pendentes)`: total, vendas, ticket médio, dia a dia e comparação com o período anterior (mesma regra do dashboard, `Periodo.anterior`: mês até hoje contra os mesmos dias do mês anterior);
  - `estoque_baixo(limite)`: produtos ativos com quantidade ≤ mínimo, zerados primeiro;
  - `vendas_canceladas(inicio, fim, agrupar_por, limite)`: lista, valor perdido, taxa de cancelamento, motivo (de `extras`) e ranking por cliente/vendedor/canal/produto.
- Canceladas nunca entram em faturamento e rankings; pendentes só com `incluir_pendentes`. Períodos são inclusivos, no fuso do cliente.
- Contagens e somas são feitas no SQL antes do `LIMIT`. As ferramentas com lista limitada devolvem `total` (quantidade real) e `truncado`, para o agente dizer "mostrando 50 de 200".
- Toda ferramenta devolve o mesmo formato (`Resultado`): `dados`, `resumo`, `fonte` (tabelas, período, filtros), `grafico` (spec) e `avisos` (ex.: período sem vendas).
- Conexão em `agente/banco.py`: papel `copilot_agente`, transação só leitura, `statement_timeout` de 5 s.
- **Text-to-SQL como fallback**, com:
  - papel de banco `copilot_agente` (só SELECT, transação só leitura);
  - segunda barreira em `agente/ferramentas/sql_livre.py`: um parser (`sqlglot`) só aceita um único `SELECT`/`WITH ... SELECT` e recusa escrita em qualquer nível, `SELECT INTO`, `FOR UPDATE`, comentários e funções perigosas; o conteúdo de textos entre aspas não conta;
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
  - o mesmo produto em várias linhas da mesma venda vira um item só, com quantidade, valor, desconto e acréscimo somados; o relatório diz quantas linhas foram somadas. Entre arquivos diferentes não soma (exportações sobrepostas dobrariam a venda): vale o último, com aviso;
  - linha inválida é rejeitada sem derrubar o resto; o relatório lista inseridas, atualizadas e rejeitadas (linha e motivo);
  - formato dos números decidido por coluna, olhando todos os valores: brasileiro (`1.234,56`) ou americano (`1,234.56`). Só valores ambíguos (`1.234`): assume o brasileiro e registra um aviso (em `sincronizacoes.detalhes` e no log). Indícios dos dois formatos na mesma coluna: o arquivo inteiro é rejeitado. Números nativos do Excel entram como estão;
  - datas em `dd/mm/aaaa`, no fuso do cliente (padrão America/Sao_Paulo);
  - grava com o papel `copilot_conector` (nunca apaga).
- Sincronização periódica (`conectores/sincronizador.py`, serviço `sincronizador` no Compose): a cada `SINC_INTERVALO_MINUTOS` (padrão 15) calcula a assinatura das planilhas da pasta montada (`SINC_PASTA_HOST`, padrão `./dados`, fora do git). Se nada mudou, só atualiza `verificada_em`; se mudou, importa e grava uma linha em `sincronizacoes` (status, inseridas, atualizadas, rejeitadas e o relatório). Erros (pasta ausente, banco fora do ar) são registrados e a próxima rodada tenta de novo.

### Banco — Postgres
- Um banco por cliente (sem `tenant_id`).
- Tabelas de negócio: migrations SQL em `db/migrations/`, aplicadas por `db/migrar.py` (controle em `db_migracoes`).
- Tabelas do painel (users, sessions, cache, jobs): migrations do Laravel, aplicadas pelo entrypoint do painel a cada subida (`php artisan migrate --force`). Nenhuma migration do Laravel toca tabelas de negócio.
- Papéis: `copilot_agente` (só SELECT) e `copilot_conector` (SELECT, INSERT, UPDATE; sem DELETE nem DDL).
- Modelo do núcleo Detalhes em [modelo-dados.md](modelo-dados.md).

## Loop do agente (`agente/chat.py`)
1. Monta o prompt de sistema (`agente/prompt.py`): base do núcleo + data de hoje no fuso do cliente + complemento do cliente (`AGENTE_PROMPT_CLIENTE`, arquivo em `clientes/<nome>/`).
2. Chama a API do Claude (`AGENTE_MODELO`) com as ferramentas do registro.
3. Executa as ferramentas pedidas na conexão só leitura e devolve o resultado (ou o erro) ao Claude; repete até a resposta final ou `AGENTE_MAX_PASSOS`.
4. Devolve texto + gráfico (da última ferramenta com gráfico) + fontes + avisos + uso de tokens. O uso é registrado no log `agente.uso`.

Se o modelo parar no limite de tokens (`AGENTE_MAX_TOKENS`, padrão 8000; o raciocínio também consome), nenhuma chamada de ferramenta incompleta é executada e o texto parcial só sai com o aviso de que foi interrompido. Se o modelo recusar o pedido, o agente devolve uma recusa educada. Os dois casos aparecem em `avisos`.

Toda chamada ao Claude usa cache de prompt (`ephemeral`, 5 min, renovado a cada uso) com dois pontos: o fim do prompt de sistema, comum a todas as perguntas do dia, e o fim da requisição (automático), que reaproveita o histórico entre os passos do loop. No uso, `tokens_entrada` é só a entrada fora do cache; `tokens_cache_escrita` (cobrado ~1,25x) e `tokens_cache_leitura` (~0,05–0,1x) vêm à parte. Nada que mude a cada pergunta (hora, usuário) pode entrar no prompt de sistema, ou o cache deixa de funcionar.
- `consultar_sql` é a reserva para perguntas sem ferramenta pronta: só um SELECT/WITH, sem comandos proibidos, com LIMIT; cada uso vai para o log `agente.consulta_livre` (candidatas a virar ferramenta).

## Telemetria
- OpenTelemetry com atributos OpenInference (span `chat` → `claude` e `ferramenta.<nome>`), compatível com o Arize Phoenix.
- `OTEL_EXPORTER`: `none` (padrão), `console` ou `otlp` + `OTEL_EXPORTER_OTLP_ENDPOINT` (Phoenix: `http://phoenix:6006/v1/traces`).

## Evals (`evals/`)
- `dataset.json`: perguntas + o que se espera (ferramenta, argumentos, trechos da resposta, critério para o juiz). Formato portável para virar dataset do Phoenix.
- `avaliadores.py`: checagens exatas + juiz (outro chamado ao Claude, `EVALS_MODELO_JUIZ`).
- `make evals` roda contra a API real num banco temporário com `fixtures/semente_agente.sql`; meta ≥ 90%. Resultados em `evals/resultados/` (fora do git).

## Contrato painel → agente
- HTTP interno, autenticado por token. O agente **não fica exposto na internet**.
- `POST /chat`

```json
// requisição
{ "usuario": "...", "pergunta": "...", "historico": [{"papel": "usuario|assistente", "texto": "..."}] }

// resposta
{ "texto": "...", "grafico": { ... } | null, "fonte": [ ... ], "avisos": [ ... ], "ferramentas": [ ... ], "uso": { ... } }
// Header: Authorization: Bearer <AGENTE_TOKEN>. Erros: 401 token, 503 sem configuração, 502 falha da API, 422 pedido inválido.
```

## Gráficos
- O agente devolve uma spec JSON (`agente/ferramentas/base.py:grafico`): `tipo` (`barras` | `linha`), `eixos` (`x`, `y`), `series` e `dados` (`[{"rotulo": ..., "<serie>": número}]`).
- Quem renderiza é o painel (Chart.js 4, arquivo local em `painel/public/vendor/chartjs/`, sem build de front-end nem CDN):
  - `App\Servicos\GraficoChartJs` converte a spec (nomes legíveis, datas em dd/mm, moeda para faturamento/valores, cores na ordem fixa da paleta validada, barras horizontais a partir de 9 itens); spec que não dá para desenhar vira um aviso na mensagem.
  - O layout desenha com Alpine (`graficoChat`); cada gráfico vem com a tabela "Ver dados" (acessibilidade e cores claras abaixo de 3:1 no fundo branco).
- O dashboard **não usa IA**: consulta o banco com SQL direto.

## Hospedagem (MVP)
- Por cliente: um servidor (VPS ou servidor do próprio cliente) com Docker Compose rodando núcleo + configuração do cliente.
- Com WhatsApp, o painel precisa de um endereço HTTPS público para o webhook da Meta (`https://<domínio>/whatsapp/webhook`).
