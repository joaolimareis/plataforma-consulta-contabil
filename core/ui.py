"""Partes de tela reaproveitadas em todas as páginas: estilo, login, filtros e formatos."""

import html
from io import BytesIO

import pandas as pd
import streamlit as st

from core import __version__, config, db

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MESES_LONGOS = [
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
]

# Paleta: azul institucional, papel claro e um único destaque (âmbar) para metas e a página atual
TINTA = "#003B6F"
TINTA_ESCURA = "#002A50"
MARINHO = TINTA
AZUL = TINTA
AZUL_ESCURO = TINTA_ESCURA  # compatibilidade com telas antigas
AZUL_CLARO = "#E6EEF6"
CINZA_SERIE = "#9DB7D1"
DESTAQUE = "#E3A008"
LARANJA = DESTAQUE
FUNDO = "#F4F6F9"
TEXTO = "#0E1A2B"
TEXTO_SUAVE = "#5A6878"
BORDA = "#DCE3EB"
NEGATIVO = "#B42318"
POSITIVO = "#157347"
FONTE = "Inter, 'Segoe UI', Arial, sans-serif"
FONTE_TITULO = "'Space Grotesk', Inter, 'Segoe UI', Arial, sans-serif"

CSS = f"""
<style>
/* Menu no topo: azul institucional, página atual sublinhada em âmbar */
header[data-testid="stHeader"] {{ background: {TINTA}; height: 3.75rem; }}
header[data-testid="stHeader"] a, header[data-testid="stHeader"] button,
header[data-testid="stHeader"] span, header[data-testid="stHeader"] p {{ color: #D5E1EE; }}
header[data-testid="stHeader"] [aria-current="page"] {{ background: transparent !important;
    box-shadow: inset 0 -3px 0 {DESTAQUE}; border-radius: 0; }}
header[data-testid="stHeader"] [aria-current="page"] * {{ color: #fff !important; font-weight: 600; }}
header[data-testid="stHeader"] [aria-expanded="true"] {{ background: {TINTA_ESCURA} !important; border-radius: 6px; }}
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], footer, #MainMenu {{ display: none !important; }}
[data-testid="stHeaderLogo"] img, [data-testid="stLogo"] {{ height: 2.4rem !important; max-width: none; }}

[data-testid="stMainBlockContainer"] {{ padding: 4.1rem 2rem 2rem 2rem; max-width: 1480px; }}

/* Linha de status: data dos dados */
.status-dados {{ font-size: 0.82rem; color: {TEXTO_SUAVE}; padding-top: 0.45rem; }}
.status-dados b {{ color: {TEXTO}; font-weight: 600; }}
.ponto {{ width: 8px; height: 8px; border-radius: 50%; background: {POSITIVO}; display: inline-block;
          margin-right: 0.45rem; vertical-align: 1px; }}
.ponto.alerta {{ background: {DESTAQUE}; }}
.ponto.andamento {{ background: {TINTA}; animation: piscar 1.2s ease-in-out infinite; }}
@keyframes piscar {{ 50% {{ opacity: 0.35; }} }}
@media (prefers-reduced-motion: reduce) {{ .ponto.andamento {{ animation: none; }} }}

/* Título da página: grande, à esquerda, com régua fina */
.titulo-pagina {{ display: flex; align-items: baseline; justify-content: space-between; gap: 1rem;
                  border-bottom: 1px solid {BORDA}; margin: 0.6rem 0 1.1rem; padding-bottom: 0.55rem; }}
.titulo-pagina h1 {{ font-family: {FONTE_TITULO}; font-weight: 700; font-size: 2.1rem; line-height: 1.1;
                     color: {TEXTO}; margin: 0; padding: 0; letter-spacing: -0.01em; }}
.titulo-pagina .contexto {{ font-size: 0.85rem; color: {TEXTO_SUAVE}; white-space: nowrap; }}

/* Blocos com borda (filtros) */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{
    background: #fff; border: 1px solid {BORDA}; border-radius: 10px;
}}

.secao {{ font-family: {FONTE_TITULO}; font-size: 1.15rem; font-weight: 600; color: {TEXTO};
          margin: 1.5rem 0 0.6rem 0; }}
.secao .ajuda, .cartao .ajuda {{ font-family: {FONTE}; font-size: 0.75rem; font-weight: 500; margin-left: 0.35rem;
                                  cursor: help; opacity: 0.7; }}

/* Cartões de indicadores */
.cartoes {{ display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); gap: 0.9rem; margin: 0.2rem 0 1rem; }}
.cartao {{ background: #fff; border: 1px solid {BORDA}; border-radius: 10px; padding: 0.95rem 1.1rem 0.85rem;
           min-width: 0; min-height: 7.6rem; display: flex; flex-direction: column; justify-content: space-between; }}
.cartao .rot {{ font-size: 0.8rem; font-weight: 600; color: {TEXTO_SUAVE}; }}
.cartao .val {{ font-family: {FONTE_TITULO}; font-size: 1.85rem; font-weight: 600; color: {TEXTO}; line-height: 1.15;
                margin-top: 0.3rem; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden;
                text-overflow: ellipsis; }}
.cartao .val small {{ font-size: 0.9rem; font-weight: 500; color: {TEXTO_SUAVE}; margin-right: 0.25rem; }}
.cartao .val.neg {{ color: {NEGATIVO}; }}
.cartao .base {{ display: flex; align-items: flex-end; justify-content: space-between; gap: 0.5rem; margin-top: 0.5rem;
                 min-height: 1.6rem; }}
.cartao .nota {{ font-size: 0.78rem; color: {TEXTO_SUAVE}; }}
.delta {{ font-size: 0.76rem; font-weight: 600; padding: 0.12rem 0.5rem; border-radius: 999px; white-space: nowrap;
          background: #E7F3EC; color: {POSITIVO}; }}
.delta.ruim {{ background: #FBEAE8; color: {NEGATIVO}; }}
.delta.neutro {{ background: #EEF1F5; color: {TEXTO_SUAVE}; }}
.cartao svg.spark {{ flex: none; }}
.cartao.heroi {{ grid-column: span 2; background: {TINTA}; border-color: {TINTA}; color: #fff; }}
.cartao.heroi .rot, .cartao.heroi .nota, .cartao.heroi .val small {{ color: #BFD0E4; }}
.cartao.heroi .val {{ color: #fff; font-size: 2.6rem; }}
.cartao.heroi .val.neg {{ color: #FFC9C2; }}
.cartao.heroi .delta {{ background: rgba(255,255,255,0.14); color: #fff; }}
.progresso {{ height: 6px; border-radius: 3px; background: {AZUL_CLARO}; overflow: hidden; margin-top: 0.55rem; }}
.progresso > i {{ display: block; height: 100%; background: {DESTAQUE}; }}
.cartao.heroi .progresso {{ background: rgba(255,255,255,0.18); }}

[data-testid="stWidgetLabel"] p {{ font-size: 0.8rem; color: {TEXTO_SUAVE}; font-weight: 500; }}
.stButton button, .stDownloadButton button, [data-testid="stPopover"] button {{ border-radius: 8px; font-weight: 600; }}
.stDownloadButton button {{ border-color: {BORDA}; color: {TINTA}; background: #fff; }}
[data-testid="stCaptionContainer"] {{ color: {TEXTO_SUAVE}; }}
[data-testid="stExpander"] details {{ background: #fff; border-radius: 10px; border-color: {BORDA}; }}
[data-testid="stPlotlyChart"] {{ background: #fff; border: 1px solid {BORDA}; border-radius: 10px; padding: 0.4rem; }}
[data-testid="stDataFrame"] {{ border-radius: 10px; overflow: hidden; }}

.rodape {{ margin-top: 2.5rem; padding-top: 0.8rem; border-top: 1px solid {BORDA}; font-size: 0.75rem;
           color: {TEXTO_SUAVE}; }}

@media (max-width: 900px) {{
    .cartoes {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .cartao.heroi {{ grid-column: span 2; }}
    .titulo-pagina h1 {{ font-size: 1.6rem; }}
    [data-testid="stMainBlockContainer"] {{ padding-left: 1rem; padding-right: 1rem; }}
}}
</style>
"""

