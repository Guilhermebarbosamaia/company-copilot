#!/bin/sh
set -e
# Dependências e chave da aplicação na primeira subida (código montado do host).
[ -f vendor/autoload.php ] || composer install --no-interaction --prefer-dist
[ -f .env ] || { cp .env.example .env; php artisan key:generate --force; }
exec "$@"
