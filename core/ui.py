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

# Paleta institucional (mesma usada no CSS e nos gráficos)
AZUL_ESCURO = "#17324D"
AZUL = "#1F5F8B"
CINZA_SERIE = "#A9B4BF"
TEXTO = "#1F2A35"
TEXTO_SUAVE = "#5D6B78"
BORDA = "#D3D9DF"
NEGATIVO = "#A3342A"
FONTE = '"Segoe UI", "Helvetica Neue", Arial, sans-serif'

CSS = f"""
<style>
html, body, .stApp, button, input, textarea, select,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] {{
    font-family: {FONTE};
}}

/* Remove a "cara de Streamlit": cabeçalho, menu, rodapé, faixa colorida */
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
#MainMenu, footer {{ display: none !important; }}

[data-testid="stMainBlockContainer"] {{
    padding: 0 2rem 3rem 2rem; max-width: 1480px;
}}

/* Menu lateral */
[data-testid="stSidebar"] {{ border-right: 1px solid {BORDA}; }}
[data-testid="stSidebarHeader"] {{ height: 0.5rem; min-height: 0; padding: 0; }}
[data-testid="stSidebarNav"] {{ padding-top: 0.25rem; }}
[data-testid="stNavSectionHeader"] {{
    font-size: 0.75rem; font-weight: 600; color: {TEXTO_SUAVE};
    margin: 1rem 0 0.25rem 0.25rem; letter-spacing: 0;
}}
[data-testid="stSidebarNavLink"] {{
    border-radius: 2px; padding: 0.3rem 0.6rem; margin: 0;
    border-left: 3px solid transparent;
}}
[data-testid="stSidebarNavLink"] span {{ font-size: 0.875rem; color: {TEXTO}; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{
    background: #E7EEF5; border-left-color: {AZUL};
}}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ font-weight: 600; color: {AZUL_ESCURO}; }}
[data-testid="stSidebarNavLink"]:hover {{ background: #F0F3F6; }}

/* Barra institucional */
.topo {{
    display: flex; align-items: center; justify-content: space-between;
    background: {AZUL_ESCURO}; color: #fff; margin: -1rem -2rem 1.25rem -2rem;
    padding: 0.7rem 2rem; font-size: 0.875rem;
}}
.topo .inst {{ display: flex; align-items: baseline; gap: 0.9rem; }}
.topo .sigla {{ font-weight: 700; font-size: 1rem; letter-spacing: 0.02em; }}
.topo .sistema {{ color: #C9D6E3; }}
.topo .status {{ color: #C9D6E3; }}
.topo .status .ponto {{ margin-right: 0.5rem; vertical-align: 1px; }}
.topo .status b {{ color: #fff; font-weight: 600; }}
.topo .ponto {{ width: 8px; height: 8px; border-radius: 50%; background: #5FB878; display: inline-block; }}
.topo .ponto.alerta {{ background: #E0A43A; }}

/* Cabeçalho da página */
.cab {{ border-bottom: 1px solid {BORDA}; margin-bottom: 1rem; padding-bottom: 0.6rem; }}
.cab h1 {{ font-size: 1.35rem; font-weight: 600; color: {TEXTO}; margin: 0; padding: 0; line-height: 1.3; }}
.cab p {{ font-size: 0.85rem; color: {TEXTO_SUAVE}; margin: 0.2rem 0 0 0; }}

/* Títulos de seção */
.secao {{ font-size: 0.95rem; font-weight: 600; color: {TEXTO}; margin: 1.4rem 0 0.5rem 0; }}

/* Linha de totais (estilo sistema contábil) */
.totais {{
    display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr));
    background: #fff; border: 1px solid {BORDA}; border-radius: 3px; margin: 0.25rem 0 1rem 0;
}}
.totais > div {{ padding: 0.65rem 1rem; border-left: 1px solid {BORDA}; min-width: 0; }}
.totais > div:first-child {{ border-left: none; }}
.totais .rot {{ font-size: 0.78rem; color: {TEXTO_SUAVE}; }}
.totais .val {{
    font-size: 1.15rem; font-weight: 600; color: {TEXTO}; margin-top: 0.15rem;
    font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}
.totais .val small {{ font-size: 0.75rem; font-weight: 400; color: {TEXTO_SUAVE}; margin-right: 0.25rem; }}
.totais .val.neg {{ color: {NEGATIVO}; }}

/* Campos e botões mais compactos */
[data-testid="stWidgetLabel"] p {{ font-size: 0.8rem; color: {TEXTO_SUAVE}; }}
.stButton button, .stDownloadButton button {{ border-radius: 3px; font-size: 0.85rem; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: 3px; }}
[data-testid="stCaptionContainer"] {{ color: {TEXTO_SUAVE}; }}

/* Conversa do assistente */
[data-testid="stChatMessage"] {{ background: #fff; border: 1px solid {BORDA}; border-radius: 3px; padding: 0.9rem 1rem; }}
[data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"],
[data-testid="stChatMessage"] [data-testid*="Avatar"] {{ background: #E7EEF5 !important; color: {AZUL_ESCURO} !important; }}

@media (max-width: 900px) {{
    .totais {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .totais > div:nth-child(3) {{ border-left: none; }}
    .topo .sistema {{ display: none; }}
}}
</style>
"""


