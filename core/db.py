"""Conexão com o PostgreSQL e consultas com cache.

Os dados só mudam uma vez por dia (cópia das 05:00), então todo resultado
fica guardado em memória por 1 hora: a primeira pessoa espera alguns
milissegundos, as seguintes recebem a resposta na hora.
"""

import os

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

from core import config

CACHE_SEGUNDOS = 3600

# Entidades que a plataforma mostra (e que o assistente pode consultar): ver core/config.py
ENTIDADES_PERMITIDAS = config.ENTIDADES_PERMITIDAS


@st.cache_resource
def engine():
    """Uma única conexão (pool) compartilhada por todos os usuários."""
    url = os.environ.get("POSTGRES_URL") or st.secrets["postgres_url"]
    return create_engine(
        url,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )


@st.cache_data(ttl=CACHE_SEGUNDOS, show_spinner="Consultando...")
def consultar(sql: str, params: dict | None = None) -> pd.DataFrame:
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


# ---------------------------------------------------------------------------
# Cadastros usados nos filtros
# ---------------------------------------------------------------------------
def entidades() -> pd.DataFrame:
    """Só as entidades permitidas, na ordem configurada (a primeira é o padrão)."""
    df = consultar(
        """
        SELECT entidadecod, entidadenome FROM contabil.dimentidade
        WHERE entidadecod = ANY(:ents)
    """,
        {"ents": ENTIDADES_PERMITIDAS},
    )
    ordem = {e: i for i, e in enumerate(ENTIDADES_PERMITIDAS)}
    return df.assign(_o=df["entidadecod"].map(ordem)).sort_values("_o").drop(columns="_o").reset_index(drop=True)


def anos(entidade: str) -> list[int]:
    df = consultar(
        """
        SELECT DISTINCT ano FROM contabil.fatosaldo
        WHERE entidadecod = :e ORDER BY ano DESC
    """,
        {"e": entidade},
    )
    return df["ano"].astype(int).tolist()


def ultimo_mes(entidade: str, ano: int) -> int:
    df = consultar(
        """
        SELECT MAX(mes) AS m FROM contabil.fatosaldo
        WHERE entidadecod = :e AND ano = :a
    """,
        {"e": entidade, "a": ano},
    )
    m = df.iloc[0]["m"]
    return int(m) if pd.notna(m) else 12


def contas() -> pd.DataFrame:
    return consultar("""
        SELECT contabusinesskey, contacod, contanome_br, contapai, aceitalancamentos
        FROM contabil.dimconta
        ORDER BY contacod
    """)


def fundos() -> pd.DataFrame:
    return consultar("SELECT fundocod, fundonome_br FROM contabil.dimfundo ORDER BY fundocod")


def restricoes() -> pd.DataFrame:
    return consultar("SELECT restricaocod, restricaonome_br FROM contabil.dimrestricao ORDER BY restricaocod")


def tipos_lote() -> pd.DataFrame:
    return consultar("SELECT tipolote, tipolotedescricao FROM contabil.dimtipolote ORDER BY tipolote")


def usuarios_lote(entidade: str) -> list[str]:
    df = consultar(
        """
        SELECT DISTINCT lotecriadopor FROM contabil.fatorazao
        WHERE entidadecod = :e AND lotecriadopor IS NOT NULL AND dataid >= CURRENT_DATE - INTERVAL '2 years'
        ORDER BY 1
    """,
        {"e": entidade},
    )
    return df["lotecriadopor"].tolist()


def departamentos(entidade: str) -> pd.DataFrame:
    return consultar(
        """
        SELECT departamentobusinesskey, departamentocod, departamentonome_br
        FROM contabil.dimdepartamento
        WHERE entidadecod = :e
        ORDER BY departamentocod
    """,
        {"e": entidade},
    )


def ultima_atualizacao() -> pd.DataFrame:
    try:
        return consultar("""
            SELECT copiado_em, origem_atualizado_em
            FROM plataforma.log_copia
            WHERE status = 'OK'
            ORDER BY copiado_em DESC LIMIT 1
        """)
    except Exception:
        return pd.DataFrame()


def versao_dados():
    """Momento da última carga que deu certo, sem cache (a TV usa para saber se chegaram dados novos)."""
    try:
        with engine().connect() as conn:
            return conn.execute(text("SELECT MAX(copiado_em) FROM plataforma.log_copia WHERE status = 'OK'")).scalar()
    except Exception:
        return None


def falha_recente() -> dict | None:
    """Última tentativa de sincronização, se ela falhou depois da última que deu certo."""
    try:
        df = consultar("""
            SELECT copiado_em, status, erro
            FROM plataforma.log_copia
            WHERE copiado_em > COALESCE((SELECT max(copiado_em) FROM plataforma.log_copia WHERE status = 'OK'),
                                        '-infinity')
            ORDER BY copiado_em DESC LIMIT 1
        """)
    except Exception:
        return None
    return None if df.empty else df.iloc[0].to_dict()


def dicionario() -> pd.DataFrame:
    try:
        return consultar("""
            SELECT schema_destino, tabela, coluna, tipo, descricao, ordem
            FROM plataforma.dicionario
            ORDER BY schema_destino, tabela, ordem
        """)
    except Exception:
        return pd.DataFrame(columns=["schema_destino", "tabela", "coluna", "tipo", "descricao", "ordem"])
