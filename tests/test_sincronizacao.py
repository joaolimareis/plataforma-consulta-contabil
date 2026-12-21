"""Sincronização completa contra um Databricks simulado (precisa de POSTGRES_TESTE_URL)."""

import sys
from pathlib import Path

import psycopg
import pytest

from tests.databricks_falso import ConexaoFalsa

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sincronizacao"))
import sincronizar  # noqa: E402


def _um(url, sql):
    with psycopg.connect(url) as c:
        return c.execute(sql).fetchone()[0]


def test_copia_todas_as_tabelas(banco_exemplo, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    monkeypatch.setattr(sincronizar, "IGNORAR", {"bridgeanalises"})

    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(banco_exemplo))

    assert _um(banco_vazio, "SELECT COUNT(*) FROM contabil.fatorazao") == _um(
        banco_exemplo, "SELECT COUNT(*) FROM contabil.fatorazao"
    )
    assert _um(banco_vazio, "SELECT to_regclass('contabil.bridgeanalises')") is None
    assert _um(banco_vazio, "SELECT status FROM plataforma.log_copia") == "OK"
    assert _um(banco_vazio, "SELECT COUNT(*) FROM pg_tables WHERE schemaname = 'carga'") == 0
    assert _um(banco_vazio, "SELECT schema_destino FROM plataforma.dicionario LIMIT 1") == "contabil"


def test_tabela_grande_demais_e_pulada(banco_exemplo, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    monkeypatch.setattr(sincronizar, "MAX_LINHAS_POR_TABELA", 1000)

    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(banco_exemplo))

    assert _um(banco_vazio, "SELECT to_regclass('contabil.fatorazao')") is None
    assert _um(banco_vazio, "SELECT to_regclass('contabil.dimconta')") is not None
    assert "fatorazao" in _um(banco_vazio, "SELECT erro FROM plataforma.log_copia")


def test_nao_copia_se_origem_nao_atualizou(banco_exemplo, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)

    with pytest.raises(RuntimeError, match="não concluída hoje"):
        sincronizar.main(conectar_origem=lambda: ConexaoFalsa(banco_exemplo, status_controle="FAILED"))
    assert _um(banco_vazio, "SELECT status FROM plataforma.log_copia") == "ERRO"


def test_migra_coluna_antiga_do_registro(banco_exemplo, banco_vazio, monkeypatch):
    with psycopg.connect(banco_vazio, autocommit=True) as c:
        c.execute("CREATE SCHEMA plataforma")
        c.execute("""CREATE TABLE plataforma.log_copia (copiado_em timestamp, aasi_atualizado_em timestamp,
                     tabelas integer, linhas bigint, segundos integer, status text, erro text)""")
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(banco_exemplo))
    assert _um(banco_vazio, "SELECT origem_atualizado_em IS NOT NULL FROM plataforma.log_copia")
