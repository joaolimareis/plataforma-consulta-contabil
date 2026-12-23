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

import json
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

from core import config, educacao  # noqa: E402

SCHEMAS = config.ORIGENS
IGNORAR = config.IGNORAR
TABELA_CONTROLE = config.TABELA_CONTROLE
MAX_LINHAS_POR_TABELA = config.MAX_LINHAS_POR_TABELA
LOTE = 50_000  # linhas baixadas por vez
TRAVA = 73519  # número da trava no PostgreSQL que impede duas cargas ao mesmo tempo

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


ARQUIVO_LOGIN = os.environ.get("DATABRICKS_ARQUIVO_LOGIN", "/app/credenciais/databricks_login.json")


class LoginVencido(RuntimeError):
    """O login salvo não pôde ser renovado: alguém precisa entrar de novo pelo navegador."""


def _arquivo_login(interativo: bool):
    """Guarda o login do navegador (token de renovação) num arquivo legível só pelo dono."""
    from databricks.sql.experimental.oauth_persistence import OAuthPersistence, OAuthToken

    class ArquivoLogin(OAuthPersistence):
        def persist(self, hostname, token):
            caminho = Path(ARQUIVO_LOGIN)
            caminho.parent.mkdir(parents=True, exist_ok=True)
            temporario = caminho.with_suffix(".tmp")
            fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(
                    {
                        "hostname": hostname,
                        "access_token": token.access_token,
                        "refresh_token": token.refresh_token,
                        "salvo_em": datetime.now(FUSO).isoformat(timespec="seconds"),
                    },
                    f,
                )
            os.replace(temporario, caminho)  # troca de uma vez: nunca fica um arquivo pela metade

        def read(self, hostname):
            try:
                dados = json.loads(Path(ARQUIVO_LOGIN).read_text())
                if dados["hostname"] != hostname:
                    raise ValueError(f"o login salvo é de outro endereço ({dados['hostname']})")
                return OAuthToken(dados["access_token"], dados["refresh_token"])
            except Exception as e:
                if interativo:
                    return None  # vai pedir login pelo navegador
                # Na carga agendada, nunca cair no login pelo navegador (ficaria esperando para sempre)
                raise LoginVencido(f"Login salvo do Databricks ilegível: {e}") from e

    return ArquivoLogin()


def conectar_databricks(entrar: bool = False):
    """Conecta ao Databricks. Ordem de preferência:

    1. usuário de serviço (DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET);
    2. token (DATABRICKS_TOKEN);
    3. login de uma pessoa pelo navegador (--entrar), que fica salvo e é renovado
       sozinho nas cargas seguintes, enquanto o Databricks aceitar a renovação.
    """
    from databricks import sql

    host = os.environ["DATABRICKS_HOST"].replace("https://", "").strip("/")
    http_path = os.environ["DATABRICKS_HTTP_PATH"]

    client_id = os.environ.get("DATABRICKS_CLIENT_ID", "").strip()
    token = os.environ.get("DATABRICKS_TOKEN", "").strip()
    if token.startswith("dapixxxx"):  # texto de exemplo do .env.example
        token = ""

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
    if token:
        return sql.connect(server_hostname=host, http_path=http_path, access_token=token)

    entrar = entrar or os.environ.get("DATABRICKS_LOGIN_NAVEGADOR", "").strip().lower() == "sim"
    if entrar:
        # O endereço de login aparece na tela e deve ser aberto no navegador (porta 8020 pelo túnel).
        return sql.connect(
            server_hostname=host,
            http_path=http_path,
            auth_type="databricks-oauth",
            experimental_oauth_persistence=_arquivo_login(interativo=True),
        )
    if not Path(ARQUIVO_LOGIN).exists():
        # Sem isso, a biblioteca tenta login pelo navegador e fica esperando para sempre.
        raise LoginVencido(
            "Nenhuma credencial do Databricks: preencha DATABRICKS_CLIENT_ID/SECRET no .env "
            "ou faça o login uma vez com scripts/entrar_databricks.sh."
        )
    try:
        return sql.connect(
            server_hostname=host,
            http_path=http_path,
            auth_type="databricks-oauth",
            experimental_oauth_persistence=_arquivo_login(interativo=False),
        )
    except LoginVencido:
        raise
    except Exception as e:
        raise LoginVencido(
            f"O login salvo do Databricks não pôde ser renovado ({str(e)[:300]}). "
            "Faça o login de novo com scripts/entrar_databricks.sh."
        ) from e


