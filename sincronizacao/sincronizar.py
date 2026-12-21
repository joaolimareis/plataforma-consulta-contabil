"""Sincronização diária: busca os dados contábeis no Databricks e grava no PostgreSQL local.

Roda no servidor da instituição (agendado no cron às 05:00). O servidor só precisa
de acesso de SAÍDA à internet; nenhuma porta é aberta para fora.

Como funciona:
  1. Confere se a atualização de hoje no sistema de origem terminou com sucesso.
  2. Descobre todas as tabelas de cada schema configurado.
  3. Baixa cada tabela em lotes e grava numa área temporária (schema "carga").
  4. Troca as tabelas de uma vez (transação): os usuários nunca veem tabela vazia.
  5. Grava o dicionário de dados e o registro da sincronização.

Uso:  python sincronizar.py            (normal: confere a atualização de hoje e
                                       não repete se já sincronizou hoje)
      python sincronizar.py --forcar   (sincroniza de qualquer jeito)
"""

import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

# -----------------------------------------------------------------------------
# CONFIGURAÇÃO: origens, tabelas ignoradas e limites vêm de config/instituicao.toml
# -----------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import contextlib

from core import config  # noqa: E402

SCHEMAS = config.ORIGENS
IGNORAR = config.IGNORAR
TABELA_CONTROLE = config.TABELA_CONTROLE
MAX_LINHAS_POR_TABELA = config.MAX_LINHAS_POR_TABELA
LOTE = 50_000  # linhas baixadas por vez

# Índices criados a cada carga (deixam as consultas da plataforma rápidas)
INDICES = {
    "fatorazao": [
        "entidadecod, dataid",
        "contabusinesskey",
        "departamentobusinesskey",
        "entidadecod, tipolote, numerolote",
    ],
    "fatosaldo": ["entidadecod, ano, mes", "contabusinesskey", "departamentobusinesskey"],
    "fatoorcamento": ["entidadecod, ano, mes", "contabusinesskey"],
    "fatoalocacao": ["entidadecod, dataid"],
    "bridgeconta": ["contabusinesskeyreference", "contabusinesskey"],
    "bridgedepartamento": ["departamentobusinesskeyreference", "departamentobusinesskey"],
    "bridgefundo": ["fundocodreference"],
    "dimconta": ["contabusinesskey"],
    "dimdepartamento": ["departamentobusinesskey"],
}

# Tipos do Databricks -> PostgreSQL
TIPOS = {
    "STRING": "text",
    "VARCHAR": "text",
    "CHAR": "text",
    "LONG": "bigint",
    "BIGINT": "bigint",
    "INT": "integer",
    "INTEGER": "integer",
    "SHORT": "smallint",
    "SMALLINT": "smallint",
    "BYTE": "smallint",
    "TINYINT": "smallint",
    "DOUBLE": "double precision",
    "FLOAT": "real",
    "DECIMAL": "numeric",
    "BOOLEAN": "boolean",
    "DATE": "date",
    "TIMESTAMP": "timestamp",
    "TIMESTAMP_NTZ": "timestamp",
    "BINARY": "bytea",
}

FUSO = ZoneInfo("America/Sao_Paulo")
log = logging.getLogger("sincronizar")


def tipo_pg(tipo_databricks: str) -> str:
    base = tipo_databricks.upper().split("(")[0].split("<")[0].strip()
    return TIPOS.get(base, "text")


