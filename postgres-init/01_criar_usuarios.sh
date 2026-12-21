#!/bin/sh
# Roda automaticamente UMA VEZ, na primeira vez que o banco sobe.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE SCHEMA IF NOT EXISTS contabil;
CREATE SCHEMA IF NOT EXISTS plataforma;

-- Usuário da plataforma (e da IA, no futuro): SOMENTE LEITURA
CREATE ROLE leitura_plataforma LOGIN PASSWORD '${LEITURA_SENHA}';
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO leitura_plataforma;
GRANT USAGE ON SCHEMA contabil, plataforma TO leitura_plataforma;
ALTER ROLE leitura_plataforma SET default_transaction_read_only = on;
ALTER ROLE leitura_plataforma SET statement_timeout = '60s';
SQL