class _CursorContado:
    """Cursor da origem que conta as consultas (para o log mostrar quantas cada carga fez)."""

    def __init__(self, cursor, contador):
        self._cursor = cursor
        self._contador = contador

    def execute(self, *a, **k):
        self._contador[0] += 1
        return self._cursor.execute(*a, **k)

    def __getattr__(self, nome):
        return getattr(self._cursor, nome)


@contextlib.contextmanager
def sessao_origem(conectar_origem, entrar=False):
    """Abre UMA conexão com a origem para a carga inteira e garante que ela seja fechada,
    mesmo se a carga falhar no meio. O log registra a abertura, o fechamento e o nº de consultas."""
    t0 = time.time()
    contador = [0]
    db = conectar_origem(entrar=True) if entrar else conectar_origem()
    log.info("Conexão com o Databricks aberta.")
    cursores = []

    def novo_cursor():
        c = db.cursor()
        cursores.append(c)
        return _CursorContado(c, contador)

    try:
        yield novo_cursor
    finally:
        for c in cursores:
            with contextlib.suppress(Exception):
                c.close()
        with contextlib.suppress(Exception):
            db.close()
        log.info("Conexão com o Databricks fechada: %d consultas em %.0fs.", contador[0], time.time() - t0)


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


def descrever(cur_db, tabela_sql):
    """Colunas de uma tabela (DESCRIBE): nome, tipo e descrição, na ordem da origem."""
    cur_db.execute(f"DESCRIBE TABLE {tabela_sql}")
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
    return colunas


def listar_colunas(cur_db, catalogo, schema):
    """Lista tabelas e colunas com SHOW TABLES + DESCRIBE (bem mais rápido que information_schema)."""
    log.info("Listando as tabelas de %s.%s ...", catalogo, schema)
    cur_db.execute(f"SHOW TABLES IN {catalogo}.{schema}")
    nomes = sorted(r[1] for r in cur_db.fetchall() if r[1] not in IGNORAR)
    log.info("%d tabelas encontradas.", len(nomes))
    return {tabela: descrever(cur_db, f"{catalogo}.{schema}.`{tabela}`") for tabela in nomes}


class TabelaGrandeDemais(Exception):
    pass


def copiar_tabela(cur_db, pg, origem, tabela, colunas, onde="", pseudonimizar=()):
    """Baixa a tabela em lotes e grava em carga.<tabela>. Retorna o nº de linhas.

    onde: filtro SQL acrescentado à consulta na origem (ex.: " WHERE ...").
    pseudonimizar: colunas trocadas por um código irreversível antes de gravar."""
    nomes = ", ".join(c["coluna"] for c in colunas)
    defs = ", ".join(f"{c['coluna']} {tipo_pg(c['tipo'])}" for c in colunas)
    selecao = ", ".join(f"`{c['original']}`" for c in colunas)

    with pg.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS carga.{tabela}")
        cur.execute(f"CREATE TABLE carga.{tabela} ({defs})")

    log.info("Baixando %s ...", tabela)
    cur_db.execute(f"SELECT {selecao} FROM {origem}.{tabela}{onde}")
    trocar = [i for i, c in enumerate(colunas) if c["coluna"] in pseudonimizar]
    total, proximo_aviso = 0, 500_000
    with pg.cursor() as cur, cur.copy(f"COPY carga.{tabela} ({nomes}) FROM STDIN") as copia:
        while True:
            lote = cur_db.fetchmany_arrow(LOTE)
            if lote.num_rows == 0:
                break
            colunas_py = [col.to_pylist() for col in lote.columns]
            for i in trocar:
                colunas_py[i] = [educacao.pseudonimo(v) for v in colunas_py[i]]
            for linha in zip(*colunas_py, strict=False):
                copia.write_row(linha)
            total += lote.num_rows
            if total > MAX_LINHAS_POR_TABELA:
                raise TabelaGrandeDemais(f"{tabela} passou de {MAX_LINHAS_POR_TABELA:,} linhas".replace(",", "."))
            if total >= proximo_aviso:
                log.info("   %s: %s linhas até agora...", tabela, f"{total:,}".replace(",", "."))
                proximo_aviso += 500_000
    return total


def publicar(pg, destino, tabela, indices=None):
    """Cria índices na tabela nova e troca com a antiga numa única transação."""
    with pg.cursor() as cur:
        for i, cols in enumerate((INDICES if indices is None else indices).get(tabela, [])):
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


