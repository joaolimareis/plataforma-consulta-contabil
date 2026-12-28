#!/bin/sh
# Roda automaticamente UMA VEZ, na primeira vez que o banco sobe (depois da 04).
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -f /migracoes/0006_pedido_cancelado.sql
