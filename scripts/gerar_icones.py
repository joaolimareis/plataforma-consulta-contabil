"""Gera o ícone da aba e o logotipo das exportações a partir da imagem da instituição.

Uso (no servidor ou no PC, com Pillow instalado):
    python scripts/gerar_icones.py caminho/da/logo.png

Cria assets/favicon.png (128 px) e assets/logo.png (256 px). A pasta assets/ fica fora do Git:
a marca da instituição não vai para o repositório público.
"""

import sys
from pathlib import Path

from PIL import Image

if len(sys.argv) != 2:
    sys.exit(__doc__)
destino = Path(__file__).resolve().parents[1] / "assets"
destino.mkdir(exist_ok=True)
imagem = Image.open(sys.argv[1]).convert("RGBA")
lado = max(imagem.size)
quadrado = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
quadrado.paste(imagem, ((lado - imagem.width) // 2, (lado - imagem.height) // 2))
quadrado.resize((128, 128), Image.LANCZOS).save(destino / "favicon.png")
quadrado.resize((256, 256), Image.LANCZOS).save(destino / "logo.png")
print(f"Criados {destino / 'favicon.png'} e {destino / 'logo.png'}")
