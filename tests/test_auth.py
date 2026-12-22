"""Senhas e regras de login (sem banco)."""

from core import auth


def test_hash_confere_e_e_diferente_a_cada_vez():
    h1, h2 = auth.gerar_hash("Senha-Forte-123"), auth.gerar_hash("Senha-Forte-123")
    assert h1 != h2  # sal aleatório
    assert auth.conferir_senha("Senha-Forte-123", h1)
    assert not auth.conferir_senha("senha-forte-123", h1)


def test_hash_invalido_ou_vazio_nao_entra():
    assert not auth.conferir_senha("x", None)
    assert not auth.conferir_senha("x", "")
    assert not auth.conferir_senha("x", "lixo")


def test_regras_da_senha_nova():
    assert auth.validar_senha_nova("curta1") is not None
    assert auth.validar_senha_nova("sóletrasaqui") is not None
    assert auth.validar_senha_nova("1234567890") is not None
    assert auth.validar_senha_nova("boa-senha-2026") is None


def test_senha_temporaria():
    s = auth.senha_temporaria()
    assert len(s) == 12 and s.isalnum()
    assert s != auth.senha_temporaria()
