COMPOSE ?= docker compose

# Lê DB_DATABASE, DB_USERNAME e DB_PASSWORD do .env para montar a URL do banco.
-include .env
DB_URL_DOCKER = postgresql://$(DB_USERNAME):$(DB_PASSWORD)@postgres:5432/$(DB_DATABASE)
# Exportadas para o shell: os comandos usam $DB_URL_DOCKER e -e NOME (sem valor), então o make
# mostra o comando sem imprimir as senhas.
export DB_URL_DOCKER AGENTE_DB_PASSWORD CONECTOR_DB_PASSWORD

.PHONY: up migrar importar-exemplo evals verify

up:
	$(COMPOSE) up -d --build --wait

# Aplica as migrations de negócio pendentes (db/migrations/*.sql).
migrar: up
	$(COMPOSE) exec -T -e DATABASE_URL="$$DB_URL_DOCKER" \
		-e AGENTE_DB_PASSWORD -e CONECTOR_DB_PASSWORD \
		agente python db/migrar.py

# Importa as planilhas fictícias de fixtures/planilha_exemplo (rode make migrar antes).
importar-exemplo: up
	$(COMPOSE) exec -T -e DATABASE_URL="$$DB_URL_DOCKER" agente python -m conectores.planilha fixtures/planilha_exemplo

# Evals: chamam a API do Claude DE VERDADE (custo). Usam ANTHROPIC_API_KEY do .env e um banco temporário.
# Exemplos: make evals | make evals ARGS="--modelo claude-sonnet-5-5" | make evals ARGS="--casos data_ontem,sem_vendas"
evals: up
	$(COMPOSE) exec -T -e DATABASE_URL="$$DB_URL_DOCKER" agente python -m evals.rodar $(ARGS)

# Para no primeiro conjunto de testes que falhar (código de saída != 0).
# Os testes Python rodam com ANTHROPIC_API_KEY vazia: usam mock da Claude API.
# tests/db e os testes dos conectores criam e apagam bancos temporários; não tocam no banco de trabalho.
# Hooks e regras de estrutura rodam no host (leem arquivos do repositório inteiro).
verify: up
	$(COMPOSE) exec -T painel php artisan test
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= -e DATABASE_URL="$$DB_URL_DOCKER" agente pytest
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= -e DATABASE_URL="$$DB_URL_DOCKER" agente pytest tests/db
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= -e DATABASE_URL="$$DB_URL_DOCKER" agente pytest evals/
	ANTHROPIC_API_KEY= python3 -m pytest tests/hooks tests/estrutura
