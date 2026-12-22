#!/bin/sh
# Roda automaticamente UMA VEZ, na primeira vez que o banco sobe (depois da 02).
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -f /migracoes/0004_pedidos_de_carga.sql
