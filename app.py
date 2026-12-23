"""Plataforma de consulta contábil – ponto de entrada.

Para rodar:  streamlit run app.py
"""

import time

import streamlit as st

from core import auth, config, db, ia, ui

st.set_page_config(
    page_title=config.SIGLA,
    page_icon=ui.icone(),
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.logo(ui.logo(), size="large")
ui.aplicar_estilo()

if auth.precisa_entrar():
    # Sem login, o menu não aparece (nem o de uma sessão anterior): só a tela de entrada.
    st.navigation([st.Page(auth.exigir_login, title="Entrar", url_path="entrar")], position="hidden").run()
    st.stop()

perfil = auth.perfil()
if perfil == "tela":
    st.session_state.setdefault("modo_tv", True)

resumo = st.Page("paginas/painel.py", title="Resumo do ano", icon=":material/insights:", default=True)
tv = [resumo]
secoes = {"Visão geral": [resumo]}
# Assistente de IA: para administradores e usuários (nunca na TV). Sem a chave da IA no servidor,
# só o administrador vê a página, que avisa que ele ainda não foi ligado.
if perfil == "admin" or (perfil == "usuario" and ia.configurada()):
    secoes["Visão geral"].append(
        st.Page("paginas/assistente.py", title="Assistente de consultas", icon=":material/forum:")
    )
if perfil != "tela":
    secoes["Consultas"] = [
        st.Page("paginas/balancete.py", title="Balancete", icon=":material/table_chart:"),
        st.Page("paginas/razao.py", title="Razão", icon=":material/receipt_long:"),
        st.Page("paginas/orcado_realizado.py", title="Orçado x realizado", icon=":material/compare_arrows:"),
    ]
if config.EDUCACAO_ORIGEM:
    matriculas = st.Page("paginas/matriculas.py", title="Matrículas e metas", icon=":material/school:")
    inadimplencia = st.Page(
        "paginas/inadimplencia.py", title="Inadimplência e recebimentos", icon=":material/account_balance_wallet:"
    )
    secoes["Educação básica"] = [matriculas, inadimplencia]
    tv += [matriculas, inadimplencia]
# Consulta livre e dicionário saíram do menu na 0.14.1 (menos caminhos até os dados).
if perfil == "admin":
    secoes["Administração"] = [st.Page("paginas/usuarios.py", title="Usuários", icon=":material/group:")]
if perfil != "tela":
    secoes["Conta"] = [st.Page("paginas/minha_conta.py", title="Minha conta", icon=":material/person:")]

pagina = st.navigation(secoes, position="top")

ui.barra_topo()


@st.fragment(run_every="60s")
def modo_tv():
    """Na TV: recarrega sozinho quando chegam dados novos e, se escolhido, alterna entre as telas."""
    if not st.session_state.get("modo_tv"):
        return
    versao = db.versao_dados()
    anterior = st.session_state.setdefault("versao_dados", versao)
    if versao != anterior:
        st.session_state["versao_dados"] = versao
        st.cache_data.clear()
        st.rerun(scope="app")
    minutos = st.session_state.get("tv_intervalo", 0)
    if minutos and len(tv) > 1:
        agora = time.time()
        desde = st.session_state.setdefault("tv_desde", agora)
        if agora - desde >= minutos * 60:
            st.session_state["tv_desde"] = agora
            atual = next((i for i, p in enumerate(tv) if p.url_path == pagina.url_path), -1)
            st.switch_page(tv[(atual + 1) % len(tv)])


modo_tv()

try:
    pagina.run()
except Exception as erro:  # st.stop() e st.rerun() não são Exception: seguem normalmente
    ui.mostrar_erro(erro, pagina.title)

ui.rodape()