def _origem_sql(origem: str) -> str:
    """ "catalogo.schema" -> "catalogo.`schema`" (o schema pode começar com número)."""
    catalogo, schema = origem.split(".", 1)
    return f"{catalogo}.`{schema}`"


def sincronizar_educacao(cur_db, pg):
    """Copia a lista fechada de tabelas da educação básica (core/educacao.py), só das escolas
    das entidades permitidas e sem dados pessoais. Retorna (tabelas, linhas, dicionário)."""
    origem = _origem_sql(config.EDUCACAO_ORIGEM)
    destino = config.EDUCACAO_DESTINO
    with pg.cursor() as cur:
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {destino}")
        cur.execute(f"GRANT USAGE ON SCHEMA {destino} TO leitura_plataforma")
    pg.commit()
    escolas = educacao.filtro_escolas(origem, config.ENTIDADES_PERMITIDAS)
    n_tabelas, n_linhas, dicionario = 0, 0, []
    for tabela, permitidas in educacao.TABELAS.items():
        t0 = time.time()
        existentes = descrever(cur_db, f"{origem}.`{tabela}`")
        colunas = [c for c in existentes if c["coluna"] in permitidas]
        faltando = sorted(set(permitidas) - {c["coluna"] for c in colunas})
        if faltando:
            log.warning("   %s: colunas que não existem mais na origem: %s", tabela, ", ".join(faltando))
        if not colunas:
            log.warning("   %s: nenhuma coluna permitida encontrada; tabela não copiada.", tabela)
            continue
        for c in colunas:
            if c["coluna"] in educacao.PSEUDONIMIZAR:
                c["tipo"], c["descricao"] = "STRING", "Código do aluno trocado por pseudônimo (não identifica a pessoa)"
        col_escola = educacao.FILTRO_ESCOLA.get(tabela)
        onde = f" WHERE `{col_escola}` IN ({escolas})" if col_escola else ""
        linhas = copiar_tabela(cur_db, pg, origem, tabela, colunas, onde, educacao.PSEUDONIMIZAR)
        publicar(pg, destino, tabela, educacao.INDICES)
        n_tabelas += 1
        n_linhas += linhas
        log.info(
            "OK  %s -> %s.%s  (%s linhas, %.0fs)",
            tabela,
            destino,
            tabela,
            f"{linhas:,}".replace(",", "."),
            time.time() - t0,
        )
        dicionario += [(destino, tabela, c["coluna"], c["tipo"], c["descricao"], c["ordem"]) for c in colunas]
    guardar_historico_inadimplencia(pg, destino)
    return n_tabelas, n_linhas, dicionario


def guardar_historico_inadimplencia(pg, destino):
    """A origem guarda só a posição do dia: aqui cada posição copiada fica guardada para sempre."""
    fonte = f"{destino}.fato_inadimplencia_financeira"
    chave = ["data", "ano", "escola_id", "tipo_conta_a_receber_id"]
    with pg.cursor() as cur:
        cur.execute("SELECT to_regclass(%s) IS NOT NULL", (fonte,))
        if not cur.fetchone()[0]:
            return
        cur.execute(f"CREATE TABLE IF NOT EXISTS {destino}.historico_inadimplencia (LIKE {fonte})")
        cur.execute(
            f"CREATE UNIQUE INDEX IF NOT EXISTS ux_historico_inadimplencia "
            f"ON {destino}.historico_inadimplencia ({', '.join(chave)})"
        )
        cur.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = %s "
            "AND table_name = 'historico_inadimplencia' ORDER BY ordinal_position",
            (destino,),
        )
        colunas = [r[0] for r in cur.fetchall()]
        valores = [c for c in colunas if c not in chave]
        lista = ", ".join(colunas)
        atualiza = ", ".join(f"{c} = EXCLUDED.{c}" for c in valores) or "data = EXCLUDED.data"
        cur.execute(
            f"INSERT INTO {destino}.historico_inadimplencia ({lista}) SELECT {lista} FROM {fonte} "
            f"ON CONFLICT ({', '.join(chave)}) DO UPDATE SET {atualiza}"
        )
        cur.execute(f"GRANT SELECT ON {destino}.historico_inadimplencia TO leitura_plataforma")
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