CSS_TV = """
<style>
/* Modo TV: sem menu nem botões, letras maiores; a tela se atualiza sozinha */
header[data-testid="stHeader"] { display: none !important; }
[data-testid="stMainBlockContainer"] { padding-top: 1rem; max-width: none; }
.stDownloadButton { display: none !important; }
.stApp { zoom: 1.15; }
</style>
"""


_RAIZ = __import__("pathlib").Path(__file__).resolve().parents[1]


def icone() -> str:
    """Ícone da aba: o da instituição (assets/, fora do Git) ou o genérico da plataforma."""
    proprio = _RAIZ / "assets" / "favicon.png"
    return str(proprio if proprio.exists() else _RAIZ / "static" / "favicon.png")


def logo() -> str:
    """Logotipo do menu: ícone (da instituição, se houver) + sigla + nome do sistema, num SVG."""
    import base64
    import tempfile
    from pathlib import Path

    proprio = _RAIZ / "assets" / "favicon.png"
    if proprio.exists():
        dados = base64.b64encode(proprio.read_bytes()).decode()
        marca = f'<image href="data:image/png;base64,{dados}" x="2" y="2" width="40" height="40"/>'
    else:
        marca = (
            '<path d="M22 2l18 10.5v21L22 44 4 33.5v-21z" fill="#E3A008"/>'
            '<path d="M15 29v-8M22 29V15M29 29v-5" stroke="#003B6F" stroke-width="3.2" stroke-linecap="round"/>'
        )
    sigla = html.escape(config.SIGLA)
    largura = max(64 + 15 * len(config.SIGLA), 210)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="44" viewBox="0 0 {largura} 44">{marca}'
        f'<text x="52" y="21" font-family="Arial, Helvetica, sans-serif" font-size="17" font-weight="700" '
        f'fill="#FFFFFF" letter-spacing="0.5">{sigla}</text>'
        f'<text x="52" y="37" font-family="Arial, Helvetica, sans-serif" font-size="12" fill="#BFD0E4">'
        f"{html.escape(config.SISTEMA)}</text></svg>"
    )
    caminho = Path(tempfile.gettempdir()) / f"plataforma-logo-{abs(hash(svg))}.svg"
    if not caminho.exists():
        caminho.write_text(svg, encoding="utf-8")
    return str(caminho)


