#!/bin/sh
# Cria (ou troca a senha de) "leitura_bi": usuário SÓ DE LEITURA para o Power BI.
# Vê os mesmos dados que a plataforma (contabil, educacao), continua vendo depois de cada carga
# e não enxerga o schema "acesso" (usuários, e-mails, registro de logins).
# A senha é gerada aqui e mostrada UMA vez: entregue em particular, nunca por chat.
set -eu
cd "$(dirname "$0")/.."
SENHA=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-28)
sh scripts/psql.sh -v ON_ERROR_STOP=1 -v senha="$SENHA" <<'SQL'
SELECT format('CREATE ROLE leitura_bi LOGIN PASSWORD %L', :'senha')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leitura_bi') \gexec
SELECT format('ALTER ROLE leitura_bi LOGIN PASSWORD %L', :'senha') \gexec
GRANT leitura_plataforma TO leitura_bi;
ALTER ROLE leitura_bi SET default_transaction_read_only = on;
ALTER ROLE leitura_bi SET statement_timeout = '300s';
SQL
echo ""
echo "Usuário: leitura_bi"
echo "Senha:   $SENHA"
echo "(anote agora; ela não fica salva em nenhum lugar)"
