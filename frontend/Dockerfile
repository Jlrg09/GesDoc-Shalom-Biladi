FROM composer:2 AS dependencies
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-interaction --prefer-dist --optimize-autoloader

FROM php:8.2-apache-trixie
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends --only-upgrade \
        libc6 libc-bin openssl libssl3t64 \
    && rm -rf /var/lib/apt/lists/*
RUN cpan CPAN::Meta::YAML \
    && perl -MCPAN::Meta::YAML -e 'die "CPAN::Meta::YAML is still vulnerable\n" if CPAN::Meta::YAML->VERSION < 0.021'
COPY apache-gesdoc.conf /etc/apache2/conf-available/gesdoc.conf
COPY php-upload-limits.ini /usr/local/etc/php/conf.d/zz-upload-limits.ini
COPY . /var/www/html/
COPY --from=dependencies /app/vendor /var/www/html/vendor
RUN a2enmod rewrite && a2enconf gesdoc && chown -R www-data:www-data /var/www/html
EXPOSE 80
