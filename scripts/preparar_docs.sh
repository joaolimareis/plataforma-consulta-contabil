#!/bin/sh
# Prepara o site da documentação para funcionar SEM internet (o artefato que vai para o TI):
# baixa o Mermaid (diagramas) do registro do npm, numa versão fixa, para docs/javascripts/.
# O arquivo fica fora do Git. Sem ele, o site usa a cópia da internet (serve para a prévia local).
set -e
cd "$(dirname "$0")/.."
VERSAO="11.17.2"
DESTINO="docs/javascripts/mermaid.min.js"
[ -f "$DESTINO" ] && exit 0
TMP=$(mktemp -d)
(cd "$TMP" && npm pack "mermaid@$VERSAO" --silent > /dev/null && tar xzf mermaid-*.tgz)
mkdir -p docs/javascripts
cp "$TMP/package/dist/mermaid.min.js" "$DESTINO"
rm -rf "$TMP"
echo "Mermaid $VERSAO em $DESTINO"
