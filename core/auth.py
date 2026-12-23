"""Controle de acesso: login com conta Microsoft (Entra ID) e/ou com e-mail e senha.

Regras:
  - Só entra quem está cadastrado e ativo em acesso.usuarios (o administrador controla a lista).
  - Login Microsoft: o e-mail precisa ser de um domínio permitido (config [acesso]).
  - Login com senha: senha guardada com scrypt; 5 erros seguidos bloqueiam por 15 minutos;
    senha temporária obriga a troca no primeiro acesso.
  - Todo login, falha, saída e ação administrativa fica em acesso.registro.

O banco usa um usuário próprio (acesso_plataforma) que só enxerga o schema acesso.
Os relatórios continuam com o usuário somente leitura.
"""

import contextlib
import hashlib
import hmac
import os
import secrets
import string
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

from core import config

MAX_FALHAS = 5
BLOQUEIO = timedelta(minutes=15)
SESSAO_MAXIMA = timedelta(hours=10)
PERFIS = {"admin": "Administrador", "usuario": "Usuário", "tela": "Tela (TV, só painéis)"}
# Hash de uma senha qualquer: conferido quando o e-mail não existe, para a resposta levar o mesmo
# tempo e não revelar quais e-mails estão cadastrados.
_HASH_FICTICIO = "scrypt$16384$8$1$" + "00" * 16 + "$" + "00" * 32
METODOS = {"ambos": "Microsoft e senha", "microsoft": "Só Microsoft", "senha": "Só senha"}


