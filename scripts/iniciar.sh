#!/bin/sh
# Ponto de entrada do container: prepara os segredos do login e executa o comando pedido.
python /app/scripts/gerar_segredos.py
exec "$@"