def conectar_databricks():
    """Conecta com usuário de serviço (OAuth: Client ID + Secret) ou, se houver, com token."""
    from databricks import sql

    host = os.environ["DATABRICKS_HOST"].replace("https://", "").strip("/")
    http_path = os.environ["DATABRICKS_HTTP_PATH"]

    client_id = os.environ.get("DATABRICKS_CLIENT_ID", "").strip()
    token = os.environ.get("DATABRICKS_TOKEN", "").strip()
    if token.startswith("dapixxxx"):  # texto de exemplo do .env.example
        token = ""
    if os.environ.get("DATABRICKS_LOGIN_NAVEGADOR", "").strip().lower() == "sim":
        # Login com a conta da pessoa (igual ao Power BI). Só para execução manual:
        # o endereço de login aparece na tela e deve ser aberto no navegador.
        return sql.connect(server_hostname=host, http_path=http_path, auth_type="databricks-oauth")
    if not client_id and not token:
        # Sem isso, a biblioteca tenta login pelo navegador e fica esperando para sempre.
        raise RuntimeError(
            "Faltam as credenciais do Databricks no .env: preencha DATABRICKS_CLIENT_ID e "
            "DATABRICKS_CLIENT_SECRET (usuário de serviço) ou DATABRICKS_TOKEN."
        )
    if client_id:
        from databricks.sdk.core import Config, oauth_service_principal

        def credenciais():
            return oauth_service_principal(
                Config(
                    host=f"https://{host}",
                    client_id=client_id,
                    client_secret=os.environ["DATABRICKS_CLIENT_SECRET"],
                )
            )

        return sql.connect(server_hostname=host, http_path=http_path, credentials_provider=credenciais)

    return sql.connect(server_hostname=host, http_path=http_path, access_token=token)


def conectar_postgres():
    return psycopg.connect(os.environ["POSTGRES_URL_SYNC"], autocommit=False)


def conferir_atualizacao(cur_db, forcar: bool):
    """Confere se o pipeline de origem terminou hoje. Sem tabela de controle configurada, não confere."""
    if not TABELA_CONTROLE:
        log.info("Sem tabela de controle configurada: a atualização da origem não será conferida.")
        return None
    cur_db.execute(f"SELECT status, data_final FROM {TABELA_CONTROLE}")
    status, fim = cur_db.fetchone()
    if fim.tzinfo is None:
        fim = fim.replace(tzinfo=ZoneInfo("UTC"))
    fim_local = fim.astimezone(FUSO)
    hoje = datetime.now(FUSO).date()
    ok = status == "SUCCEEDED" and fim_local.date() == hoje
    if not ok and not forcar:
        raise RuntimeError(
            f"Atualização do {config.SISTEMA_ORIGEM} não concluída hoje (status={status}, término={fim_local:%d/%m/%Y %H:%M}). "
            "Nada foi copiado. Use --forcar para copiar mesmo assim."
        )
    log.info("Atualização do %s: %s em %s", config.SISTEMA_ORIGEM, status, f"{fim_local:%d/%m/%Y %H:%M}")
    return fim_local.replace(tzinfo=None)


def listar_colunas(cur_db, catalogo, schema):
    """Lista tabelas e colunas com SHOW TABLES + DESCRIBE (bem mais rápido que information_schema)."""
    log.info("Listando as tabelas de %s.%s ...", catalogo, schema)
    cur_db.execute(f"SHOW TABLES IN {catalogo}.{schema}")
    nomes = sorted(r[1] for r in cur_db.fetchall() if r[1] not in IGNORAR)
    log.info("%d tabelas encontradas.", len(nomes))
    tabelas = {}
    for tabela in nomes:
        cur_db.execute(f"DESCRIBE TABLE {catalogo}.{schema}.`{tabela}`")
        colunas = []
        for linha in cur_db.fetchall():
            nome, tipo, comentario = linha[0], linha[1], (linha[2] if len(linha) > 2 else None)
            if not nome or nome.startswith("#"):  # fim das colunas (começa a parte de partições/detalhes)
                break
            colunas.append(
                {
                    "coluna": nome.lower(),
                    "original": nome,
                    "tipo": tipo,
                    "descricao": comentario or None,
                    "ordem": len(colunas) + 1,
                }
            )
        tabelas[tabela] = colunas
    return tabelas


class TabelaGrandeDemais(Exception):
    pass


