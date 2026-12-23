"""Hook do MkDocs: coloca a versão da plataforma (core/__init__.py) e a data na capa do PDF e no título."""

import re
from datetime import datetime
from pathlib import Path


def on_config(config, **kwargs):
    texto = (Path(__file__).resolve().parents[1] / "core" / "__init__.py").read_text(encoding="utf-8")
    versao = re.search(r'__version__\s*=\s*"([^"]+)"', texto).group(1)
    config.extra["versao"] = versao
    config.extra["gerado_em"] = f"{datetime.now():%d/%m/%Y}"
    config.site_name = f"{config.site_name} · v{versao}"
    return config
