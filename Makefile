COMPOSE ?= docker compose

# Lê DB_DATABASE, DB_USERNAME e DB_PASSWORD do .env para montar a URL do banco.
-include .env
DB_URL_DOCKER = postgresql://$(DB_USERNAME):$(DB_PASSWORD)@postgres:5432/$(DB_DATABASE)

.PHONY: up migrar verify

up:
	$(COMPOSE) up -d --build --wait

# Aplica as migrations de negócio pendentes (db/migrations/*.sql).
migrar: up
	$(COMPOSE) exec -T -e DATABASE_URL=$(DB_URL_DOCKER) \
		-e AGENTE_DB_PASSWORD=$(AGENTE_DB_PASSWORD) -e CONECTOR_DB_PASSWORD=$(CONECTOR_DB_PASSWORD) \
		agente python db/migrar.py

# Para no primeiro conjunto de testes que falhar (código de saída != 0).
# Os testes Python rodam com ANTHROPIC_API_KEY vazia: usam mock da Claude API.
# tests/db cria e apaga bancos temporários; não toca no banco de trabalho.
# Hooks e regras de estrutura rodam no host (leem arquivos do repositório inteiro).
verify: up
	$(COMPOSE) exec -T painel php artisan test
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= agente pytest
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= -e DATABASE_URL=$(DB_URL_DOCKER) agente pytest tests/db
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= agente pytest evals/
	ANTHROPIC_API_KEY= python3 -m pytest tests/hooks tests/estrutura