def aplicar_estilo():
    st.markdown(CSS, unsafe_allow_html=True)
    if st.session_state.get("modo_tv"):
        st.markdown(CSS_TV, unsafe_allow_html=True)


def _quando(v) -> pd.Timestamp | None:
    return None if v is None or pd.isna(v) else pd.Timestamp(v)


def texto_atualizacao() -> tuple[str, str, str]:
    """(classe do ponto, frase curta em HTML, detalhe em texto) sobre a data dos dados."""
    df = db.ultima_atualizacao()
    if df.empty:
        return "alerta", "Dados ainda não copiados", ""
    copiado = _quando(df.iloc[0]["copiado_em"])
    origem = _quando(df.iloc[0]["origem_atualizado_em"])
    referencia = origem or copiado
    atrasado = referencia is not None and (pd.Timestamp.now().normalize() - referencia.normalize()).days >= 2
    detalhe = []
    if origem is not None:
        detalhe.append(f"{config.SISTEMA_ORIGEM} fechado em {origem:%d/%m/%Y às %H:%M}")
    if copiado is not None:
        detalhe.append(f"copiado em {copiado:%d/%m/%Y às %H:%M}")
    curta = f"Dados de <b>{referencia:%d/%m/%Y, %H:%M}</b>" if referencia is not None else "Dados copiados"
    return ("alerta" if atrasado else ""), curta, " · ".join(detalhe)


