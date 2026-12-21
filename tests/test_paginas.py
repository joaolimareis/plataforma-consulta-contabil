"""Abre cada tela com dados de exemplo e confere filtros e restrição de entidades (precisa de POSTGRES_TESTE_URL)."""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parents[1]
PAGINAS = [
    "app.py",
    "paginas/painel.py",
    "paginas/balancete.py",
    "paginas/razao.py",
    "paginas/orcado_realizado.py",
    "paginas/explorador.py",
    "paginas/dicionario.py",
    "paginas/assistente.py",
]


@pytest.fixture
def abrir(banco_exemplo, monkeypatch):
    from core import db

    monkeypatch.setenv("POSTGRES_URL", banco_exemplo.replace("postgresql://", "postgresql+psycopg://", 1))
    db.engine.clear()
    db.consultar.clear()

    def _abrir(pagina):
        at = AppTest.from_file(str(RAIZ / pagina), default_timeout=90)
        at.run()
        assert not at.exception, at.exception[0].value
        return at

    return _abrir


@pytest.mark.parametrize("pagina", PAGINAS)
def test_pagina_abre_sem_erro(abrir, pagina):
    abrir(pagina)


def test_so_entidades_permitidas(abrir):
    at = abrir("paginas/painel.py")
    opcoes = at.selectbox(key="entidade").options
    assert [o.split(" ")[0] for o in opcoes] == ["1001", "1002"]
    at = abrir("paginas/explorador.py")
    at.selectbox[0].set_value("contabil.dimentidade").run()
    assert set(at.dataframe[0].value.iloc[:, 0]) == {"1001", "1002"}


def test_filtros_do_razao(abrir):
    at = abrir("paginas/razao.py")
    at.date_input[0].set_value((date(2000, 1, 1), date(2100, 1, 1))).run()
    at.multiselect(key="raz_tl").set_value(["PG"]).run()
    assert set(at.dataframe[0].value["Tipo"]) == {"PG"}
    at.selectbox(key="raz_nat").set_value("Só créditos").run()
    assert (at.dataframe[0].value["Valor"] < 0).all()


def test_departamento_por_prefixo_e_exclusao(abrir):
    at = abrir("paginas/painel.py")
    at.text_input(key="painel_dprefixo").set_value("8").run()
    at.multiselect(key="painel_dexc").set_value(["1001|8012"]).run()
    por_departamento = next(d.value for d in at.dataframe if "Departamento" in d.value.columns)
    codigos = set(por_departamento["Código"])
    assert codigos and all(c.startswith("8") for c in codigos) and "8012" not in codigos
