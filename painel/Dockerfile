FROM php:8.6-cli

# GD com FreeType e a fonte DejaVu: gráficos em PNG para o WhatsApp (App\Servicos\GraficoPng).
# mbstring (Laravel e PHPUnit): a imagem do PHP 8.6 não traz mais embutida; precisa da libonig.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq-dev unzip git curl libpng-dev libfreetype6-dev fonts-dejavu-core libonig-dev \
    && docker-php-ext-configure gd --with-freetype \
    && docker-php-ext-install pdo_pgsql gd mbstring \
    && rm -rf /var/lib/apt/lists/*

COPY --from=composer:2 /usr/bin/composer /usr/bin/composer
ENV COMPOSER_HOME=/tmp/composer

WORKDIR /app
COPY . .

ENTRYPOINT ["/app/docker/entrypoint.sh"]
# --no-reload: sem ele o artisan serve descarta as variáveis vindas do docker-compose.
CMD ["php", "artisan", "serve", "--host=0.0.0.0", "--port=8000", "--no-reload"]
