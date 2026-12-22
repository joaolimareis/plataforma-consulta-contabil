"""Educação básica: cópia com lista fechada de colunas, filtro de escolas, pseudônimo, histórico e telas."""

import sys
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import create_engine
from streamlit.testing.v1 import AppTest

from core import educacao, ia
from tests.databricks_falso import ConexaoFalsa

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "sincronizacao"))
sys.path.insert(0, str(RAIZ / "dados_exemplo"))
import educacao_exemplo  # noqa: E402
import sincronizar  # noqa: E402


def _um(url, sql, params=None):
    with psycopg.connect(url) as c:
        return c.execute(sql, params).fetchone()[0]


# ---------------------------------------------------------------------------
# Unidade
# ---------------------------------------------------------------------------
def test_pseudonimo_estavel_e_sem_o_original():
    p = educacao.pseudonimo("AL-00042")
    assert p == educacao.pseudonimo("AL-00042")
    assert p != educacao.pseudonimo("AL-00043")
    assert "00042" not in p and len(p) == 32
    assert educacao.pseudonimo(None) is None


def test_filtro_de_escolas_so_aceita_codigos_simples():
    sql = educacao.filtro_escolas("cat.`sch`", ["5124", "5112", "1' OR '1'='1"])
    assert "contabil_cod = '5124' OR contabil_cod LIKE '5124|%'" in sql
    assert "OR '1'='1" not in sql
    assert educacao.filtro_escolas("cat.`sch`", []).endswith("WHERE 1 = 0")


def test_nenhuma_coluna_pessoal_na_lista():
    proibidas = {"nome", "cpf", "rg", "email", "telefone", "aluno_ra", "aluno_cod_governamental", "linha_digitavel"}
    for tabela, colunas in educacao.TABELAS.items():
        if tabela in ("dim_escola", "dim_periodo_letivo", "dim_tipo_conta_a_receber"):
            continue  # "nome" aqui é o nome da escola, do ano letivo ou do tipo de conta
        assert not proibidas & set(colunas), tabela
    assert "dim_aluno" not in educacao.TABELAS


def test_assistente_aceita_consulta_so_da_educacao_sem_entidade():
    sql = "SELECT COUNT(DISTINCT aluno_id) FROM educacao.fato_matricula WHERE matricula_periodo_status = 'Matriculado'"
    assert ia.conferir_sql(sql)
    with pytest.raises(ia.SQLRecusado, match="entidade"):
        ia.conferir_sql("SELECT SUM(valor) FROM contabil.fatorazao f JOIN educacao.dim_escola e ON TRUE")
    with pytest.raises(ia.SQLRecusado):
        ia.conferir_sql("SELECT email FROM acesso.usuarios")


# ---------------------------------------------------------------------------
# Sincronização (Databricks simulado)
# ---------------------------------------------------------------------------
@pytest.fixture
def origem_academica(banco_exemplo):
    eng = create_engine(banco_exemplo.replace("postgresql://", "postgresql+psycopg://", 1))
    educacao_exemplo.gravar_origem(eng, "academico")  # mesmo nome do schema em instituicao.exemplo.toml
    eng.dispose()
    return banco_exemplo


def test_copia_so_o_permitido(origem_academica, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem_academica))

    assert _um(banco_vazio, "SELECT status FROM plataforma.log_copia") == "OK"
    assert "Educação" not in (_um(banco_vazio, "SELECT COALESCE(erro, '') FROM plataforma.log_copia") or "")
    # todas as tabelas da lista, e nenhuma outra (dim_aluno existe na origem e não pode vir)
    copiadas = {
        r[0]
        for r in psycopg.connect(banco_vazio)
        .execute("SELECT tablename FROM pg_tables WHERE schemaname = 'educacao'")
        .fetchall()
    }
    assert copiadas == set(educacao.TABELAS) | {"historico_inadimplencia"}
    # só as colunas da lista: nada de nome, RA, boleto
    for tabela, permitidas in educacao.TABELAS.items():
        cols = {
            r[0]
            for r in psycopg.connect(banco_vazio)
            .execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'educacao' AND table_name = %s",
                (tabela,),
            )
            .fetchall()
        }
        assert cols <= set(permitidas), (tabela, cols - set(permitidas))
    # só a escola da entidade permitida
    assert _um(banco_vazio, "SELECT array_agg(DISTINCT escola_id) FROM educacao.fato_matricula") == ["ESC-1"]
    assert _um(banco_vazio, "SELECT array_agg(id) FROM educacao.dim_escola") == ["ESC-1"]
    # aluno_id virou pseudônimo
    original = _um(origem_academica, "SELECT aluno_id FROM academico.fato_matricula WHERE escola_id = 'ESC-1' LIMIT 1")
    assert _um(banco_vazio, "SELECT COUNT(*) FROM educacao.fato_matricula WHERE aluno_id LIKE 'AL-%'") == 0
    assert (
        _um(
            banco_vazio,
            "SELECT COUNT(*) FROM educacao.fato_matricula WHERE aluno_id = %s",
            (educacao.pseudonimo(original),),
        )
        > 0
    )
    # mesma contagem de matrículas que na origem (filtrada pela escola)
    assert _um(banco_vazio, "SELECT COUNT(*) FROM educacao.fato_matricula") == _um(
        origem_academica, "SELECT COUNT(*) FROM academico.fato_matricula WHERE escola_id = 'ESC-1'"
    )


