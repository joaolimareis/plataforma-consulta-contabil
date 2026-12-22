#!/bin/sh
# Roda automaticamente UMA VEZ, na primeira vez que o banco sobe.
set -e
psql -v ON_ERROR_STOP=1 -v senha="$ACESSO_SENHA" --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -f /migracoes/0003_controle_de_acesso.sql