def barra_topo():
    """Data dos dados (a informação que o usuário mais precisa) e os botões de atualizar."""
    from core import auth, carga

    u = st.session_state.get("usuario") or {}
    admin = u.get("perfil") == "admin"
    pedido = carga.ultimo() if admin and carga.disponivel() else None
    em_andamento = bool(pedido and pedido["situacao"] in ("pendente", "em andamento"))
    tela = u.get("perfil") == "tela"
    classe, frase, detalhe = texto_atualizacao()
    if em_andamento:
        classe, frase = "andamento", frase + " · <b>carregando dados novos</b>"

    c1, c2, c3, c4 = st.columns([6, 1.25, 1.6, 1.05], vertical_alignment="center")
    with c1:
        st.markdown(
            f'<div class="status-dados" title="{html.escape(detalhe)}"><span class="ponto {classe}"></span>{frase}</div>',
            unsafe_allow_html=True,
        )
    with c2:
        if st.button(
            "Atualizar",
            icon=":material/refresh:",
            width="stretch",
            help="Recarrega a tela com os dados que já estão na plataforma.",
        ):
            st.cache_data.clear()
            st.rerun()
    with c3:
        if (
            admin
            and carga.disponivel()
            and st.button(
                "Buscar dados novos",
                icon=":material/cloud_download:",
                width="stretch",
                disabled=em_andamento,
                help=f"Pede ao servidor uma cópia nova do {config.SISTEMA_ORIGEM} (leva cerca de 10 minutos).",
            )
        ):
            motivo = carga.pedir(u["email"])
            st.toast(
                motivo or "Pedido registrado. A carga começa em até 5 minutos.",
                icon=":material/info:" if motivo else ":material/schedule:",
            )
            st.rerun()
    with c4:
        iniciais = "".join(p[0] for p in (u.get("nome") or "?").split()[:2]).upper()
        with st.popover(iniciais or "Conta", width="stretch"):
            st.markdown(f"**{html.escape(u.get('nome', ''))}**  \n{html.escape(u.get('email', ''))}")
            st.toggle(
                "Modo TV",
                key="modo_tv",
                help="Tela cheia, letras maiores e atualização automática quando chegam dados novos.",
            )
            if st.session_state.get("modo_tv"):
                st.selectbox(
                    "Alternar entre as telas principais",
                    [0, 1, 2, 5, 10],
                    key="tv_intervalo",
                    format_func=lambda m: "Não alternar" if m == 0 else f"A cada {m} min",
                )
            if not tela:
                st.page_link("paginas/minha_conta.py", label="Minha conta", icon=":material/person:")
            st.button("Sair", icon=":material/logout:", on_click=auth.sair, width="stretch")
    frase_pedido = carga.descricao(pedido)
    if frase_pedido and (em_andamento or admin):
        st.caption(frase_pedido)
    _aviso_falha_sincronizacao()


def _aviso_falha_sincronizacao():
    """Só para administradores. Separa "a origem ainda não atualizou" (normal, discreto) de falha de
    verdade (login vencido, erro na carga), que pede ação."""
    u = st.session_state.get("usuario")
    if not u or u.get("perfil") != "admin":
        return
    falha = db.falha_recente()
    if not falha:
        return
    quando = pd.to_datetime(falha["copiado_em"])
    if falha["status"] == "AGUARDANDO":
        st.caption(
            f":material/schedule: Conferido às {quando:%H:%M} de {quando:%d/%m}: o {config.SISTEMA_ORIGEM} ainda não "
            "atualizou, então os dados continuam os da última atualização. A plataforma confere de novo nas "
            "próximas tentativas."
        )
    elif falha["status"] == "LOGIN_VENCIDO":
        st.warning(
            f"A carga de {quando:%d/%m às %H:%M} não rodou: o login salvo do Databricks venceu. "
            "No servidor, rode `sh scripts/entrar_databricks.sh` e entre de novo.",
            icon=":material/key_off:",
        )
    else:
        motivo = (falha.get("erro") or "").split(". ")[0][:160]
        st.warning(
            f"A carga de {quando:%d/%m às %H:%M} falhou{': ' + motivo if motivo else ''}. "
            "Os dados mostrados são os da última carga que deu certo. Detalhes no log da carga, no servidor.",
            icon=":material/sync_problem:",
        )