def aplicar_estilo():
    st.markdown(CSS, unsafe_allow_html=True)


def barra_topo():
    """Faixa institucional com a data dos dados: a informação que o usuário mais precisa saber."""
    df = db.ultima_atualizacao()
    if df.empty:
        status = '<span class="ponto alerta"></span>Dados ainda não sincronizados'
    else:
        quando = pd.to_datetime(df.iloc[0]["origem_atualizado_em"])
        atrasado = (pd.Timestamp.now() - quando).days >= 2
        status = (
            f'<span class="ponto{" alerta" if atrasado else ""}"></span>'
            f"Dados do {html.escape(config.SISTEMA_ORIGEM)} de <b>{quando:%d/%m/%Y}</b>, atualizados às {quando:%H:%M}"
        )
    _aviso_falha_sincronizacao()
    st.markdown(
        f'<div class="topo"><div class="inst"><span class="sigla">{html.escape(config.SIGLA)}</span>'
        f'<span class="sistema">{html.escape(config.SISTEMA)}</span></div>'
        f'<div class="status">{status}</div></div>',
        unsafe_allow_html=True,
    )


def _aviso_falha_sincronizacao():
    """Só para administradores: avisa quando a atualização automática parou."""
    u = st.session_state.get("usuario")
    if not u or u.get("perfil") != "admin":
        return
    falha = db.falha_recente()
    if not falha:
        return
    quando = pd.to_datetime(falha["copiado_em"])
    if falha["status"] == "LOGIN_VENCIDO":
        st.warning(
            f"A atualização automática parou em {quando:%d/%m/%Y às %H:%M}: o login salvo do Databricks venceu. "
            "No servidor, rode `sh scripts/entrar_databricks.sh` e entre de novo.",
            icon=":material/key_off:",
        )
    else:
        st.warning(
            f"A última atualização dos dados falhou em {quando:%d/%m/%Y às %H:%M}. "
            "Detalhes em /var/log/plataforma-sync.log no servidor.",
            icon=":material/sync_problem:",
        )


def cabecalho(titulo: str, descricao: str | None = None):
    desc = f"<p>{html.escape(descricao)}</p>" if descricao else ""
    st.markdown(f'<div class="cab"><h1>{html.escape(titulo)}</h1>{desc}</div>', unsafe_allow_html=True)


def secao(titulo: str):
    st.markdown(f'<div class="secao">{html.escape(titulo)}</div>', unsafe_allow_html=True)


def rodape_menu():
    u = st.session_state.get("usuario")
    with st.sidebar:
        if u:
            st.caption(f"Conectado como **{u['nome']}**")
        st.caption(
            f"Os dados são copiados do {config.SISTEMA_ORIGEM} uma vez por dia, de madrugada. "
            "Lançamentos feitos hoje aparecem amanhã."
        )
        st.caption(f"Versão {__version__}")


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


def totais(itens):
    """Linha de totais. itens = [(rótulo, valor, tipo)], tipo: 'moeda', 'inteiro' ou 'pct'."""
    blocos = []
    for rotulo, valor, tipo in itens:
        neg = valor is not None and not pd.isna(valor) and float(valor) < -0.005 and tipo == "moeda"
        if tipo == "moeda":
            texto = f"<small>R$</small>{numero(valor)}"
        elif tipo == "inteiro":
            texto = numero(valor, 0)
        elif tipo == "pct":
            texto = "–" if valor is None or pd.isna(valor) else f"{numero(valor, 1)}%"
        else:
            texto = html.escape(str(valor))
        blocos.append(
            f'<div><div class="rot">{html.escape(rotulo)}</div>'
            f'<div class="val{" neg" if neg else ""}">{texto}</div></div>'
        )
    st.markdown(f'<div class="totais" style="--n:{len(itens)}">{"".join(blocos)}</div>', unsafe_allow_html=True)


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
        margin=dict(t=10, b=10, l=10, r=10),
        font=dict(family=FONTE, size=12, color=TEXTO),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        legend=dict(title_text="", orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        bargap=0.35,
        bargroupgap=0.08,
        separators=",.",
    )
    fig.update_xaxes(showgrid=False, linecolor=BORDA, ticks="")
    fig.update_yaxes(gridcolor="#E6EAEE", zeroline=True, zerolinecolor=BORDA, tickformat=",.0f", title_text="")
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
