"""Databricks simulado para os testes: lê de um PostgreSQL com os dados de exemplo
e responde às mesmas consultas que a sincronização faz (SHOW TABLES, DESCRIBE, SELECT)."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import psycopg
import pyarrow as pa

TIPOS_DATABRICKS = {
    "text": "STRING",
    "character varying": "STRING",
    "bigint": "LONG",
    "integer": "INT",
    "smallint": "SHORT",
    "double precision": "DOUBLE",
    "real": "FLOAT",
    "numeric": "DECIMAL(18,2)",
    "boolean": "BOOLEAN",
    "date": "DATE",
    "timestamp without time zone": "TIMESTAMP",
}
ESTRUTURA = pd.read_csv(Path(__file__).resolve().parents[1] / "dados_exemplo" / "estrutura_tabelas.tsv", sep="\t")


class CursorFalso:
    def __init__(self, url_origem: str, status_controle: str = "SUCCEEDED", data_controle=None, contador=None):
        self.pg = psycopg.connect(url_origem)
        self.status_controle = status_controle
        self.data_controle = data_controle
        self.contador = contador if contador is not None else {}
        self.linhas, self.arrow, self.pos = [], None, 0

    def execute(self, sql):
        sql = sql.strip()
        tipo = sql.split()[0].upper()
        self.contador[tipo] = self.contador.get(tipo, 0) + 1
        # Educação: "catalogo.`schema`.tabela" (o schema vem entre crases) -> schema real no PostgreSQL
        academico = re.search(r"\w+\.`([^`]+)`\.", sql)
        if academico and sql.startswith("DESCRIBE TABLE"):
            schema, tabela = academico.group(1), sql.split(".")[-1].strip("`")
            with self.pg.cursor() as cur:
                cur.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
                    (schema, tabela),
                )
                self.linhas = [(c, TIPOS_DATABRICKS.get(t, "STRING"), None) for c, t in cur.fetchall()]
            if not self.linhas:
                raise RuntimeError(f"TABLE_OR_VIEW_NOT_FOUND: {tabela}")
            self.linhas += [("", "", ""), ("# Detailed Table Information", "", "")]
            return
        if academico:  # SELECT na origem acadêmica: roda a consulta como veio, sem catálogo e crases
            consulta = re.sub(r"\w+\.`([^`]+)`\.", r"\1.", sql).replace("`", "")
            with self.pg.cursor() as cur:
                cur.execute(consulta)
                nomes = [d.name for d in cur.description]
                dados = cur.fetchall()
            self.arrow = pa.table({c: pa.array([linha[i] for linha in dados]) for i, c in enumerate(nomes)})
            self.pos = 0
            return
        if sql.startswith("SELECT status"):
            self.linhas = [(self.status_controle, self.data_controle or datetime.now(UTC))]
        elif sql.startswith("SHOW TABLES"):
            self.linhas = [("schema", t, False) for t in ESTRUTURA.table_name.unique()]
        elif sql.startswith("DESCRIBE TABLE"):
            tabela = sql.split(".")[-1].strip("`")
            self.linhas = [
                (r.column_name, r.data_type, None if r.comment == "null" else r.comment)
                for r in ESTRUTURA[ESTRUTURA.table_name == tabela].itertuples()
            ]
            self.linhas += [("", "", ""), ("# Detailed Table Information", "", "")]
        else:  # SELECT `Col1`, `Col2` FROM catalogo.schema.tabela [WHERE ...]
            selecao, _, filtro = sql.partition(" WHERE ")
            cols = [c.lower() for c in re.findall(r"`([^`]+)`", selecao)]
            tabela = selecao.split(".")[-1].strip("`")
            onde = (" WHERE " + re.sub(r"`([^`]+)`", lambda m: m.group(1).lower(), filtro)) if filtro else ""
            with self.pg.cursor() as cur:
                cur.execute(f"SELECT {', '.join(cols)} FROM contabil.{tabela}{onde}")
                dados = cur.fetchall()
            self.arrow = (
                pa.table({c: [linha[i] for linha in dados] for i, c in enumerate(cols)})
                if dados
                else pa.table({c: pa.array([], pa.null()) for c in cols})
            )
            self.pos = 0

    def fetchone(self):
        return self.linhas[0]

    def fetchall(self):
        return self.linhas

    def fetchmany_arrow(self, n):
        parte = self.arrow.slice(self.pos, n)
        self.pos += n
        return parte

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.pg.close()


class ConexaoFalsa:
    def __init__(self, url_origem: str, status_controle: str = "SUCCEEDED", data_controle=None):
        self.url, self.status, self.data = url_origem, status_controle, data_controle
        self.fechada = False
        self.contador = {}  # consultas por tipo (SELECT, SHOW, DESCRIBE)

    def close(self):
        self.fechada = True

    def cursor(self):
        return CursorFalso(self.url, self.status, self.data, self.contador)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass
