#!/bin/sh
# Procura vulnerabilidades conhecidas nas bibliotecas do projeto (base pública do PyPI/OSV).
# Roda no pipeline: se aparecer falha nova, o build quebra e a versão não sobe.
#
# Exceções aceitas (revisar a cada versão; tirar assim que houver correção):
#   CVE-2026-137940 (Pillow, ImageMath com TIFF montado de propósito). Pillow vem junto com
#   o Streamlit e a ReportLab; a plataforma não recebe imagens de usuários nem usa ImageMath.
#   Ainda sem versão corrigida em 22/12/2026.
set -e
cd "$(dirname "$0")/.."
pip-audit -r requirements.txt --progress-spinner off \
  --ignore-vuln CVE-2026-137940