def cabecalho(titulo: str, descricao: str | None = None, contexto: str | None = None):
    """Título da página. A descrição longa não aparece mais (tela limpa); fica só o contexto curto."""
    ctx = f'<span class="contexto">{html.escape(contexto)}</span>' if contexto else ""
    st.markdown(f'<div class="titulo-pagina"><h1>{html.escape(titulo)}</h1>{ctx}</div>', unsafe_allow_html=True)


def _ajuda(texto: str | None) -> str:
    return f'<span class="ajuda" title="{html.escape(texto)}">ⓘ</span>' if texto else ""


def secao(titulo: str, ajuda: str | None = None):
    st.markdown(f'<div class="secao">{html.escape(titulo)}{_ajuda(ajuda)}</div>', unsafe_allow_html=True)


def como_calculado(texto: str):
    """Mantida por compatibilidade: a explicação dos cálculos vai para as exportações (aba Notas) e para o
    "ⓘ" dos cartões, não para a tela."""
    return None


def rodape():
    st.markdown(
        f'<div class="rodape">{html.escape(config.SIGLA)} · {html.escape(config.SISTEMA)} · {__version__}</div>',
        unsafe_allow_html=True,
    )


def mostrar_erro(erro: Exception, pagina: str = ""):
    """Erro inesperado numa tela: mensagem clara para todos, detalhes técnicos para administradores."""
    import traceback
    import uuid
    from datetime import datetime
    from pathlib import Path

    codigo = uuid.uuid4().hex[:8].upper()
    detalhes = "".join(traceback.format_exception(erro))
    u = st.session_state.get("usuario") or {}
    try:
        pasta = Path(__file__).resolve().parents[1] / "registros"
        pasta.mkdir(exist_ok=True)
        with open(pasta / "erros.log", "a", encoding="utf-8") as f:
            f.write(
                f"--- {datetime.now():%d/%m/%Y %H:%M:%S} | {codigo} | {pagina} | {u.get('email', '')}\n{detalhes}\n"
            )
    except Exception:
        pass
    st.error(
        f"Não foi possível montar esta tela. Código do erro: **{codigo}**. "
        "Tente **Atualizar tela**; se continuar, informe o código ao administrador.",
        icon=":material/error:",
    )
    if u.get("perfil") == "admin":
        with st.expander("Detalhes técnicos (só administradores)"):
            st.code(detalhes, language=None)


# ---------------------------------------------------------------------------
# Filtros
# ---------------------------------------------------------------------------
def filtro_entidade(chave="entidade") -> str:
    ents = db.entidades()
    opcoes = ents["entidadecod"].tolist()
    nomes = dict(zip(ents["entidadecod"], ents["entidadenome"], strict=False))
    padrao = st.session_state.get("entidade_global", opcoes[0] if opcoes else None)
    idx = opcoes.index(padrao) if padrao in opcoes else 0
    escolha = st.selectbox(
        "Entidade",
        opcoes,
        index=idx,
        key=chave,
        format_func=lambda c: f"{c} – {nomes.get(c, '')}",
    )
    st.session_state["entidade_global"] = escolha
    return escolha


def filtro_conta(rotulo="Conta (inclui as contas abaixo dela)", chave="conta") -> str | None:
    df = db.contas()
    opcoes = [None] + df["contabusinesskey"].tolist()
    nomes = dict(zip(df["contabusinesskey"], df["contacod"] + " – " + df["contanome_br"].fillna(""), strict=False))
    return st.selectbox(
        rotulo, opcoes, key=chave, format_func=lambda k: "Todas as contas" if k is None else nomes.get(k, k)
    )


