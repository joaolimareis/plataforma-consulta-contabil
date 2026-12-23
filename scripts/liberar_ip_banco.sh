#!/bin/sh
# Define QUAIS máquinas da rede podem entrar no banco, e só com o usuário leitura_bi.
# Qualquer outra conexão vinda da rede interna (10.x, 172.16-31.x fora do Docker, 192.168.x)
# é recusada, inclusive com o usuário administrador. A plataforma e a carga (rede do Docker) seguem normais.
#
#   sh scripts/liberar_ip_banco.sh 10.0.0.25 10.0.0.31   -> só essas máquinas
#   sh scripts/liberar_ip_banco.sh                        -> ninguém de fora (fecha)
set -eu
cd "$(dirname "$0")/.."
for ip in "$@"; do
  echo "$ip" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}$' || { echo "IP inválido: $ip"; exit 1; }
done
REGRAS=""
for ip in "$@"; do REGRAS="${REGRAS}host all leitura_bi ${ip}/32 scram-sha-256
"; done
sudo docker compose exec -T -e REGRAS="$REGRAS" banco sh -eu -c '
  REDE_DOCKER=$(hostname -i | awk "{print \$1}")
  case "$REDE_DOCKER" in 10.*|192.168.*) echo "A rede do Docker ($REDE_DOCKER) cai na faixa bloqueada; nada foi alterado."; exit 1;; esac
  ARQ="$PGDATA/pg_hba.conf"
  [ -f "$ARQ.original" ] || cp "$ARQ" "$ARQ.original"
  { echo "# --- inicio: liberar_ip_banco.sh (não editar à mão) ---"
    printf "%s" "$REGRAS"
    echo "host all all 10.0.0.0/8 reject"
    echo "host all all 192.168.0.0/16 reject"
    echo "# --- fim: liberar_ip_banco.sh ---"
    sed "/# --- inicio: liberar_ip_banco.sh/,/# --- fim: liberar_ip_banco.sh ---/d" "$ARQ"
  } > "$ARQ.novo"
  mv "$ARQ.novo" "$ARQ"
  chown postgres:postgres "$ARQ"; chmod 600 "$ARQ"
'
sh scripts/psql.sh -c "SELECT pg_reload_conf();" -c "SELECT line_number, type, user_name, address, auth_method, error FROM pg_hba_file_rules ORDER BY line_number LIMIT 8;"
