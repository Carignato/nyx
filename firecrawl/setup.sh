#!/usr/bin/env bash
# Instala o Firecrawl local usando o Obscura como navegador. Rode dentro do WSL:
#   bash setup.sh
set -euo pipefail
aqui="$(cd "$(dirname "$0")" && pwd)"
destino="$HOME/firecrawl"
commit=73aea360cd271c5b55a24634995c277a61e6a2b9

if [ -e "$destino" ]; then
  echo "$destino já existe; mantido como está, nada foi alterado."
  exit 0
fi

git init -q "$destino"
cd "$destino"
git remote add origin https://github.com/firecrawl/firecrawl
git fetch -q --depth 1 origin "$commit"
git checkout -q FETCH_HEAD
git apply "$aqui/obscura.patch"
cp "$aqui/docker-compose.override.yaml" .

(
  umask 077
  cat > .env <<ENV
PORT=3002
POSTGRES_PASSWORD=$(openssl rand -hex 24)
BULL_AUTH_KEY=$(openssl rand -hex 32)
NUM_WORKERS_PER_QUEUE=4
CRAWL_CONCURRENT_REQUESTS=5
MAX_CONCURRENT_JOBS=3
BROWSER_POOL_SIZE=3
BLOCK_MEDIA=TRUE
ENV
)

docker compose pull -q --ignore-buildable
docker compose build -q playwright-service
echo "Instalado em $destino. No Windows, use firecrawl-start.cmd."
