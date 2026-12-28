"""Economia de consultas no Databricks: catálogo, "sem novidade", estrutura guardada e carga incremental."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

from tests.databricks_falso import ConexaoFalsa

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sincronizacao"))
import economia  # noqa: E402
import sincronizar  # noqa: E402

Obs = economia.Observacao


def _um(url, sql):
    with psycopg.connect(url) as c:
        return c.execute(sql).fetchone()[0]


def _obs(*pares, inicio=datetime(2026, 12, 20, 5, 0)):
    """pares = (catálogo em horas, origem em horas), um por dia."""
    base = datetime(2026, 12, 1)
    return [
        Obs(inicio + timedelta(days=i), base + timedelta(hours=c), base + timedelta(hours=o))
        for i, (c, o) in enumerate(pares)
    ]


# --- Regras do catálogo ---------------------------------------------------------------------
def test_catalogo_so_e_confiavel_depois_de_acompanhar_a_origem():
    assert not economia.catalogo_confiavel(_obs((1, 1), (2, 2)))  # poucas observações
    assert economia.catalogo_confiavel(_obs((1, 1), (2, 2), (3, 3), (3, 3)))
    # a origem atualizou e o catálogo não mudou: nunca confiar (pularia dado novo)
    assert not economia.catalogo_confiavel(_obs((1, 1), (2, 2), (2, 3), (4, 4)))
    # o catálogo mudou sem a origem mudar: só custa uma conferência a mais, continua confiável
    assert economia.catalogo_confiavel(_obs((1, 1), (2, 2), (5, 2), (6, 3)))


def test_pode_pular_so_com_catalogo_parado_e_conferencia_recente():
    obs = _obs((1, 1), (2, 2), (3, 3), (3, 3))
    agora = obs[-1].verificado_em + timedelta(hours=20)
    parado = obs[-1].catalogo_em
    assert economia.pode_pular(obs, parado, "AGUARDANDO", agora)
    assert not economia.pode_pular(obs, parado + timedelta(minutes=5), "AGUARDANDO", agora)  # mudou
    assert not economia.pode_pular(obs, parado, "ERRO", agora)  # última carga falhou
    assert not economia.pode_pular(obs, parado, "OK", agora + timedelta(hours=40))  # passou de 48 h
    assert not economia.pode_pular(obs, None, "OK", agora)  # catálogo indisponível


# --- Carga ----------------------------------------------------------------------------------
@pytest.fixture
def carga(banco_exemplo, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    monkeypatch.setattr(sincronizar, "CONFERIR_PELO_CATALOGO", False)
    hoje = datetime.now(sincronizar.FUSO)
    monkeypatch.setattr(sincronizar, "DIA_CARGA_COMPLETA", (hoje.weekday() + 3) % 7)  # hoje não é dia de completa
    return banco_exemplo, banco_vazio


def test_sem_novidade_na_origem_fica_aguardando_sem_erro(carga):
    origem, destino = carga
    t1 = datetime(2026, 12, 27, 4, 28, tzinfo=UTC)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem, data_controle=t1))

    resultado = sincronizar.main(pedido=True, conectar_origem=lambda: ConexaoFalsa(origem, data_controle=t1))

    assert resultado == "sem_novidade"
    assert _um(destino, "SELECT status FROM plataforma.log_copia ORDER BY copiado_em DESC LIMIT 1") == "AGUARDANDO"
    assert "ainda não atualizou" in _um(destino, "SELECT erro FROM plataforma.log_copia ORDER BY copiado_em DESC")


def test_origem_com_falha_nao_e_copiada(carga):
    origem, destino = carga
    resultado = sincronizar.main(conectar_origem=lambda: ConexaoFalsa(origem, status_controle="FAILED"))
    assert resultado == "sem_novidade"
    assert _um(destino, "SELECT status FROM plataforma.log_copia") == "AGUARDANDO"
    assert _um(destino, "SELECT to_regclass('contabil.fatorazao')") is None


def test_carga_rapida_usa_estrutura_guardada_e_copia_so_anos_recentes(carga, monkeypatch):
    origem, destino = carga
    monkeypatch.setattr(sincronizar.config, "EDUCACAO_ORIGEM", "")  # conta só as consultas da contabilidade
    monkeypatch.setattr(sincronizar, "INCREMENTAL", {"fatorazao": "DataId"})
    monkeypatch.setattr(sincronizar, "ANOS_INCREMENTAL", 0)  # só o ano atual (os dados de exemplo têm 2 anos)
    t1 = datetime(2026, 12, 27, 4, 0, tzinfo=UTC)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem, data_controle=t1))
    total = _um(origem, "SELECT COUNT(*) FROM contabil.fatorazao")
    ano = datetime.now().year
    with psycopg.connect(origem, autocommit=True) as c:  # a origem muda: uma linha antiga e uma recente
        c.execute(
            f"UPDATE contabil.fatorazao SET valor = 111 WHERE ctid = (SELECT ctid FROM contabil.fatorazao WHERE dataid < '{ano}-01-01' LIMIT 1)"
        )
        c.execute(
            f"UPDATE contabil.fatorazao SET valor = 222 WHERE ctid = (SELECT ctid FROM contabil.fatorazao WHERE dataid >= '{ano}-01-01' LIMIT 1)"
        )

    conexao = ConexaoFalsa(origem, data_controle=t1 + timedelta(days=1))
    assert sincronizar.main(pedido=True, conectar_origem=lambda: conexao) == "ok"

    assert conexao.contador.get("DESCRIBE", 0) == 0  # estrutura veio da cópia anterior
    assert _um(destino, "SELECT COUNT(*) FROM contabil.fatorazao") == total  # nada perdido, nada duplicado
    assert _um(destino, "SELECT COUNT(*) FROM contabil.fatorazao WHERE valor = 222") == 1  # ano atual: atualizado
    assert _um(destino, "SELECT COUNT(*) FROM contabil.fatorazao WHERE valor = 111") == 0  # antigo: fica até a completa


def test_estrutura_nova_na_origem_faz_a_tabela_ser_lida_de_novo(carga, monkeypatch):
    origem, destino = carga
    t1 = datetime(2026, 12, 27, 4, 0, tzinfo=UTC)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem, data_controle=t1))
    # a estrutura guardada fica velha (coluna que a origem não tem mais)
    with psycopg.connect(destino, autocommit=True) as c:
        c.execute(
            "UPDATE plataforma.dicionario SET original = 'ColunaQueSumiu' WHERE tabela = 'dimconta' AND ordem = 1"
        )

    conexao = ConexaoFalsa(origem, data_controle=t1 + timedelta(days=1))
    assert sincronizar.main(pedido=True, conectar_origem=lambda: conexao) == "ok"
    assert conexao.contador.get("DESCRIBE", 0) >= 1
    assert _um(destino, "SELECT COUNT(*) FROM contabil.dimconta") == _um(
        origem, "SELECT COUNT(*) FROM contabil.dimconta"
    )


def test_catalogo_confiavel_parado_nem_liga_o_warehouse(carga, monkeypatch):
    origem, destino = carga
    t1 = datetime(2026, 12, 27, 4, 0, tzinfo=UTC)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem, data_controle=t1))
    agora = datetime.now(sincronizar.FUSO).replace(tzinfo=None)
    with psycopg.connect(destino) as pg:  # 4 conferências anteriores: o catálogo acompanhou a origem
        for i, (cat, ori) in enumerate([(1, 1), (2, 2), (3, 3), (3, 3)]):
            economia.observar(
                pg, datetime(2026, 12, 1, cat), datetime(2026, 12, 1, ori), agora - timedelta(hours=4 - i)
            )
    monkeypatch.setattr(sincronizar, "CONFERIR_PELO_CATALOGO", True)
    monkeypatch.setattr(sincronizar, "TABELA_CONTROLE", "cat.schema.controle")
    monkeypatch.setattr(economia, "data_no_catalogo", lambda *_: datetime(2026, 12, 1, 3))

    def nao_pode_conectar():
        raise AssertionError("ligou o Warehouse sem necessidade")

    assert sincronizar.main(pedido=True, conectar_origem=nao_pode_conectar) == "sem_novidade"
    assert "catálogo" in _um(destino, "SELECT erro FROM plataforma.log_copia ORDER BY copiado_em DESC LIMIT 1")


def test_pedido_sem_novidade_avisa_que_ja_estava_atualizado(carga):
    origem, destino = carga
    t1 = datetime(2026, 12, 27, 4, 0, tzinfo=UTC)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem, data_controle=t1))
    with psycopg.connect(destino, autocommit=True) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS acesso")
        c.execute("""CREATE TABLE acesso.pedidos_carga (id serial PRIMARY KEY, pedido_em timestamp DEFAULT now(),
                     pedido_por text, situacao text DEFAULT 'pendente', iniciado_em timestamp,
                     concluido_em timestamp, mensagem text)""")
        c.execute("INSERT INTO acesso.pedidos_carga (pedido_por) VALUES ('admin@exemplo')")
        c.execute(
            "INSERT INTO acesso.pedidos_carga (pedido_por, pedido_em) VALUES ('antigo@exemplo', now() - interval '3 hours')"
        )

    sincronizar.atender_pedidos(conectar_origem=lambda: ConexaoFalsa(origem, data_controle=t1))

    with psycopg.connect(destino) as c:
        pedidos = dict(
            c.execute(
                "SELECT pedido_por, situacao || ': ' || coalesce(mensagem, '') FROM acesso.pedidos_carga"
            ).fetchall()
        )
    assert pedidos["antigo@exemplo"].startswith("cancelado")
    assert pedidos["admin@exemplo"].startswith("concluido") and "já estavam atualizados" in pedidos["admin@exemplo"]
