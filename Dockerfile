# Gêmeo Digital Urbano do Campus — imagens de todos os serviços.
#
# Dois alvos finais:
#   servicos  Python 3.12: Campus Domain (G1), ingestão e publicador (G3), catálogo (G4).
#             O comando de cada serviço é definido no docker-compose.yml.
#   web       PHP 8.3: interface do G5 (Twig, Bootstrap, Leaflet) e proxy /api/*.
#
#   docker build --target servicos -t gemeo-campus/servicos .
#   docker build --target web -t gemeo-campus/web .

# ---------------------------------------------------------------- Python
FROM python:3.12-slim AS python-deps
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
RUN python -m venv /opt/venv
COPY requirements.txt /tmp/requirements.txt
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt

FROM python:3.12-slim AS servicos
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    INGESTAO_DB=/data/campus.sqlite3
# Usuário sem privilégios; /data guarda o SQLite da ingestão (volume no compose).
RUN groupadd --system --gid 10001 campus \
    && useradd --system --uid 10001 --gid 10001 --home-dir /app --shell /usr/sbin/nologin campus \
    && mkdir -p /data \
    && chown 10001:10001 /data
WORKDIR /app
COPY --from=python-deps /opt/venv /opt/venv
COPY campus_domain/ campus_domain/
COPY campus_armazenamento/ campus_armazenamento/
COPY campus_ingestao/ campus_ingestao/
COPY campus_catalog/ campus_catalog/
COPY schemas/ schemas/
COPY examples/ examples/
COPY openapi/ openapi/
USER 10001:10001
EXPOSE 8001 8003 8004
CMD ["python", "-m", "campus_domain.servico", "--porta", "8001"]

# ---------------------------------------------------------------- Web (G5)
FROM node:20-alpine AS web-assets
WORKDIR /app
COPY package.json ./
COPY scripts ./scripts
# o postinstall copia as bibliotecas para /app/public/lib
RUN npm install --no-audit --no-fund

FROM composer:2 AS web-deps
WORKDIR /app
COPY composer.json ./
RUN composer install --no-dev --optimize-autoloader --no-interaction

FROM php:8.3-cli-alpine AS web
WORKDIR /app
COPY composer.json ./
COPY public ./public
COPY src ./src
COPY templates ./templates
COPY schemas/vocab ./schemas/vocab
COPY --from=web-deps /app/vendor ./vendor
COPY --from=web-assets /app/public/lib ./public/lib
# www-data (uid/gid 82 na imagem Alpine do PHP)
USER 82:82
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"]
# public/index.php também é o roteador: serve estáticos e encaminha /api/* aos serviços.
CMD ["php", "-S", "0.0.0.0:8080", "-t", "public", "public/index.php"]
