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
    """Origem sem rodada nova não é erro: fica registrado como AGUARDANDO e nada é copiado."""
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)

    resultado = sincronizar.main(conectar_origem=lambda: ConexaoFalsa(banco_exemplo, status_controle="FAILED"))

    assert resultado == "sem_novidade"
    assert _um(banco_vazio, "SELECT status FROM plataforma.log_copia") == "AGUARDANDO"


def test_migra_coluna_antiga_do_registro(banco_exemplo, banco_vazio, monkeypatch):
    with psycopg.connect(banco_vazio, autocommit=True) as c:
        c.execute("CREATE SCHEMA plataforma")
        c.execute("""CREATE TABLE plataforma.log_copia (copiado_em timestamp, aasi_atualizado_em timestamp,
                     tabelas integer, linhas bigint, segundos integer, status text, erro text)""")
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    sincronizar.main(forcar=True, conectar_origem=lambda: ConexaoFalsa(banco_exemplo))
    assert _um(banco_vazio, "SELECT origem_atualizado_em IS NOT NULL FROM plataforma.log_copia")


# ---------------------------------------------------------------------------
# Login salvo (sem Databricks de verdade)
# ---------------------------------------------------------------------------
@pytest.fixture
def sem_credenciais(monkeypatch, tmp_path):
    for var in ("DATABRICKS_CLIENT_ID", "DATABRICKS_TOKEN", "DATABRICKS_LOGIN_NAVEGADOR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DATABRICKS_HOST", "exemplo.azuredatabricks.net")
    monkeypatch.setenv("DATABRICKS_HTTP_PATH", "/sql/1.0/warehouses/x")
    monkeypatch.setattr(sincronizar, "ARQUIVO_LOGIN", str(tmp_path / "credenciais" / "login.json"))
    chamadas = []

    def connect(**kw):
        chamadas.append(kw)
        persistencia = kw.get("experimental_oauth_persistence")
        if persistencia is not None:
            token = persistencia.read(kw["server_hostname"])
            if token is None:  # a biblioteca abriria o navegador
                return "navegador"
            if token.refresh_token == "vencido":
                raise RuntimeError("invalid_grant: refresh token expired")
        return "conectado"

    import databricks.sql

    monkeypatch.setattr(databricks.sql, "connect", connect)
    return chamadas


def test_sem_login_salvo_nao_abre_navegador_na_carga_agendada(sem_credenciais):
    with pytest.raises(sincronizar.LoginVencido, match="entrar_databricks"):
        sincronizar.conectar_databricks()
    assert sem_credenciais == []  # nem tentou conectar


def test_login_salvo_fica_protegido_e_e_reaproveitado(sem_credenciais):
    from databricks.sql.experimental.oauth_persistence import OAuthToken

    sincronizar._arquivo_login(interativo=True).persist(
        "exemplo.azuredatabricks.net", OAuthToken("acesso", "renovacao")
    )
    arquivo = Path(sincronizar.ARQUIVO_LOGIN)
    assert oct(arquivo.stat().st_mode & 0o777) == "0o600"
    assert sincronizar.conectar_databricks() == "conectado"


def test_login_vencido_vira_aviso_claro(sem_credenciais):
    from databricks.sql.experimental.oauth_persistence import OAuthToken

    sincronizar._arquivo_login(interativo=True).persist("exemplo.azuredatabricks.net", OAuthToken("a", "vencido"))
    with pytest.raises(sincronizar.LoginVencido, match="não pôde ser renovado"):
        sincronizar.conectar_databricks()


def test_login_salvo_ilegivel_nao_cai_no_navegador(sem_credenciais):
    arquivo = Path(sincronizar.ARQUIVO_LOGIN)
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text("lixo")
    with pytest.raises(sincronizar.LoginVencido, match="ilegível"):
        sincronizar.conectar_databricks()


def test_entrar_usa_navegador_quando_nao_ha_login(sem_credenciais):
    assert sincronizar.conectar_databricks(entrar=True) == "navegador"


def test_usuario_de_servico_tem_preferencia(sem_credenciais, monkeypatch):
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "id")
    monkeypatch.setenv("DATABRICKS_CLIENT_SECRET", "segredo")
    assert sincronizar.conectar_databricks() == "conectado"
    assert "credentials_provider" in sem_credenciais[0]


def test_falha_de_login_fica_registrada(banco_exemplo, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)

    def vencido():
        raise sincronizar.LoginVencido("login venceu")

    with pytest.raises(sincronizar.LoginVencido):
        sincronizar.main(forcar=True, conectar_origem=vencido)
    with psycopg.connect(banco_vazio) as c:
        assert c.execute("SELECT status FROM plataforma.log_copia").fetchone()[0] == "LOGIN_VENCIDO"


# --- Conexão com a origem: sempre fechada, sem consultas desnecessárias ---------------------
class _Cursor:
    def __init__(self):
        self.fechado = False

    def execute(self, *_):
        pass

    def close(self):
        self.fechado = True


class _Conexao:
    def __init__(self):
        self.fechada = False
        self.cursores = []

    def cursor(self):
        c = _Cursor()
        self.cursores.append(c)
        return c

    def close(self):
        self.fechada = True


def test_conexao_fecha_mesmo_quando_a_carga_falha(caplog):
    conexao = _Conexao()
    caplog.set_level("INFO")
    with pytest.raises(RuntimeError), sincronizar.sessao_origem(lambda: conexao) as novo_cursor:
        cur = novo_cursor()
        cur.execute("SELECT 1")
        novo_cursor().execute("SELECT 2")
        raise RuntimeError("falhou no meio")
    assert conexao.fechada
    assert all(c.fechado for c in conexao.cursores)
    assert "fechada: 2 consultas" in caplog.text


def test_segunda_tentativa_do_dia_nem_conecta(banco_exemplo, banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)
    conexao = ConexaoFalsa(banco_exemplo)
    sincronizar.main(forcar=True, conectar_origem=lambda: conexao)
    assert conexao.fechada

    def nao_pode_conectar():
        raise AssertionError("conectou no Databricks sem necessidade")

    sincronizar.main(conectar_origem=nao_pode_conectar)  # cron das 06h e 07h


def test_carga_em_andamento_impede_outra(banco_vazio, monkeypatch):
    monkeypatch.setenv("POSTGRES_URL_SYNC", banco_vazio)

    def nao_pode_conectar():
        raise AssertionError("duas cargas ao mesmo tempo")

    with psycopg.connect(banco_vazio) as outra:
        outra.execute("SELECT pg_advisory_lock(%s)", (sincronizar.TRAVA,))
        sincronizar.main(forcar=True, conectar_origem=nao_pode_conectar)