# ---------------------------------------------------------------------------
# Senhas (scrypt da biblioteca padrão)
# ---------------------------------------------------------------------------
def gerar_hash(senha: str) -> str:
    sal = secrets.token_bytes(16)
    chave = hashlib.scrypt(senha.encode(), salt=sal, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${sal.hex()}${chave.hex()}"


def conferir_senha(senha: str, guardado: str | None) -> bool:
    if not guardado:
        return False
    try:
        _, n, r, p, sal, chave = guardado.split("$")
        teste = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(teste.hex(), chave)
    except (ValueError, TypeError):
        return False


def senha_temporaria() -> str:
    alfabeto = string.ascii_letters + string.digits
    return "".join(secrets.choice(alfabeto) for _ in range(12))


def validar_senha_nova(senha: str) -> str | None:
    """Devolve o problema da senha, ou None se ela serve."""
    if len(senha) < 10:
        return "A senha precisa ter pelo menos 10 caracteres."
    if senha.isalpha() or senha.isdigit():
        return "Use letras e números na senha."
    return None


# ---------------------------------------------------------------------------
# Banco (schema acesso)
# ---------------------------------------------------------------------------
@st.cache_resource
def _engine():
    url = os.environ.get("POSTGRES_URL_ACESSO") or os.environ.get("POSTGRES_URL") or st.secrets["postgres_url"]
    return create_engine(url, pool_size=2, max_overflow=3, pool_pre_ping=True)


def _executar(sql: str, params: dict | None = None, retorno=False):
    with _engine().begin() as conn:
        res = conn.execute(text(sql), params or {})
        return res.mappings().all() if retorno else None


def registrar(email: str | None, evento: str, detalhe: str | None = None):
    with contextlib.suppress(Exception):  # o registro nunca deve impedir o uso
        _executar(
            "INSERT INTO acesso.registro (quando, email, evento, detalhe) VALUES (now(), :e, :ev, :d)",
            {"e": email, "ev": evento, "d": detalhe},
        )


def acesso_configurado() -> bool:
    """O schema acesso existe? (instalações antigas precisam da migração 0003)"""
    try:
        r = _executar("SELECT to_regclass('acesso.usuarios') IS NOT NULL AS ok", retorno=True)
        return bool(r[0]["ok"])
    except Exception:
        return False


def buscar_usuario(email: str) -> dict | None:
    r = _executar("SELECT * FROM acesso.usuarios WHERE email = lower(:e)", {"e": email.strip()}, retorno=True)
    return dict(r[0]) if r else None


def existe_admin() -> bool:
    r = _executar("SELECT COUNT(*) AS n FROM acesso.usuarios WHERE perfil = 'admin' AND ativo", retorno=True)
    return r[0]["n"] > 0


def listar_usuarios() -> pd.DataFrame:
    r = _executar(
        """SELECT email, nome, perfil, metodo, ativo, trocar_senha, (senha_hash IS NOT NULL) AS tem_senha,
                  ultimo_acesso, bloqueado_ate, criado_em, criado_por
           FROM acesso.usuarios ORDER BY ativo DESC, nome""",
        retorno=True,
    )
    return pd.DataFrame(r)


def ultimos_registros(limite=300) -> pd.DataFrame:
    r = _executar(
        "SELECT quando, email, evento, detalhe FROM acesso.registro ORDER BY quando DESC LIMIT :l",
        {"l": limite},
        retorno=True,
    )
    return pd.DataFrame(r)


def salvar_usuario(email: str, nome: str, perfil: str, metodo: str, ativo: bool, autor: str):
    email = email.strip().lower()
    _executar(
        """INSERT INTO acesso.usuarios (email, nome, perfil, metodo, ativo, criado_em, criado_por)
           VALUES (:e, :n, :p, :m, :a, now(), :autor)
           ON CONFLICT (email) DO UPDATE SET nome = :n, perfil = :p, metodo = :m, ativo = :a""",
        {"e": email, "n": nome.strip(), "p": perfil, "m": metodo, "a": ativo, "autor": autor},
    )
    registrar(autor, "usuario_salvo", f"{email} ({perfil}, {metodo}, {'ativo' if ativo else 'inativo'})")


def definir_senha(email: str, senha: str, temporaria: bool, autor: str):
    _executar(
        """UPDATE acesso.usuarios SET senha_hash = :h, trocar_senha = :t, falhas = 0, bloqueado_ate = NULL
           WHERE email = lower(:e)""",
        {"h": gerar_hash(senha), "t": temporaria, "e": email},
    )
    registrar(autor, "senha_temporaria" if temporaria else "senha_alterada", email)


def excluir_usuario(email: str, autor: str):
    _executar("DELETE FROM acesso.usuarios WHERE email = lower(:e)", {"e": email})
    registrar(autor, "usuario_excluido", email)


def desbloquear(email: str, autor: str):
    _executar("UPDATE acesso.usuarios SET falhas = 0, bloqueado_ate = NULL WHERE email = lower(:e)", {"e": email})
    registrar(autor, "usuario_desbloqueado", email)


# ---------------------------------------------------------------------------
# Login com senha
# ---------------------------------------------------------------------------
def entrar_com_senha(email: str, senha: str) -> tuple[dict | None, str | None]:
    """Devolve (usuário, None) se deu certo, ou (None, mensagem de erro)."""
    email = (email or "").strip().lower()
    # Mesma mensagem para e-mail inexistente, senha errada e conta bloqueada: não revela quem tem acesso
    generica = "E-mail ou senha incorretos. Após 5 tentativas erradas, o acesso fica bloqueado por 15 minutos."
    u = buscar_usuario(email) if email else None
    if not u or not u["ativo"] or u["metodo"] == "microsoft":
        conferir_senha(senha or "", _HASH_FICTICIO)  # mesmo tempo de resposta
        registrar(email, "falha_login", "usuário inexistente, inativo ou sem login por senha")
        return None, generica
    agora = datetime.now()
    if u["bloqueado_ate"] and u["bloqueado_ate"] > agora:
        conferir_senha(senha or "", _HASH_FICTICIO)
        registrar(email, "falha_login", "tentativa durante bloqueio")
        return None, generica
    if not conferir_senha(senha, u["senha_hash"]):
        falhas = (u["falhas"] or 0) + 1
        bloqueio = agora + BLOQUEIO if falhas >= MAX_FALHAS else None
        _executar(
            "UPDATE acesso.usuarios SET falhas = :f, bloqueado_ate = :b WHERE email = :e",
            {"f": 0 if bloqueio else falhas, "b": bloqueio, "e": email},
        )
        registrar(email, "falha_login", "senha incorreta" + (" (bloqueado)" if bloqueio else ""))
        return None, generica
    _executar(
        "UPDATE acesso.usuarios SET falhas = 0, bloqueado_ate = NULL, ultimo_acesso = now() WHERE email = :e",
        {"e": email},
    )
    registrar(email, "login", "senha")
    return u, None


# ---------------------------------------------------------------------------
# Login Microsoft (OIDC do Streamlit)
# ---------------------------------------------------------------------------
def microsoft_configurado() -> bool:
    try:
        return "microsoft" in st.secrets.get("auth", {})
    except Exception:
        return False


def _email_microsoft() -> str:
    for campo in ("email", "preferred_username", "upn"):
        valor = st.user.get(campo)
        if valor and "@" in str(valor):
            return str(valor).strip().lower()
    return ""


def entrar_com_microsoft() -> tuple[dict | None, str | None]:
    email = _email_microsoft()
    dominio = email.rsplit("@", 1)[-1] if email else ""
    if config.DOMINIOS_MICROSOFT and dominio not in config.DOMINIOS_MICROSOFT:
        registrar(email, "falha_login", "microsoft: domínio não permitido")
        return None, "Esta conta Microsoft não tem acesso a esta plataforma."
    u = buscar_usuario(email) if email else None
    if not u or not u["ativo"] or u["metodo"] == "senha":
        registrar(email, "falha_login", "microsoft: usuário não cadastrado ou inativo")
        return None, "Esta conta Microsoft não tem acesso a esta plataforma. Peça a liberação a um administrador."
    _executar("UPDATE acesso.usuarios SET ultimo_acesso = now() WHERE email = :e", {"e": email})
    registrar(email, "login", "microsoft")
    return u, None


# ---------------------------------------------------------------------------
# Sessão
# ---------------------------------------------------------------------------
def duracao_sessao(perfil: str | None) -> timedelta:
    """A TV (perfil tela) fica logada mais tempo; os demais, no máximo 10 horas."""
    if perfil == "tela":
        return timedelta(hours=config.SESSAO_TELA_HORAS)
    return SESSAO_MAXIMA


def usuario_atual() -> dict | None:
    u = st.session_state.get("usuario")
    if u and datetime.now() - u["desde"] > duracao_sessao(u.get("perfil")):
        sair("sessão expirada")
        return None
    return u


def _iniciar_sessao(u: dict, metodo: str):
    st.session_state["usuario"] = {
        "email": u["email"],
        "nome": u["nome"] or u["email"],
        "perfil": u["perfil"],
        "metodo": metodo,
        "trocar_senha": bool(u.get("trocar_senha")) and metodo == "senha",
        "desde": datetime.now(),
    }


def sair(motivo: str = "logout"):
    u = st.session_state.pop("usuario", None)
    if u:
        registrar(u["email"], "logout", motivo)
    if u and u["metodo"] == "microsoft":
        st.logout()


def precisa_entrar() -> bool:
    """Ninguém logado (ou falta trocar a senha temporária): só a tela de entrada aparece, sem menu."""
    if os.environ.get("LOGIN_DESATIVADO", "").lower() == "sim":
        exigir_login()  # cria o usuário de desenvolvimento
        return False
    u = usuario_atual()
    return not u or bool(u.get("trocar_senha"))


def perfil() -> str | None:
    u = st.session_state.get("usuario")
    return u["perfil"] if u else None


def eh_admin() -> bool:
    u = st.session_state.get("usuario")
    return bool(u and u["perfil"] == "admin")


# ---------------------------------------------------------------------------
# Tela de login
# ---------------------------------------------------------------------------
_CSS_LOGIN = """
<style>
[data-testid="stMainBlockContainer"] { padding-top: 5rem; }
.login-painel {
    position: relative; overflow: hidden; background: #003B6F; color: #fff; border-radius: 12px;
    padding: 3rem 2.75rem; min-height: 32rem; display: flex; flex-direction: column; justify-content: center;
}
.login-painel svg.fundo { position: absolute; right: -150px; bottom: -110px; }
.login-marca { position: relative; width: 72px; height: 72px; margin-bottom: 1.4rem; }
.login-painel h1 { position: relative; font-family: 'Space Grotesk', Inter, sans-serif; font-size: 3.2rem;
                   line-height: 1.12; font-weight: 700; color: #fff; margin: 0 0 1rem; padding: 0; }
.login-painel p { position: relative; color: #BFD0E4; font-size: 1.1rem; line-height: 1.6; margin: 0 0 1.2rem; }
.login-painel ul { position: relative; list-style: none; padding: 0; margin: 0; color: #E4ECFB; font-size: .92rem; }
.login-painel li { margin: .45rem 0; }
.login-painel li::before { content: "✓"; color: #2BC48A; font-weight: 700; margin-right: .6rem; }
.login-titulo { font-family: 'Space Grotesk', Inter, sans-serif; font-size: 1.6rem; font-weight: 600;
                color: #0E1A2B; margin: 0 0 .2rem; }
.login-sub { color: #5B6B85; font-size: .9rem; margin: 0 0 .8rem; }
.login-ou { text-align: center; color: #5B6B85; font-size: .82rem; margin: .7rem 0; }
.login-rodape { color: #5B6B85; font-size: .82rem; margin-top: .6rem; }
</style>
"""

_FUNDO_LOGIN = (
    '<svg class="fundo" width="520" height="520" viewBox="0 0 560 560" aria-hidden="true">'
    '<g fill="none" stroke="#1D5288" stroke-width="2"><path d="M280 40l170 98v196l-170 98-170-98V138z"/>'
    '<path d="M280 120l100 58v116l-100 58-100-58V178z"/></g></svg>'
)


def _painel_login():
    """Painel à esquerda da tela de entrada. Antes do login não aparece nenhum dado (entidades, sistemas)."""
    import base64
    import html as _html
    from pathlib import Path

    marca = ""
    icone = Path(__file__).resolve().parents[1] / "assets" / "favicon.png"
    if icone.exists():
        marca = f'<img class="login-marca" src="data:image/png;base64,{base64.b64encode(icone.read_bytes()).decode()}">'
    st.markdown(
        f'<div class="login-painel">{_FUNDO_LOGIN}{marca}'
        f"<h1>{_html.escape(config.SIGLA)}</h1>"
        f"<p>{_html.escape(config.SISTEMA)}</p></div>",
        unsafe_allow_html=True,
    )


def exigir_login():
    """Mostra a tela de login até a pessoa entrar. Depois disso, não faz nada."""
    if os.environ.get("LOGIN_DESATIVADO", "").lower() == "sim":  # só para desenvolvimento e testes
        st.session_state.setdefault(
            "usuario",
            {
                "email": "dev@local",
                "nome": "Desenvolvimento",
                "perfil": "admin",
                "metodo": "dev",
                "trocar_senha": False,
                "desde": datetime.now(),
            },
        )
        return

    if usuario_atual():
        _exigir_troca_de_senha()
        return

    # Voltou do login Microsoft
    if microsoft_configurado() and st.user.is_logged_in:
        u, erro = entrar_com_microsoft()
        if u:
            _iniciar_sessao(u, "microsoft")
            st.rerun()
        _tela(erro_microsoft=erro)
        st.stop()

    _tela()
    st.stop()


def _tela(erro_microsoft: str | None = None):
    st.markdown(_CSS_LOGIN, unsafe_allow_html=True)
    esquerda, _, meio, _ = st.columns([1.15, 0.12, 0.9, 0.15], vertical_alignment="center")
    with esquerda:
        _painel_login()
    with meio:
        st.markdown(
            '<div class="login-titulo">Entrar</div><div class="login-sub">Use a sua conta da instituição.</div>',
            unsafe_allow_html=True,
        )
        if not acesso_configurado():
            st.error("A plataforma ainda não foi configurada. Fale com o administrador.")
            return
        if not existe_admin():
            st.warning("A plataforma ainda não foi configurada. Fale com o administrador.")
            return
        with st.container(border=True):
            if microsoft_configurado():
                if erro_microsoft:
                    st.error(erro_microsoft)
                    st.button("Sair da conta Microsoft", on_click=st.logout, width="stretch")
                else:
                    st.button(
                        "Entrar com conta Microsoft",
                        type="primary",
                        width="stretch",
                        on_click=st.login,
                        args=("microsoft",),
                    )
                if config.LOGIN_SENHA:
                    st.markdown('<div class="login-ou">ou com e-mail e senha</div>', unsafe_allow_html=True)
            if config.LOGIN_SENHA:
                with st.form("login_senha", border=False):
                    email = st.text_input(
                        "E-mail", placeholder=f"nome@{(config.DOMINIOS_MICROSOFT or ['instituicao.edu.br'])[0]}"
                    )
                    senha = st.text_input("Senha", type="password")
                    enviar = st.form_submit_button(
                        "Entrar", width="stretch", type="secondary" if microsoft_configurado() else "primary"
                    )
                if enviar:
                    u, erro = entrar_com_senha(email, senha)
                    if u:
                        _iniciar_sessao(u, "senha")
                        st.rerun()
                    st.error(erro)
        st.markdown(
            '<div class="login-rodape">Ainda não tem acesso? Peça ao administrador da plataforma.</div>',
            unsafe_allow_html=True,
        )


def _exigir_troca_de_senha():
    u = st.session_state["usuario"]
    if not u.get("trocar_senha"):
        return
    st.markdown(_CSS_LOGIN, unsafe_allow_html=True)
    esquerda, _, meio, _ = st.columns([1.15, 0.12, 0.9, 0.15], vertical_alignment="center")
    with esquerda:
        _painel_login()
    with meio:
        st.markdown('<div class="login-titulo">Defina sua senha</div>', unsafe_allow_html=True)
        with st.container(border=True):
            st.write(f"Olá, {u['nome']}. Você entrou com uma senha temporária. Escolha uma senha nova para continuar.")
            with st.form("trocar_senha", border=False):
                nova = st.text_input(
                    "Nova senha", type="password", help="Pelo menos 10 caracteres, com letras e números."
                )
                repetir = st.text_input("Repita a nova senha", type="password")
                ok = st.form_submit_button("Salvar e entrar", type="primary", width="stretch")
            if ok:
                problema = validar_senha_nova(nova) or (None if nova == repetir else "As senhas não são iguais.")
                if problema:
                    st.error(problema)
                else:
                    definir_senha(u["email"], nova, temporaria=False, autor=u["email"])
                    u["trocar_senha"] = False
                    st.rerun()
        st.button("Sair", on_click=sair)
    st.stop()