def main(forcar=False, conectar_origem=conectar_databricks, entrar=False):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Esconde as mensagens internas da biblioteca ("POST request... OK" a cada 5 segundos)
    _silenciar_bibliotecas()
    # O endereço de login (modo navegador) continua aparecendo
    logging.getLogger("databricks.sql.auth.oauth").setLevel(logging.INFO)
    inicio = time.time()
    pg = conectar_postgres()
    with pg.cursor() as cur:  # uma carga por vez (madrugada, pedido do botão, manual)
        cur.execute("SELECT pg_try_advisory_lock(%s)", (TRAVA,))
        livre = cur.fetchone()[0]
    pg.commit()
    if not livre:
        log.info("Outra carga já está em andamento. Nada a fazer agora.")
        pg.close()
        return
    origem_em, n_tabelas, n_linhas = None, 0, 0
    pulou = []
    avisos = []
    try:
        with pg.cursor() as cur:
            cur.execute("CREATE SCHEMA IF NOT EXISTS carga")
            cur.execute("CREATE SCHEMA IF NOT EXISTS plataforma")
            cur.execute("SELECT to_regclass('plataforma.log_copia') IS NOT NULL")
            tem_log = cur.fetchone()[0]
            ja_feito = False
            if tem_log and not forcar and not entrar:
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

        with sessao_origem(conectar_origem, entrar) as novo_cursor:
            cur_db = novo_cursor()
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
                        cur_db = novo_cursor()  # cancela a consulta no Databricks e segue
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

            if config.EDUCACAO_ORIGEM:
                try:
                    t, n, dic_edu = sincronizar_educacao(cur_db, pg)
                    n_tabelas += t
                    n_linhas += n
                    dicionario += dic_edu
                except Exception as e:  # a contabilidade já copiada continua valendo
                    pg.rollback()
                    log.error("Educação básica não foi copiada: %s", e)
                    avisos.append(f"Educação básica não copiada: {str(e)[:500]}")

            gravar_dicionario(pg, dicionario)

        registrar(
            pg,
            origem_em,
            n_tabelas,
            n_linhas,
            time.time() - inicio,
            "OK",
            "; ".join(([f"Tabelas puladas por tamanho: {', '.join(pulou)}"] if pulou else []) + avisos) or None,
        )
        log.info(
            "Concluído: %d tabelas, %s linhas em %.0fs",
            n_tabelas,
            f"{n_linhas:,}".replace(",", "."),
            time.time() - inicio,
        )
    except Exception as e:
        pg.rollback()
        status = "LOGIN_VENCIDO" if isinstance(e, LoginVencido) else "ERRO"
        registrar(pg, origem_em, n_tabelas, n_linhas, time.time() - inicio, status, str(e)[:2000])
        log.error("FALHOU: %s", e)
        raise
    finally:
        pg.close()


def atender_pedidos(conectar_origem=conectar_databricks):
    """Atende o botão "Buscar dados novos": roda a carga se houver pedido pendente."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    pg = conectar_postgres()
    try:
        with pg.cursor() as cur:
            cur.execute("SELECT to_regclass('acesso.pedidos_carga') IS NOT NULL")
            if not cur.fetchone()[0]:
                return
            cur.execute(
                """SELECT id, pedido_por FROM acesso.pedidos_carga WHERE situacao = 'pendente'
                   ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"""
            )
            pedido = cur.fetchone()
            if not pedido:
                pg.rollback()
                return
            cur.execute(
                "UPDATE acesso.pedidos_carga SET situacao = 'em andamento', iniciado_em = now() WHERE id = %s",
                (pedido[0],),
            )
        pg.commit()
        log.info("Pedido de carga %s, feito por %s.", pedido[0], pedido[1])
        try:
            main(forcar=True, conectar_origem=conectar_origem)
            situacao, mensagem = "concluido", None
        except Exception as e:
            situacao, mensagem = "erro", str(e)[:500]
        with pg.cursor() as cur:
            cur.execute(
                "UPDATE acesso.pedidos_carga SET situacao = %s, concluido_em = now(), mensagem = %s WHERE id = %s",
                (situacao, mensagem, pedido[0]),
            )
        pg.commit()
    finally:
        pg.close()


def _silenciar_bibliotecas():
    # Sem as mensagens internas ("POST request... OK" a cada 5 segundos) e sem os avisos de
    # lentidão/tentativa do download, que trazem endereços temporários de acesso aos arquivos.
    for nome in ("databricks", "urllib3"):
        logging.getLogger(nome).setLevel(logging.ERROR)


if __name__ == "__main__":
    try:
        if "--pedidos" in sys.argv:
            _silenciar_bibliotecas()
            atender_pedidos()
        else:
            main(forcar="--forcar" in sys.argv, entrar="--entrar" in sys.argv)
    except Exception:
        sys.exit(1)