def copiar_tabela(cur_db, pg, origem, tabela, colunas):
    """Baixa a tabela em lotes e grava em carga.<tabela>. Retorna o nº de linhas."""
    nomes = ", ".join(c["coluna"] for c in colunas)
    defs = ", ".join(f"{c['coluna']} {tipo_pg(c['tipo'])}" for c in colunas)
    selecao = ", ".join(f"`{c['original']}`" for c in colunas)

    with pg.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS carga.{tabela}")
        cur.execute(f"CREATE TABLE carga.{tabela} ({defs})")

    log.info("Baixando %s ...", tabela)
    cur_db.execute(f"SELECT {selecao} FROM {origem}.{tabela}")
    total, proximo_aviso = 0, 500_000
    with pg.cursor() as cur, cur.copy(f"COPY carga.{tabela} ({nomes}) FROM STDIN") as copia:
        while True:
            lote = cur_db.fetchmany_arrow(LOTE)
            if lote.num_rows == 0:
                break
            colunas_py = [col.to_pylist() for col in lote.columns]
            for linha in zip(*colunas_py, strict=False):
                copia.write_row(linha)
            total += lote.num_rows
            if total > MAX_LINHAS_POR_TABELA:
                raise TabelaGrandeDemais(f"{tabela} passou de {MAX_LINHAS_POR_TABELA:,} linhas".replace(",", "."))
            if total >= proximo_aviso:
                log.info("   %s: %s linhas até agora...", tabela, f"{total:,}".replace(",", "."))
                proximo_aviso += 500_000
    return total


def publicar(pg, destino, tabela):
    """Cria índices na tabela nova e troca com a antiga numa única transação."""
    with pg.cursor() as cur:
        for i, cols in enumerate(INDICES.get(tabela, [])):
            cur.execute(f"CREATE INDEX ix_{tabela}_{i} ON carga.{tabela} ({cols})")
        cur.execute(f"ANALYZE carga.{tabela}")
        cur.execute(f"DROP TABLE IF EXISTS {destino}.{tabela}")
        cur.execute(f"ALTER TABLE carga.{tabela} SET SCHEMA {destino}")
        cur.execute(f"GRANT SELECT ON {destino}.{tabela} TO leitura_plataforma")
    pg.commit()


