"""Configuração comum dos testes.

Testes de unidade rodam em qualquer máquina. Os de integração precisam de um PostgreSQL:
  POSTGRES_TESTE_URL="postgresql://postgres:senha@localhost:5432/postgres" pytest
Sem essa variável, eles são pulados.
"""

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

# Os testes sempre usam a configuração de exemplo (dados fictícios)
os.environ["CONFIG_INSTITUICAO"] = str(RAIZ / "config" / "instituicao.exemplo.toml")
os.environ.pop("ENTIDADES_PERMITIDAS", None)


def _url_teste():
    url = os.environ.get("POSTGRES_TESTE_URL")
    if not url:
        pytest.skip("POSTGRES_TESTE_URL não definido: teste de integração pulado")
    return url


def trocar_banco(url: str, banco: str) -> str:
    from urllib.parse import urlsplit, urlunsplit

    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, "/" + banco, p.query, p.fragment))


@pytest.fixture
def novo_banco():
    """Fábrica de bancos temporários vazios (todos apagados no fim do teste)."""
    import psycopg

    url = _url_teste()
    criados = []

    def _criar() -> str:
        nome = f"teste_{uuid.uuid4().hex[:8]}"
        with psycopg.connect(url, autocommit=True) as c:
            c.execute(f"CREATE DATABASE {nome}")
            c.execute("""DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'leitura_plataforma')
                         THEN CREATE ROLE leitura_plataforma LOGIN; END IF; END $$;""")
        criados.append(nome)
        return trocar_banco(url, nome)

    yield _criar
    with psycopg.connect(url, autocommit=True) as c:
        for nome in criados:
            c.execute(f"DROP DATABASE IF EXISTS {nome} WITH (FORCE)")


@pytest.fixture
def banco_vazio(novo_banco):
    return novo_banco()


@pytest.fixture
def banco_exemplo(novo_banco):
    """Banco temporário com os dados de exemplo."""
    url = novo_banco()
    url_sa = url.replace("postgresql://", "postgresql+psycopg://", 1)
    r = subprocess.run(
        [sys.executable, str(RAIZ / "dados_exemplo" / "gerar_dados_exemplo.py"), url_sa], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stderr[-2000:]
    return url


def aplicar_migracao_acesso(url: str, senha: str = "senha-acesso-teste"):
    """Roda a migração 0003 (controle de acesso) com o psql."""
    import shutil

    if not shutil.which("psql"):
        pytest.skip("psql não instalado")
    r = subprocess.run(
        [
            "psql",
            url,
            "-v",
            f"senha={senha}",
            "-f",
            str(RAIZ / "scripts" / "migracoes" / "0003_controle_de_acesso.sql"),
        ],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    for arquivo in ("0004_pedidos_de_carga.sql", "0005_perfil_tela.sql", "0006_pedido_cancelado.sql"):
        r = subprocess.run(
            ["psql", url, "-v", "ON_ERROR_STOP=1", "-f", str(RAIZ / "scripts" / "migracoes" / arquivo)],
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, r.stderr


@pytest.fixture
def banco_com_acesso(banco_exemplo):
    aplicar_migracao_acesso(banco_exemplo)
    return banco_exemplo
