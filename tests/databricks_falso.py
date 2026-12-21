"""Databricks simulado para os testes: lê de um PostgreSQL com os dados de exemplo
e responde às mesmas consultas que a sincronização faz (SHOW TABLES, DESCRIBE, SELECT)."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import psycopg
import pyarrow as pa

ESTRUTURA = pd.read_csv(Path(__file__).resolve().parents[1] / "dados_exemplo" / "estrutura_tabelas.tsv", sep="\t")


class CursorFalso:
    def __init__(self, url_origem: str, status_controle: str = "SUCCEEDED"):
        self.pg = psycopg.connect(url_origem)
        self.status_controle = status_controle
        self.linhas, self.arrow, self.pos = [], None, 0

    def execute(self, sql):
        sql = sql.strip()
        if sql.startswith("SELECT status"):
            self.linhas = [(self.status_controle, datetime.now(UTC))]
        elif sql.startswith("SHOW TABLES"):
            self.linhas = [("schema", t, False) for t in ESTRUTURA.table_name.unique()]
        elif sql.startswith("DESCRIBE TABLE"):
            tabela = sql.split(".")[-1].strip("`")
            self.linhas = [
                (r.column_name, r.data_type, None if r.comment == "null" else r.comment)
                for r in ESTRUTURA[ESTRUTURA.table_name == tabela].itertuples()
            ]
            self.linhas += [("", "", ""), ("# Detailed Table Information", "", "")]
        else:  # SELECT `Col1`, `Col2` FROM catalogo.schema.tabela
            cols = [c.lower() for c in re.findall(r"`([^`]+)`", sql)]
            tabela = sql.split(".")[-1].strip("`")
            with self.pg.cursor() as cur:
                cur.execute(f"SELECT {', '.join(cols)} FROM contabil.{tabela}")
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
    def __init__(self, url_origem: str, status_controle: str = "SUCCEEDED"):
        self.url, self.status = url_origem, status_controle

    def cursor(self):
        return CursorFalso(self.url, self.status)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass
