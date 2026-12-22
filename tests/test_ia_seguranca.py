"""O assistente só pode executar consultas de leitura, nas tabelas contábeis e nas entidades permitidas."""

import pytest

from core import ia

OK = "SELECT SUM(valor) FROM contabil.fatorazao f WHERE f.entidadecod = '1001'"


@pytest.mark.parametrize(
    "sql",
    [
        OK,
        "WITH x AS (SELECT * FROM contabil.fatosaldo f WHERE f.entidadecod IN ('1001', '1002')) SELECT * FROM x",
        "SELECT 1 AS \"Total do mês\" FROM contabil.fatorazao f WHERE f.entidadecod = '1001'",
        "SELECT * FROM contabil.fatorazao f WHERE f.entidadecod = '1001' AND f.historico ILIKE '%delete%'",
    ],
)
def test_consultas_permitidas(sql):
    assert ia.conferir_sql(sql)


@pytest.mark.parametrize(
    "sql, motivo",
    [
        ("DELETE FROM contabil.fatorazao", "leitura"),
        ("WITH a AS (DELETE FROM contabil.fatorazao RETURNING 1) SELECT * FROM a", "delete"),
        ("SELECT 1; DROP TABLE contabil.fatorazao", "mais de um comando"),
        ("SELECT usename, passwd FROM pg_catalog.pg_shadow", "pg_catalog"),
        ("SELECT * FROM plataforma.dicionario", "plataforma"),
        ("SELECT senha_hash FROM acesso.usuarios u WHERE u.entidadecod = '1001'", "acesso"),
        ("SELECT SUM(valor) FROM contabil.fatorazao f WHERE f.entidadecod = '9999'", "9999"),
        ("SELECT SUM(valor) FROM contabil.fatorazao", "entidade"),
        ("SELECT pg_sleep(100) FROM contabil.fatorazao f WHERE f.entidadecod = '1001'", "pg_sleep"),
    ],
)
def test_consultas_bloqueadas(sql, motivo):
    with pytest.raises(ia.SQLRecusado) as erro:
        ia.conferir_sql(sql)
    assert motivo.lower() in str(erro.value).lower()


def test_regras_da_instituicao_entram_no_prompt():
    from core import config

    assert config.REGRAS_IA
    assert "{regras_instituicao}" in ia.REGRAS
