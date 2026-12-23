"""Docs-as-Code: a documentação acompanha o código e não carrega dados da instituição."""

import re
from pathlib import Path

from core import __version__

RAIZ = Path(__file__).resolve().parents[1]
PROIBIDOS = ("faama", "adventista", "aasi", "5124", "5112", "zz_silver", "7edu", "10.227.", "iatec")


def test_changelog_tem_a_versao_atual():
    texto = (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{__version__}]" in texto, f"Falta a entrada da versão {__version__} no CHANGELOG.md"


def test_toda_pagina_esta_no_menu():
    menu = (RAIZ / "mkdocs.yml").read_text(encoding="utf-8")
    for pagina in (RAIZ / "docs").glob("*.md"):
        assert re.search(rf":\s*{re.escape(pagina.name)}\s*$", menu, re.M), f"{pagina.name} fora do nav do mkdocs.yml"


def test_documentacao_sem_dados_da_instituicao():
    arquivos = [*(RAIZ / "docs").glob("*.md"), RAIZ / "README.md", RAIZ / "CHANGELOG.md", RAIZ / "mkdocs.yml"]
    for arquivo in arquivos:
        texto = arquivo.read_text(encoding="utf-8").lower()
        for proibido in PROIBIDOS:
            assert proibido not in texto, f"'{proibido}' em {arquivo.name}"
