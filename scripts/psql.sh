#!/bin/sh
# Abre o banco da plataforma (ou executa um arquivo .sql) usando os nomes do .env.
#   ./scripts/psql.sh                         -> terminal interativo do PostgreSQL
#   ./scripts/psql.sh < scripts/migracoes/X   -> executa um arquivo
#   ./scripts/psql.sh -c "SELECT 1"           -> executa um comando
cd "$(dirname "$0")/.." || exit 1
BANCO_NOME=$(grep -E '^BANCO_NOME=' .env 2>/dev/null | cut -d= -f2-)
BANCO_ADMIN=$(grep -E '^BANCO_ADMIN=' .env 2>/dev/null | cut -d= -f2-)
if [ -t 0 ] && [ $# -eq 0 ]; then TTY=""; else TTY="-T"; fi
exec sudo docker compose exec $TTY banco psql -U "${BANCO_ADMIN:-admin_contabil}" -d "${BANCO_NOME:-contabil}" "$@"