def filtro_departamento(entidade: str, chave="depto") -> str | None:
    df = db.departamentos(entidade)
    opcoes = [None] + df["departamentobusinesskey"].tolist()
    nomes = dict(
        zip(
            df["departamentobusinesskey"],
            df["departamentocod"] + " – " + df["departamentonome_br"].fillna(""),
            strict=False,
        )
    )
    return st.selectbox(
        "Departamento (inclui os subordinados)",
        opcoes,
        key=chave,
        format_func=lambda k: "Todos os departamentos" if k is None else nomes.get(k, k),
    )


# Trechos de SQL para filtrar por conta/departamento INCLUINDO a hierarquia
# (a conta escolhida e todas as que estão abaixo dela), usando as bridges.
SQL_CONTA = """
    AND (f.contabusinesskey = :conta OR f.contabusinesskey IN (
        SELECT contabusinesskey FROM contabil.bridgeconta
        WHERE contabusinesskeyreference = :conta))
"""
SQL_DEPTO = """
    AND (f.departamentobusinesskey = :depto OR f.departamentobusinesskey IN (
        SELECT departamentobusinesskey FROM contabil.bridgedepartamento
        WHERE departamentobusinesskeyreference = :depto))
"""


# ---------------------------------------------------------------------------
# Formatos (sempre no padrão brasileiro, independente do idioma do navegador)
# ---------------------------------------------------------------------------
def numero(valor, casas=2) -> str:
    if valor is None or pd.isna(valor):
        return "–"
    v = float(valor)
    if abs(v) < 0.5 * 10**-casas:  # evita "-0,00"
        v = 0.0
    s = f"{v:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def brl(valor) -> str:
    return "–" if valor is None or pd.isna(valor) else f"R$ {numero(valor)}"


def _formatar(valor, tipo) -> tuple[str, bool]:
    """Texto do valor e se é negativo."""
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return "–", False
    if tipo == "moeda":
        return f"<small>R$</small>{numero(valor)}", float(valor) < -0.005
    if tipo == "inteiro":
        return numero(valor, 0), False
    if tipo == "pct":
        return f"{numero(valor, 1)}%", False
    return html.escape(str(valor)), False


def sparkline(valores, cor=TINTA, largura=96, altura=28) -> str:
    """Mini gráfico de linha em SVG (sem eixos), com o último ponto marcado."""
    v = [float(x) for x in valores if x is not None and not pd.isna(x)]
    if len(v) < 2:
        return ""
    lo, hi = min(v), max(v)
    faixa = (hi - lo) or 1.0
    passo = (largura - 4) / (len(v) - 1)
    pts = [(2 + i * passo, altura - 3 - (x - lo) / faixa * (altura - 6)) for i, x in enumerate(v)]
    caminho = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    ux, uy = pts[-1]
    return (
        f'<svg class="spark" width="{largura}" height="{altura}" viewBox="0 0 {largura} {altura}" aria-hidden="true">'
        f'<polyline points="{caminho}" fill="none" stroke="{cor}" stroke-width="1.8" stroke-linejoin="round" '
        f'stroke-linecap="round"/><circle cx="{ux:.1f}" cy="{uy:.1f}" r="2.6" fill="{cor}"/></svg>'
    )


def variacao(atual, anterior) -> float | None:
    """Variação percentual; None quando não há base de comparação."""
    try:
        atual, anterior = float(atual), float(anterior)
    except (TypeError, ValueError):
        return None
    if pd.isna(atual) or pd.isna(anterior) or abs(anterior) < 0.005:
        return None
    return (atual - anterior) / abs(anterior) * 100


