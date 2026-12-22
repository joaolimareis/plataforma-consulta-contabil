import streamlit as st

from core import auth, ui

u = auth.usuario_atual()
if not u:
    st.stop()
ui.cabecalho("Minha conta")

with st.container(border=True):
    c1, c2, c3 = st.columns(3)
    c1.markdown(f"**Nome**  \n{u['nome']}")
    c2.markdown(f"**E-mail**  \n{u['email']}")
    c3.markdown(f"**Perfil**  \n{auth.PERFIS.get(u['perfil'], u['perfil'])}")
    st.caption(
        {"microsoft": "Você entrou com a conta Microsoft.", "senha": "Você entrou com e-mail e senha."}.get(
            u["metodo"], ""
        )
    )

cadastro = auth.buscar_usuario(u["email"]) if u["metodo"] != "dev" else None
if cadastro and cadastro["metodo"] != "microsoft":
    ui.secao("Trocar senha")
    with st.form("minha_senha", clear_on_submit=True):
        atual = st.text_input(
            "Senha atual",
            type="password",
            help="Se você nunca definiu senha (só usa Microsoft), peça uma senha temporária ao administrador.",
        )
        nova = st.text_input("Nova senha", type="password", help="Pelo menos 10 caracteres, com letras e números.")
        repetir = st.text_input("Repita a nova senha", type="password")
        ok = st.form_submit_button("Salvar nova senha", type="primary")
    if ok:
        problema = (
            (None if auth.conferir_senha(atual, cadastro["senha_hash"]) else "A senha atual está incorreta.")
            or auth.validar_senha_nova(nova)
            or (None if nova == repetir else "As senhas não são iguais.")
        )
        if problema:
            st.error(problema)
        else:
            auth.definir_senha(u["email"], nova, temporaria=False, autor=u["email"])
            st.success("Senha alterada.")

st.write("")
st.button("Sair da plataforma", on_click=auth.sair)
