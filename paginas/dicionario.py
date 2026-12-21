import streamlit as st

from core import db, exportar, ui

ui.cabecalho("Dicionário de dados", "Significado de cada tabela e coluna disponível para consulta.")

dic = db.dicionario()
if dic.empty:
    st.info("O dicionário ainda não foi copiado. Ele é gerado pelo job diário do Databricks.")
    st.stop()

busca = st.text_input("Buscar termo", placeholder="Ex.: saldo, departamento, lote")
tabelas = ["Todas as tabelas"] + sorted(dic["tabela"].unique())
tabela = st.selectbox("Tabela", tabelas)

df = dic
if tabela != "Todas as tabelas":
    df = df[df["tabela"] == tabela]
if busca:
    b = busca.lower()
    df = df[
        df["coluna"].str.lower().str.contains(b)
        | df["descricao"].fillna("").str.lower().str.contains(b)
        | df["tabela"].str.lower().str.contains(b)
    ]

ui.tabela(
    df[["tabela", "coluna", "tipo", "descricao"]].rename(
        columns={"tabela": "Tabela", "coluna": "Coluna", "tipo": "Tipo", "descricao": "Descrição"}
    ),
    altura=600,
)
exportar.botoes(
    df[["tabela", "coluna", "tipo", "descricao"]].rename(
        columns={"tabela": "Tabela", "coluna": "Coluna", "tipo": "Tipo", "descricao": "Descrição"}
    ),
    "Dicionário de dados",
    "dicionario_de_dados",
    [f"Tabela: {tabela}"] + ([f'Busca: "{busca}"'] if busca else []),
)
