#!/bin/sh
# Cópia diária do banco da plataforma (formato do pg_dump, compactado). Guarda os últimos 7 dias.
# Roda como root pelo cron (veja instalacao/crontab.txt). Os arquivos têm dados: ficam em backups/,
# só o root lê (pasta 700, arquivos 600), fora do Git e da imagem Docker.
#
# Restaurar (sobrescreve o banco atual; pare a plataforma antes):
#   sudo docker compose stop plataforma
#   sudo docker compose exec -T banco pg_restore -U <BANCO_ADMIN> -d <BANCO_NOME> --clean --if-exists < backups/ARQUIVO.dump
#   sudo docker compose start plataforma
#
# Importante: uma cópia no mesmo servidor protege contra erro e dado corrompido, não contra perda do
# disco. Peça ao TI para copiar a pasta backups/ para outro lugar (ex.: o backup do próprio servidor).
set -eu
cd "$(dirname "$0")/.."
BANCO_NOME=$(grep -E '^BANCO_NOME=' .env | cut -d= -f2-)
BANCO_ADMIN=$(grep -E '^BANCO_ADMIN=' .env | cut -d= -f2-)
umask 077
mkdir -p backups
chmod 700 backups
ARQUIVO="backups/banco_$(date +%Y%m%d_%H%M).dump"
docker compose exec -T banco pg_dump -U "$BANCO_ADMIN" -d "$BANCO_NOME" -Fc > "$ARQUIVO.tmp"
mv "$ARQUIVO.tmp" "$ARQUIVO"
chmod 600 "$ARQUIVO"
# Mantém só os 7 mais recentes
ls -1t backups/banco_*.dump | tail -n +8 | xargs -r rm -f
echo "$(date '+%Y-%m-%d %H:%M') backup: $ARQUIVO ($(du -h "$ARQUIVO" | cut -f1))"
