"""Assistente de consultas: perguntas em português, respostas com os números do sistema contábil."""

import streamlit as st

from core import config, db, ia, ui

ui.cabecalho(
    "Assistente de consultas",
    "Pergunte em português, como perguntaria a alguém da contabilidade. "
    f"A resposta usa os dados do {config.SISTEMA_ORIGEM} copiados para este servidor.",
)

if not ia.configurada():
    st.info(
        "O assistente ainda não foi configurado. O responsável técnico precisa informar o provedor "
        "e a chave da IA no arquivo de configuração do servidor (IA_PROVEDOR e IA_CHAVE)."
    )
    st.stop()

# Entidade considerada nas perguntas
ents = db.entidades()
nomes = dict(zip(ents["entidadecod"], ents["entidadenome"], strict=False))
c1, c2 = st.columns([3, 1])
with c1:
    entidade = ui.filtro_entidade(chave="entidade_assistente")
with c2:
    st.write("")
    if st.button("Nova conversa", width="stretch"):
        st.session_state["conversa"] = []
        st.rerun()

conversa = st.session_state.setdefault("conversa", [])

EXEMPLOS = config.EXEMPLOS_IA


def mostrar(item, indice):
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(item["pergunta"])
    with st.chat_message("assistant", avatar=":material/table_chart:"):
        if item["tipo"] == "erro":
            st.warning(item["texto"])
        else:
            st.markdown(item["texto"])
        df = item.get("dados")
        if df is not None and not df.empty:
            valores = [c for c in df.select_dtypes("number").columns]
            ui.tabela(df, valores)
            col_a, col_b = st.columns([4, 1])
            with col_b:
                ui.botao_excel(df, f"consulta_{indice + 1}", chave=f"xls_{indice}")
        if item.get("sql"):
            with st.expander("Como este resultado foi calculado"):
                if item.get("explicacao"):
                    st.write(item["explicacao"])
                st.code(item["sql"], language="sql")


if not conversa:
    st.markdown("**Exemplos de perguntas**")
    cols = st.columns(2)
    for i, exemplo in enumerate(EXEMPLOS):
        if cols[i % 2].button(exemplo, key=f"ex_{i}", width="stretch"):
            st.session_state["pergunta_pendente"] = exemplo
            st.rerun()

for i, item in enumerate(conversa):
    mostrar(item, i)

pergunta = st.chat_input("Escreva sua pergunta. Ex.: total gasto com manutenção predial em 2026")
pergunta = pergunta or st.session_state.pop("pergunta_pendente", None)

if pergunta:
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(pergunta)
    with st.chat_message("assistant", avatar=":material/table_chart:"), st.spinner("Consultando os dados..."):
        try:
            r = ia.perguntar(
                pergunta,
                entidade,
                nomes.get(entidade, ""),
                db.anos(entidade),
                historico=[c for c in conversa if c["tipo"] == "resposta"],
            )
        except Exception as e:
            r = {
                "tipo": "erro",
                "sql": None,
                "explicacao": None,
                "dados": None,
                "texto": "Não foi possível falar com o serviço de IA agora. Tente novamente em instantes. "
                f"Detalhe técnico: {str(e)[:200]}",
            }
    conversa.append({"pergunta": pergunta, **r})
    st.rerun()

st.caption(
    "O assistente pode interpretar a pergunta de forma diferente da esperada. "
    'Confira em "Como este resultado foi calculado" e, para decisões, confirme no Balancete ou no Razão.'
)
