#!/bin/sh
# Atende o botão "Buscar dados novos" da plataforma. Roda pelo cron a cada 5 minutos;
# sem pedido pendente, termina em segundos sem ligar o Databricks.
cd "$(dirname "$0")/.." || exit 1
BANCO_NOME=$(grep -E '^BANCO_NOME=' .env 2>/dev/null | cut -d= -f2-)
BANCO_ADMIN=$(grep -E '^BANCO_ADMIN=' .env 2>/dev/null | cut -d= -f2-)
N=$(docker compose exec -T banco psql -U "${BANCO_ADMIN:-admin_contabil}" -d "${BANCO_NOME:-contabil}" -tAc \
    "SELECT count(*) FROM acesso.pedidos_carga WHERE situacao = 'pendente'" 2>/dev/null)
[ "${N:-0}" -gt 0 ] 2>/dev/null || exit 0
exec docker compose run --rm sincronizacao python sincronizacao/sincronizar.py --pedidos