def test_historico_da_inadimplencia_acumula(origem_academica, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem_academica))
    n = _um(banco_vazio, "SELECT COUNT(*) FROM educacao.historico_inadimplencia")
    assert n == _um(banco_vazio, "SELECT COUNT(*) FROM educacao.fato_inadimplencia_financeira") > 0

    # nova posição no dia seguinte: o histórico guarda as duas; repetir o mesmo dia não duplica
    with psycopg.connect(origem_academica, autocommit=True) as c:
        c.execute("UPDATE academico.fato_inadimplencia_financeira SET data = data + 1, saldo = saldo + 10")
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem_academica))
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(origem_academica))
    assert _um(banco_vazio, "SELECT COUNT(*) FROM educacao.historico_inadimplencia") == 2 * n
    assert _um(banco_vazio, "SELECT COUNT(DISTINCT data) FROM educacao.historico_inadimplencia") == 2


def test_falha_na_educacao_nao_derruba_a_contabilidade(banco_exemplo, banco_vazio, monkeypatch):
    """Sem a origem acadêmica (ex.: sem permissão no Databricks), a contabilidade é copiada mesmo assim."""
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(banco_exemplo))
    assert _um(banco_vazio, "SELECT status FROM plataforma.log_copia") == "OK"
    assert "Educação básica não copiada" in _um(banco_vazio, "SELECT erro FROM plataforma.log_copia")
    assert _um(banco_vazio, "SELECT COUNT(*) FROM contabil.fatorazao") > 0


# ---------------------------------------------------------------------------
# Telas
# ---------------------------------------------------------------------------
@pytest.fixture
def tela(banco_exemplo, monkeypatch):
    from datetime import datetime

    from core import auth, db

    monkeypatch.setenv("POSTGRES_URL", banco_exemplo.replace("postgresql://", "postgresql+psycopg://", 1))
    db.engine.clear()
    db.consultar.clear()
    auth._engine.clear()

    def abrir(pagina):
        at = AppTest.from_file(str(RAIZ / pagina), default_timeout=90)
        at.session_state["usuario"] = {
            "email": "dev@local",
            "nome": "Teste",
            "perfil": "admin",
            "metodo": "dev",
            "trocar_senha": False,
            "desde": datetime.now(),
        }
        at.run()
        assert not at.exception, at.exception[0].value
        return at

    return abrir


def test_tela_de_matriculas_conta_alunos_distintos(tela, banco_exemplo):
    at = tela("paginas/matriculas.py")
    periodo = at.selectbox[1].value
    esperado = _um(
        banco_exemplo,
        """SELECT COUNT(DISTINCT aluno_id) FROM educacao.fato_matricula
           WHERE periodo_letivo_id = %s AND matricula_periodo_status IN ('Matriculado', 'Finalizado')""",
        (periodo,),
    )
    totais = " ".join(m.value for m in at.markdown if "totais" in m.value)
    assert f">{esperado:,}<".replace(",", ".") in totais or f">{esperado}<" in totais
    assert "Meta" in totais


def test_tela_de_matriculas_com_filtro_de_serie_esconde_a_meta(tela):
    at = tela("paginas/matriculas.py")
    at.multiselect[0].select(at.multiselect[0].options[0]).run()
    assert not at.exception
    totais = " ".join(m.value for m in at.markdown if "totais" in m.value)
    assert "Faltam para a meta" not in totais


def test_tela_de_inadimplencia(tela, banco_exemplo):
    at = tela("paginas/inadimplencia.py")
    ano = at.selectbox[1].value
    saldo = _um(banco_exemplo, "SELECT SUM(saldo) FROM educacao.fato_inadimplencia_financeira WHERE ano = %s", (ano,))
    totais = " ".join(m.value for m in at.markdown if "totais" in m.value)
    from core import ui

    assert ui.numero(saldo) in totais
    # com o histórico de exemplo (duas posições), o gráfico de evolução aparece
    assert len(at.get("plotly_chart")) >= 3