def gravar_dicionario(pg, dicionario):
    with pg.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS plataforma.dicionario (
                schema_destino text, tabela text, coluna text, tipo text, descricao text, ordem integer)
        """)
        schemas = sorted({d[0] for d in dicionario})
        cur.execute("DELETE FROM plataforma.dicionario WHERE schema_destino = ANY(%s)", (schemas,))
        with cur.copy(
            "COPY plataforma.dicionario (schema_destino, tabela, coluna, tipo, descricao, ordem) FROM STDIN"
        ) as copia:
            for linha in dicionario:
                copia.write_row(linha)
        cur.execute("GRANT SELECT ON plataforma.dicionario TO leitura_plataforma")
    pg.commit()


def registrar(pg, origem_em, tabelas, linhas, segundos, status, erro=None):
    with pg.cursor() as cur:
        # Versões anteriores usavam o nome aasi_atualizado_em
        cur.execute("""
            DO $$ BEGIN
              IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'plataforma'
                         AND table_name = 'log_copia' AND column_name = 'aasi_atualizado_em') THEN
                ALTER TABLE plataforma.log_copia RENAME COLUMN aasi_atualizado_em TO origem_atualizado_em;
              END IF;
            END $$;""")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS plataforma.log_copia (
                copiado_em timestamp, origem_atualizado_em timestamp, tabelas integer,
                linhas bigint, segundos integer, status text, erro text)
        """)
        cur.execute(
            """INSERT INTO plataforma.log_copia
                       (copiado_em, origem_atualizado_em, tabelas, linhas, segundos, status, erro)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (datetime.now(FUSO).replace(tzinfo=None), origem_em, tabelas, linhas, int(segundos), status, erro),
        )
        cur.execute("GRANT SELECT ON plataforma.log_copia TO leitura_plataforma")
    pg.commit()


def main(forcar=False, conectar_origem=conectar_databricks):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Esconde as mensagens internas da biblioteca ("POST request... OK" a cada 5 segundos)
    for nome in ("databricks", "urllib3"):
        logging.getLogger(nome).setLevel(logging.WARNING)
    # O endereço de login (modo navegador) continua aparecendo
    logging.getLogger("databricks.sql.auth.oauth").setLevel(logging.INFO)
    inicio = time.time()
    pg = conectar_postgres()
    origem_em, n_tabelas, n_linhas = None, 0, 0
    pulou = []
    try:
        with pg.cursor() as cur:
            cur.execute("CREATE SCHEMA IF NOT EXISTS carga")
            cur.execute("CREATE SCHEMA IF NOT EXISTS plataforma")
            cur.execute("SELECT to_regclass('plataforma.log_copia') IS NOT NULL")
            tem_log = cur.fetchone()[0]
            ja_feito = False
            if tem_log and not forcar:
                cur.execute(
                    """SELECT EXISTS (SELECT 1 FROM plataforma.log_copia
                               WHERE status = 'OK' AND copiado_em::date = %s)""",
                    (datetime.now(FUSO).date(),),
                )
                ja_feito = cur.fetchone()[0]
        pg.commit()
        if ja_feito:
            # O cron tenta às 05h, 06h e 07h; depois que deu certo, as outras tentativas
            # terminam aqui, sem nem ligar o Databricks.
            log.info("Já sincronizado hoje. Nada a fazer.")
            return

        with conectar_origem() as db, db.cursor() as cur_db:
            origem_em = conferir_atualizacao(cur_db, forcar)
            dicionario = []

            for origem, destino in SCHEMAS.items():
                catalogo, schema = origem.split(".")
                with pg.cursor() as cur:
                    cur.execute(f"CREATE SCHEMA IF NOT EXISTS {destino}")
                    cur.execute(f"GRANT USAGE ON SCHEMA {destino} TO leitura_plataforma")
                pg.commit()

                for tabela, colunas in listar_colunas(cur_db, catalogo, schema).items():
                    t0 = time.time()
                    try:
                        linhas = copiar_tabela(cur_db, pg, origem, tabela, colunas)
                    except TabelaGrandeDemais as e:
                        pg.rollback()  # descarta o que foi gravado dessa tabela
                        log.warning("PULADA: %s. Inclua em IGNORAR ou aumente MAX_LINHAS_POR_TABELA.", e)
                        pulou.append(tabela)
                        with contextlib.suppress(Exception):
                            cur_db.close()
                        cur_db = db.cursor()  # cancela a consulta no Databricks e segue
                        continue
                    publicar(pg, destino, tabela)
                    n_tabelas += 1
                    n_linhas += linhas
                    log.info(
                        "OK  %s.%s -> %s.%s  (%s linhas, %.0fs)",
                        origem,
                        tabela,
                        destino,
                        tabela,
                        f"{linhas:,}".replace(",", "."),
                        time.time() - t0,
                    )
                    dicionario += [
                        (destino, tabela, c["coluna"], c["tipo"], c["descricao"], c["ordem"]) for c in colunas
                    ]

            gravar_dicionario(pg, dicionario)

        registrar(
            pg,
            origem_em,
            n_tabelas,
            n_linhas,
            time.time() - inicio,
            "OK",
            f"Tabelas puladas por tamanho: {', '.join(pulou)}" if pulou else None,
        )
        log.info(
            "Concluído: %d tabelas, %s linhas em %.0fs",
            n_tabelas,
            f"{n_linhas:,}".replace(",", "."),
            time.time() - inicio,
        )
    except Exception as e:
        pg.rollback()
        registrar(pg, origem_em, n_tabelas, n_linhas, time.time() - inicio, "ERRO", str(e)[:2000])
        log.error("FALHOU: %s", e)
        raise
    finally:
        pg.close()


if __name__ == "__main__":
    try:
        main(forcar="--forcar" in sys.argv)
    except Exception:
        sys.exit(1)
