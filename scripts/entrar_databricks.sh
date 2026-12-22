#!/bin/sh
# Faz o login no Databricks pelo navegador, salva o login para as cargas automáticas
# e já roda uma carga completa.
#
# Antes: PuTTY com o túnel da porta 8020 (Connection > SSH > Tunnels: 8020 -> localhost:8020).
# Uso:   sh scripts/entrar_databricks.sh
# Quando aparecer "Opening https://...", copie o endereço inteiro e abra no navegador da sua máquina.
cd "$(dirname "$0")/.." || exit 1
mkdir -p credenciais && chmod 700 credenciais
if [ -n "$(sudo docker ps -q --filter name=sincronizacao-run)" ]; then
  echo "Já existe uma sincronização rodando. Espere terminar (sudo docker ps) e tente de novo."
  echo "Se ela estiver parada esperando um login antigo: sudo docker rm -f \$(sudo docker ps -q --filter name=sincronizacao-run)"
  exit 1
fi
exec sudo docker compose run --rm -p 127.0.0.1:8020:8020 sincronizacao \
     python sincronizacao/sincronizar.py --entrar --forcar