def cartoes(itens: list[dict]):
    """Cartões de indicadores. Cada item (dict):

    rotulo, valor, tipo ('moeda' | 'inteiro' | 'pct' | 'texto'),
    delta (variação em %, opcional), sentido (+1: subir é bom; -1: subir é ruim; 0: neutro),
    comparacao (texto do delta, ex.: 'vs 2025'), spark (lista de valores), heroi (cartão em destaque, ocupa 2),
    progresso (0 a 1, barra até a meta), nota (linha pequena), ajuda (como é calculado, no "ⓘ")."""
    blocos, colunas = [], 0
    for it in itens:
        heroi = bool(it.get("heroi"))
        colunas += 2 if heroi else 1
        texto, neg = _formatar(it.get("valor"), it.get("tipo", "moeda"))
        base = ""
        delta = it.get("delta")
        if delta is not None:
            sentido = it.get("sentido", 1)
            classe = "neutro" if sentido == 0 or abs(delta) < 0.05 else ("" if delta * sentido > 0 else "ruim")
            seta = "▲" if delta > 0 else ("▼" if delta < 0 else "■")
            comp = html.escape(it.get("comparacao", ""))
            unidade = html.escape(it.get("unidade_delta", "%"))
            base += f'<span class="delta {classe}">{seta} {numero(abs(delta), 1)}{unidade} {comp}</span>'
        elif it.get("nota"):
            base += f'<span class="nota">{html.escape(it["nota"])}</span>'
        if it.get("spark") is not None:
            base += sparkline(it["spark"], "#FFFFFF" if heroi else TINTA)
        barra = ""
        if it.get("progresso") is not None:
            pct = max(0.0, min(float(it["progresso"]), 1.0)) * 100
            barra = f'<div class="progresso"><i style="width:{pct:.1f}%"></i></div>'
        blocos.append(
            f'<div class="cartao{" heroi" if heroi else ""}">'
            f'<div class="rot">{html.escape(it["rotulo"])}{_ajuda(it.get("ajuda"))}</div>'
            f'<div><div class="val{" neg" if neg else ""}">{texto}</div>{barra}</div>'
            f'<div class="base">{base}</div></div>'
        )
    st.markdown(f'<div class="cartoes totais" style="--n:{colunas}">{"".join(blocos)}</div>', unsafe_allow_html=True)


def totais(itens):
    """Cartões simples. Cada item: (rótulo, valor, tipo[, nota[, ajuda]])."""
    cartoes(
        [
            {
                "rotulo": it[0],
                "valor": it[1],
                "tipo": it[2],
                "nota": it[3] if len(it) > 3 else None,
                "ajuda": it[4] if len(it) > 4 else None,
            }
            for it in itens
        ]
    )


# Nomes amigáveis para os cabeçalhos das tabelas
ROTULOS = {
    "codigo": "Código",
    "conta": "Conta",
    "nome": "Descrição",
    "nome_conta": "Descrição da conta",
    "departamento": "Departamento",
    "natureza": "Natureza",
    "debitos": "Débitos",
    "creditos": "Créditos",
    "saldo_anterior": "Saldo anterior",
    "saldo_acumulado": "Saldo atual",
    "orcado": "Orçado",
    "realizado": "Realizado",
    "diferenca": "Diferença",
    "execucao_%": "Execução (%)",
    "data": "Data",
    "tipolote": "Tipo",
    "lote": "Lote",
    "item": "Item",
    "fundo": "Fundo",
    "valor": "Valor",
    "historico": "Histórico",
    "comentario": "Comentário",
    "criado_por": "Criado por",
    "assinado_por": "Assinado por",
    "debito": "Débito",
    "credito": "Crédito",
    "subitem": "Subitem",
    "subconta": "Subconta",
    "departamento_nome": "Nome do departamento",
    "fundo_nome": "Nome do fundo",
    "restricao": "Restrição",
    "lancamentos": "Lançamentos",
    "mes": "Mês",
    "receitas": "Receitas",
    "despesas": "Despesas",
    "resultado": "Resultado",
    "resultado_acumulado": "Resultado acumulado",
    "grupo": "Grupo",
    "execucao": "Execução (%)",
    "situacao": "Situação",
    # Educação básica
    "ano_letivo": "Ano letivo",
    "matriculados": "Matriculados",
    "meta": "Meta",
    "da_meta_%": "Da meta (%)",
    "meta_de_fe": "Meta de fé",
    "reservas": "Reservas de vaga",
    "saidas": "Saídas",
    "saidas_no_ano": "Saídas no ano",
    "serie": "Série",
    "turmas": "Turmas",
    "vagas": "Vagas",
    "ocupacao_%": "Ocupação (%)",
    "alunos": "Alunos",
    "motivo": "Motivo",
    "ano": "Ano",
    "tipo_de_conta": "Tipo de conta",
    "a_receber": "A receber",
    "recebido": "Recebido",
    "em_aberto": "Em aberto",
    "inadimplencia_%": "Inadimplência (%)",
    "faixa": "Pagamento",
    "parcelas": "Parcelas",
    "valor_pago": "Valor pago",
    "participacao_%": "Participação (%)",
    "posicao_em": "Posição em",
}
LIMITE_FORMATACAO = 20_000


