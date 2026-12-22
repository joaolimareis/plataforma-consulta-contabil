"""Abre cada tela com dados de exemplo e confere filtros e restrição de entidades (precisa de POSTGRES_TESTE_URL)."""

from datetime import date, datetime
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parents[1]
USUARIO_TESTE = {
    "email": "dev@local",
    "nome": "Teste",
    "perfil": "admin",
    "metodo": "dev",
    "trocar_senha": False,
    "desde": datetime.now(),
}
PAGINAS = [
    "app.py",
    "paginas/painel.py",
    "paginas/balancete.py",
    "paginas/razao.py",
    "paginas/orcado_realizado.py",
    "paginas/explorador.py",
    "paginas/dicionario.py",
    "paginas/assistente.py",
    "paginas/usuarios.py",
    "paginas/minha_conta.py",
    "paginas/matriculas.py",
    "paginas/inadimplencia.py",
]


@pytest.fixture
def abrir(banco_com_acesso, monkeypatch):
    from core import auth, db

    monkeypatch.setenv("POSTGRES_URL", banco_com_acesso.replace("postgresql://", "postgresql+psycopg://", 1))
    monkeypatch.delenv("POSTGRES_URL_ACESSO", raising=False)
    monkeypatch.setenv("LOGIN_DESATIVADO", "sim")  # aqui o foco são as telas, não o login
    db.engine.clear()
    db.consultar.clear()
    auth._engine.clear()

    def _abrir(pagina):
        at = AppTest.from_file(str(RAIZ / pagina), default_timeout=90)
        at.session_state["usuario"] = USUARIO_TESTE  # telas abertas direto, sem passar pelo app.py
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


def test_aviso_de_login_vencido_so_para_admin(abrir, banco_com_acesso):
    import psycopg

    with psycopg.connect(banco_com_acesso) as c:
        c.execute(
            """INSERT INTO plataforma.log_copia (copiado_em, tabelas, linhas, segundos, status, erro)
               VALUES (now() + interval '1 minute', 0, 0, 1, 'LOGIN_VENCIDO', 'venceu')"""
        )
    at = abrir("app.py")
    assert any("login salvo do Databricks venceu" in w.value for w in at.warning)

    comum = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=90)
    comum.session_state["usuario"] = {**USUARIO_TESTE, "perfil": "usuario"}
    comum.run()
    assert not any("Databricks" in w.value for w in comum.warning)
