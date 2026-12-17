COMPOSE ?= docker compose
# No Windows o Python do host costuma se chamar "python"; no Linux/CI, "python3".
ifeq ($(OS),Windows_NT)
PYTHON ?= python
else
PYTHON ?= python3
endif

# Lê DB_DATABASE, DB_USERNAME e DB_PASSWORD do .env para montar a URL do banco.
-include .env
# Exportadas para o ambiente dos comandos: as receitas usam -e NOME (sem valor), e o docker compose
# copia o valor do ambiente. Assim o make mostra o comando sem imprimir as senhas, e funciona tanto
# com sh (Linux/CI) quanto com cmd.exe (make no Windows), porque nenhum shell precisa expandir $VAR.
export DATABASE_URL = postgresql://$(DB_USERNAME):$(DB_PASSWORD)@postgres:5432/$(DB_DATABASE)
export AGENTE_DB_PASSWORD CONECTOR_DB_PASSWORD

.PHONY: up migrar importar-exemplo demo demo-planilhas demo-supermercado evals verify testes-host

up:
	$(COMPOSE) up -d --build --wait

# Aplica as migrations de negócio pendentes (db/migrations/*.sql).
migrar: up
	$(COMPOSE) exec -T -e DATABASE_URL -e AGENTE_DB_PASSWORD -e CONECTOR_DB_PASSWORD agente python db/migrar.py

# Importa as planilhas fictícias de fixtures/planilha_exemplo (rode make migrar antes).
importar-exemplo: up
	$(COMPOSE) exec -T -e DATABASE_URL agente python -m conectores.planilha fixtures/planilha_exemplo

# Dados de demonstração (loja fictícia, 6 meses até hoje). Rode make migrar antes.
# make demo: gera e importa no banco | make demo-planilhas: só gera as planilhas em ./dados (para mostrar a importação)
# Opções: make demo DEMO_ARGS="--ate 2026-12-10 --meses 6 --semente 7"
demo: up
	$(COMPOSE) exec -T -e DATABASE_URL agente sh -c "python -m conectores.demo --saida /tmp/demo $(DEMO_ARGS) && python -m conectores.planilha /tmp/demo"

demo-planilhas:
	$(COMPOSE) run --rm -T -v "$(CURDIR)/dados:/saida" agente python -m conectores.demo --saida /saida $(DEMO_ARGS)

# Supermercado fictício (14 meses até hoje) num banco próprio: cria, migra e importa. Ver clientes/supermercado-demo/LEIAME.md
# Opções: make demo-supermercado DEMO_ARGS="--ate 2026-12-17 --cupons-por-dia 60" SUPER_BANCO=outro_nome
SUPER_BANCO ?= supermercado_demo
demo-supermercado: up
	$(COMPOSE) exec -T -e DATABASE_URL -e AGENTE_DB_PASSWORD -e CONECTOR_DB_PASSWORD agente python -m conectores.demo_supermercado --saida /tmp/supermercado --banco $(SUPER_BANCO) $(DEMO_ARGS)

# Evals: chamam a API do Claude DE VERDADE (custo). Usam ANTHROPIC_API_KEY do .env e um banco temporário.
# Exemplos: make evals | make evals ARGS="--modelo claude-sonnet-5-5" | make evals ARGS="--casos data_ontem,sem_vendas"
evals: up
	$(COMPOSE) exec -T -e DATABASE_URL agente python -m evals.rodar $(ARGS)

# Para no primeiro conjunto de testes que falhar (código de saída != 0).
# Os testes Python rodam com ANTHROPIC_API_KEY vazia: usam mock da Claude API.
# tests/db e os testes dos conectores criam e apagam bancos temporários; não tocam no banco de trabalho.
# Hooks e regras de estrutura rodam no host (leem arquivos do repositório inteiro).
verify: up
	$(COMPOSE) exec -T painel php artisan test
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= -e DATABASE_URL agente pytest
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= -e DATABASE_URL agente pytest tests/db
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= -e DATABASE_URL agente pytest evals/
	$(MAKE) --no-print-directory testes-host
	git rev-parse HEAD > .verify-ok

# Esvazia ANTHROPIC_API_KEY só para esta receita (sem a sintaxe NOME= cmd, que o cmd.exe não entende).
# Fica num alvo sem pré-requisitos para não afetar o docker compose up.
testes-host: export ANTHROPIC_API_KEY :=
testes-host:
	$(PYTHON) -m pytest tests/hooks tests/estrutura
