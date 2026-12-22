"""Plataforma de consulta contábil – ponto de entrada.

Para rodar:  streamlit run app.py
"""

import streamlit as st

from core import auth, config, ui

st.set_page_config(
    page_title=f"{config.SISTEMA} – {config.SIGLA}",
    layout="wide",
    initial_sidebar_state="expanded",
)

ui.aplicar_estilo()
auth.exigir_login()  # para aqui até a pessoa entrar

secoes = {
    "Visão geral": [
        st.Page("paginas/painel.py", title="Resumo do ano", default=True),
        st.Page("paginas/assistente.py", title="Assistente de consultas"),
    ],
    "Consultas": [
        st.Page("paginas/balancete.py", title="Balancete"),
        st.Page("paginas/razao.py", title="Razão"),
        st.Page("paginas/orcado_realizado.py", title="Orçado x realizado"),
    ],
    "Dados": [
        st.Page("paginas/explorador.py", title="Consulta livre de tabelas"),
        st.Page("paginas/dicionario.py", title="Dicionário de dados"),
    ],
}
if config.EDUCACAO_ORIGEM:
    secoes["Educação básica"] = [
        st.Page("paginas/matriculas.py", title="Matrículas e metas"),
        st.Page("paginas/inadimplencia.py", title="Inadimplência e recebimentos"),
    ]
if auth.eh_admin():
    secoes["Administração"] = [st.Page("paginas/usuarios.py", title="Usuários")]
secoes["Conta"] = [st.Page("paginas/minha_conta.py", title="Minha conta")]

paginas = st.navigation(secoes)

ui.barra_topo()
ui.rodape_menu()
paginas.run()
