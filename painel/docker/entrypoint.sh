#!/bin/sh
set -e
# Dependências e chave da aplicação na primeira subida (código montado do host).
[ -f vendor/autoload.php ] || composer install --no-interaction --prefer-dist
[ -f .env ] || { cp .env.example .env; php artisan key:generate --force; }
# Tabelas do painel (users, cache, jobs): sem elas não há login nem painel:usuario.
# Idempotente; o Postgres já está saudável (depends_on). Tabelas de negócio são do db/migrar.py.
php artisan migrate --force --no-interaction
exec "$@"
