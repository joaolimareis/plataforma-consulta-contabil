"""Fluxo de login com senha, bloqueio e troca obrigatória (precisa de POSTGRES_TESTE_URL)."""

from pathlib import Path

import psycopg
import pytest
from streamlit.testing.v1 import AppTest

from core import auth

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def ambiente(banco_com_acesso, monkeypatch):
    from core import db

    url = banco_com_acesso.replace("postgresql://", "postgresql+psycopg://", 1)
    monkeypatch.setenv("POSTGRES_URL", url)
    monkeypatch.delenv("POSTGRES_URL_ACESSO", raising=False)
    monkeypatch.delenv("LOGIN_DESATIVADO", raising=False)
    for f in (db.engine, db.consultar, auth._engine):
        f.clear()
    return banco_com_acesso


def _criar(url, email, perfil="admin", metodo="ambos", senha="Senha-Inicial-1", trocar=False, ativo=True):
    with psycopg.connect(url) as c:
        c.execute(
            """INSERT INTO acesso.usuarios (email, nome, perfil, metodo, ativo, senha_hash, trocar_senha)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (email, "Pessoa Teste", perfil, metodo, ativo, auth.gerar_hash(senha), trocar),
        )


def _app():
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=90)
    at.run()
    return at


def _entrar(at, email, senha):
    at.text_input[0].set_value(email)
    at.text_input[1].set_value(senha)
    at.button[0].click().run()
    return at


def test_sem_administrador_mostra_instrucao(ambiente):
    at = _app()
    assert any("ainda não foi configurada" in w.value for w in at.warning)


def test_login_com_senha_e_saida(ambiente):
    _criar(ambiente, "admin@instituicao.edu.br")
    at = _entrar(_app(), "admin@instituicao.edu.br", "Senha-Inicial-1")
    assert not at.exception
    assert at.session_state["usuario"]["perfil"] == "admin"
    assert any("Resumo do ano" in m.value for m in at.markdown)  # entrou na plataforma
    with psycopg.connect(ambiente) as c:
        assert c.execute("SELECT evento FROM acesso.registro ORDER BY id DESC LIMIT 1").fetchone()[0] == "login"


def test_senha_errada_nao_entra_e_bloqueia_na_quinta(ambiente):
    _criar(ambiente, "admin@instituicao.edu.br")
    _criar(ambiente, "pessoa@instituicao.edu.br", perfil="usuario")
    at = _app()
    for _ in range(auth.MAX_FALHAS):
        at = _entrar(at, "pessoa@instituicao.edu.br", "errada")
        assert "usuario" not in at.session_state
    assert any("bloqueado" in e.value for e in at.error)
    # nem a senha certa entra durante o bloqueio
    at = _entrar(at, "pessoa@instituicao.edu.br", "Senha-Inicial-1")
    assert "usuario" not in at.session_state


def test_usuario_inativo_ou_so_microsoft_nao_entra_com_senha(ambiente):
    _criar(ambiente, "admin@instituicao.edu.br")
    _criar(ambiente, "inativo@instituicao.edu.br", ativo=False)
    _criar(ambiente, "ms@instituicao.edu.br", metodo="microsoft")
    for email in ("inativo@instituicao.edu.br", "ms@instituicao.edu.br", "naoexiste@instituicao.edu.br"):
        at = _entrar(_app(), email, "Senha-Inicial-1")
        assert "usuario" not in at.session_state
        assert any("incorretos" in e.value for e in at.error)  # mesma mensagem: não revela quem existe


def test_senha_temporaria_obriga_troca(ambiente):
    _criar(ambiente, "admin@instituicao.edu.br", trocar=True)
    at = _entrar(_app(), "admin@instituicao.edu.br", "Senha-Inicial-1")
    assert any("senha temporária" in m.value for m in at.markdown)
    at.text_input[0].set_value("nova-senha-2026")
    at.text_input[1].set_value("nova-senha-2026")
    at.button[0].click().run()
    assert not at.session_state["usuario"]["trocar_senha"]
    with psycopg.connect(ambiente) as c:
        h, trocar = c.execute("SELECT senha_hash, trocar_senha FROM acesso.usuarios").fetchone()
    assert auth.conferir_senha("nova-senha-2026", h) and not trocar


def test_menu_de_administracao_so_para_admin(ambiente):
    _criar(ambiente, "admin@instituicao.edu.br")
    _criar(ambiente, "pessoa@instituicao.edu.br", perfil="usuario")
    at = _entrar(_app(), "pessoa@instituicao.edu.br", "Senha-Inicial-1")
    assert at.session_state["usuario"]["perfil"] == "usuario"
    pagina = AppTest.from_file(str(RAIZ / "paginas" / "usuarios.py"), default_timeout=60)
    pagina.session_state["usuario"] = at.session_state["usuario"]
    pagina.run()
    assert any("só para administradores" in e.value for e in pagina.error)


def test_sem_login_nao_ha_menu_nem_dados(ambiente):
    _criar(ambiente, "admin@instituicao.edu.br")
    at = _app()
    texto = " ".join(m.value for m in at.markdown)
    assert "Entrar" in texto
    for proibido in ("Resumo do ano", "Balancete", "Entidades", "Administração"):
        assert proibido not in texto, proibido
    # depois de sair, o menu da sessão anterior também some
    at = _entrar(at, "admin@instituicao.edu.br", "Senha-Inicial-1")
    assert "usuario" in at.session_state
    from core import auth as _auth  # noqa: F401

    at.session_state["usuario"] = None
    del at.session_state["usuario"]
    at.run()
    assert not any("Resumo do ano" in m.value for m in at.markdown)


def test_perfil_tela_so_ve_paineis_e_nao_exporta(ambiente):
    _criar(ambiente, "admin@instituicao.edu.br")
    _criar(ambiente, "tv@instituicao.edu.br", perfil="tela")
    at = _entrar(_app(), "tv@instituicao.edu.br", "Senha-Inicial-1")
    assert at.session_state["usuario"]["perfil"] == "tela"
    assert at.session_state["modo_tv"] is True
    assert not at.get("download_button")  # sem Excel/PDF
    assert auth.duracao_sessao("tela") > auth.duracao_sessao("usuario")
