"""Administração de usuários: quem pode entrar, com qual perfil e por qual método."""

import pandas as pd
import streamlit as st

from core import auth, exportar, ui

if not auth.eh_admin():
    st.error("Esta tela é só para administradores.")
    st.stop()

eu = auth.usuario_atual()["email"]
ui.cabecalho("Usuários", "Quem pode entrar na plataforma, com qual perfil e por qual forma de login.")

aba_lista, aba_novo, aba_registro = st.tabs(["Usuários cadastrados", "Adicionar usuário", "Registro de acessos"])


def _mostrar_senha(email: str, senha: str):
    st.success(f"Senha temporária de {email}:")
    st.code(senha, language=None)
    st.caption("Ela aparece só agora. Envie à pessoa por um canal seguro; no primeiro acesso, ela precisará trocar.")


# ---------------------------------------------------------------------------
with aba_lista:
    df = auth.listar_usuarios()
    if df.empty:
        st.info("Nenhum usuário cadastrado.")
    else:
        vis = pd.DataFrame(
            {
                "E-mail": df["email"],
                "Nome": df["nome"],
                "Perfil": df["perfil"].map(auth.PERFIS),
                "Login": df["metodo"].map(auth.METODOS),
                "Situação": df["ativo"].map({True: "Ativo", False: "Inativo"}),
                "Último acesso": pd.to_datetime(df["ultimo_acesso"]).dt.strftime("%d/%m/%Y %H:%M").fillna("Nunca"),
                "Bloqueado até": pd.to_datetime(df["bloqueado_ate"]).dt.strftime("%d/%m/%Y %H:%M").fillna(""),
            }
        )
        st.dataframe(vis, hide_index=True, width="stretch", height=min(36 + 35 * len(vis), 420))

        ui.secao("Editar usuário")
        escolhido = st.selectbox(
            "Usuário", df["email"].tolist(), format_func=lambda e: f"{e} – {df.set_index('email').at[e, 'nome']}"
        )
        u = df.set_index("email").loc[escolhido]
        proprio = escolhido == eu
        with st.form(f"editar_{escolhido}"):
            c1, c2, c3, c4 = st.columns([3, 1.4, 1.6, 1])
            nome = c1.text_input("Nome", value=u["nome"])
            perfil = c2.selectbox(
                "Perfil",
                list(auth.PERFIS),
                index=list(auth.PERFIS).index(u["perfil"]),
                format_func=auth.PERFIS.get,
                disabled=proprio,
            )
            metodo = c3.selectbox(
                "Login", list(auth.METODOS), index=list(auth.METODOS).index(u["metodo"]), format_func=auth.METODOS.get
            )
            c4.write("")
            ativo = c4.checkbox("Ativo", value=bool(u["ativo"]), disabled=proprio)
            if proprio:
                st.caption("Você não pode tirar o seu próprio perfil de administrador nem se desativar.")
            salvar = st.form_submit_button("Salvar alterações", type="primary")
        if salvar:
            admins = df[(df["perfil"] == "admin") & df["ativo"]]
            if u["perfil"] == "admin" and (perfil != "admin" or not ativo) and len(admins) <= 1:
                st.error("É preciso manter pelo menos um administrador ativo.")
            else:
                auth.salvar_usuario(
                    escolhido,
                    nome,
                    perfil if not proprio else u["perfil"],
                    metodo,
                    ativo if not proprio else True,
                    autor=eu,
                )
                st.success("Alterações salvas.")
                st.rerun()

        b1, b2, b3, _ = st.columns([1.3, 1, 1, 2])
        if u["metodo"] != "microsoft" and b1.button("Gerar senha temporária", width="stretch"):
            nova = auth.senha_temporaria()
            auth.definir_senha(escolhido, nova, temporaria=True, autor=eu)
            _mostrar_senha(escolhido, nova)
        if pd.notna(u["bloqueado_ate"]) and b2.button("Desbloquear", width="stretch"):
            auth.desbloquear(escolhido, autor=eu)
            st.rerun()
        if not proprio:
            with b3.popover("Excluir", width="stretch"):
                st.write(f"Excluir **{escolhido}**? Para só impedir o acesso, prefira desmarcar **Ativo**.")
                if st.button("Confirmar exclusão", type="primary"):
                    auth.excluir_usuario(escolhido, autor=eu)
                    st.rerun()

# ---------------------------------------------------------------------------
with aba_novo:
    with st.form("novo_usuario", clear_on_submit=True):
        c1, c2 = st.columns(2)
        email = c1.text_input("E-mail", placeholder="nome@instituicao.edu.br")
        nome = c2.text_input("Nome")
        c3, c4 = st.columns(2)
        perfil = c3.selectbox(
            "Perfil",
            list(auth.PERFIS),
            index=1,
            format_func=auth.PERFIS.get,
            help="Administradores também gerenciam usuários.",
        )
        metodo = c4.selectbox(
            "Login",
            list(auth.METODOS),
            format_func=auth.METODOS.get,
            help="Com senha, a plataforma gera uma senha temporária para o primeiro acesso.",
        )
        criar = st.form_submit_button("Adicionar usuário", type="primary")
    if criar:
        email = email.strip().lower()
        if "@" not in email or not nome.strip():
            st.error("Informe um e-mail válido e o nome.")
        elif auth.buscar_usuario(email):
            st.error("Esse e-mail já está cadastrado. Edite-o na aba Usuários cadastrados.")
        else:
            auth.salvar_usuario(email, nome, perfil, metodo, True, autor=eu)
            st.success(f"{email} adicionado.")
            if metodo != "microsoft":
                senha = auth.senha_temporaria()
                auth.definir_senha(email, senha, temporaria=True, autor=eu)
                _mostrar_senha(email, senha)

# ---------------------------------------------------------------------------
with aba_registro:
    reg = auth.ultimos_registros()
    nomes_eventos = {
        "login": "Entrou",
        "logout": "Saiu",
        "falha_login": "Tentativa recusada",
        "usuario_salvo": "Usuário salvo",
        "usuario_excluido": "Usuário excluído",
        "senha_temporaria": "Senha temporária gerada",
        "senha_alterada": "Senha alterada",
        "usuario_desbloqueado": "Usuário desbloqueado",
        "admin_criado": "Administrador criado",
    }
    if reg.empty:
        st.info("Nenhum registro ainda.")
    else:
        reg = reg.assign(evento=reg["evento"].map(lambda e: nomes_eventos.get(e, e)))
        so_falhas = st.checkbox("Só tentativas recusadas")
        if so_falhas:
            reg = reg[reg["evento"] == "Tentativa recusada"]
        vis = reg.rename(columns={"quando": "Quando", "email": "E-mail", "evento": "Evento", "detalhe": "Detalhe"})
        st.dataframe(
            vis,
            hide_index=True,
            width="stretch",
            height=480,
            column_config={"Quando": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")},
        )
        exportar.botoes(
            vis,
            "Registro de acessos",
            "registro_de_acessos",
            ["Últimos 300 eventos"] + (["Só tentativas recusadas"] if so_falhas else []),
        )
