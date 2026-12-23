#!/bin/sh
# Monta a imagem da plataforma e procura vulnerabilidades ALTAS e CRÍTICAS com correção disponível
# (sistema operacional e bibliotecas), com o Trivy, da Aqua Security (open source, Apache 2.0).
# Roda nos pipelines. Versão fixa: atualizar com cuidado, conferindo a publicação oficial.
set -e
cd "$(dirname "$0")/.."
TRIVY="aquasec/trivy:0.58.1"
docker build -q -t plataforma-auditoria:ci . > /dev/null
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock "$TRIVY" image \
  --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 --no-progress \
  plataforma-auditoria:ci
