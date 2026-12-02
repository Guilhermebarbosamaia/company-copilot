COMPOSE ?= docker compose

.PHONY: up verify

up:
	$(COMPOSE) up -d --build --wait

# Para no primeiro conjunto de testes que falhar (código de saída != 0).
# Os testes Python rodam com ANTHROPIC_API_KEY vazia: usam mock da Claude API.
# Os hooks rodam no host (são do Claude Code), então seus testes também.
verify: up
	$(COMPOSE) exec -T painel php artisan test
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= agente pytest
	$(COMPOSE) exec -T -e ANTHROPIC_API_KEY= agente pytest evals/
	ANTHROPIC_API_KEY= python3 -m pytest tests/hooks