def rotulo(coluna: str) -> str:
    """Nome amigável para qualquer coluna (ex.: total_debitos -> Total debitos)."""
    return ROTULOS.get(
        coluna, coluna.replace("_", " ").strip().capitalize()
    )  # acima disso, formata só pelo navegador (mais leve)


def tabela(df: pd.DataFrame, valores=(), altura="auto", percentuais=(), **kwargs):
    """Tabela com cabeçalhos amigáveis, valores no padrão brasileiro e negativos em vermelho."""
    vis = df.rename(columns=rotulo).copy()
    for c in [rotulo(x) for x in list(valores) + list(percentuais)]:
        if c in vis.columns:
            vis[c] = pd.to_numeric(vis[c], errors="coerce")
    texto = vis.select_dtypes(include=["object", "string"]).columns
    vis[texto] = vis[texto].fillna("")
    if altura == "auto":  # sem linhas vazias no fim; no máximo ~15 linhas visíveis
        altura = min(36 + 35 * max(len(vis), 1), 560)
    col_val = [rotulo(c) for c in valores]
    col_pct = [rotulo(c) for c in percentuais]
    config = kwargs.pop("column_config", {})

    if len(vis) <= LIMITE_FORMATACAO and (col_val or col_pct):
        # O Streamlit mostra "None" em células vazias: colunas com vazios recebem 0 e o 0 aparece em branco
        formatos = {}
        for c, casas in [(c, 2) for c in col_val] + [(c, 1) for c in col_pct]:
            if c not in vis.columns:
                continue
            if vis[c].isna().any():
                vis[c] = vis[c].fillna(0)
                formatos[c] = lambda v, k=casas: " " if v == 0 else numero(v, k)
            else:
                formatos[c] = lambda v, k=casas: numero(v, k)
        estilo = vis.style.format(formatos)
        estilo = estilo.map(
            lambda v: f"color: {NEGATIVO}" if isinstance(v, (int, float)) and not pd.isna(v) and v < 0 else "",
            subset=col_val,
        )
        dados = estilo
    else:
        config = {**{c: st.column_config.NumberColumn(format="localized") for c in col_val}, **config}
        dados = vis

    st.dataframe(dados, hide_index=True, width="stretch", height=altura, column_config=config, **kwargs)


def estilo_grafico(fig, altura=320):
    fig.update_layout(
        height=altura,
        colorway=[TINTA, CINZA_SERIE, DESTAQUE, "#4F7CAC", "#C9D6E3"],
        margin=dict(t=24, b=16, l=16, r=16),
        font=dict(family=FONTE, size=13, color=TEXTO),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        legend=dict(title_text="", orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        bargap=0.35,
        bargroupgap=0.08,
        separators=",.",
    )
    fig.update_xaxes(showgrid=False, linecolor=BORDA, ticks="")
    fig.update_yaxes(gridcolor="#EDF1F5", zeroline=True, zerolinecolor=BORDA, tickformat=",.0f", title_text="")
    return fig


def botao_excel(df: pd.DataFrame, nome: str, chave: str | None = None):
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as w:
        df.rename(columns=rotulo).to_excel(w, index=False, sheet_name="Dados")
    st.download_button(
        "Exportar para Excel",
        buffer.getvalue(),
        f"{nome}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=chave,
    )
