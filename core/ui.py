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

# Paleta (a mesma do protótipo aprovado: azul tecnológico)
MARINHO = "#0A1F44"
AZUL = "#1652F0"
AZUL_ESCURO = MARINHO  # compatibilidade com telas antigas
AZUL_CLARO = "#E8F0FE"
CINZA_SERIE = "#A9BEE6"
LARANJA = "#F26B1D"
FUNDO = "#F3F6FB"
TEXTO = "#14213D"
TEXTO_SUAVE = "#5B6B85"
BORDA = "#E1E7F0"
NEGATIVO = "#C2410C"
POSITIVO = "#15803D"
FONTE = "Inter, 'Segoe UI', Arial, sans-serif"
FONTE_TITULO = "'Space Grotesk', Inter, 'Segoe UI', Arial, sans-serif"

HEXAGONOS = (
    '<svg class="hex" width="420" height="300" viewBox="0 0 420 300" aria-hidden="true">'
    '<g fill="none" stroke="#3D6FF3" stroke-width="2"><path d="M120 20l70 40v80l-70 40-70-40V60z"/>'
    '<path d="M260 100l70 40v80l-70 40-70-40v-80z"/><path d="M360 10l40 23v46l-40 23-40-23V33z"/></g></svg>'
)

CSS = f"""
<style>
/* Cabeçalho com o menu (azul-marinho) */
header[data-testid="stHeader"] {{ background: {MARINHO}; height: 3.75rem; }}
header[data-testid="stHeader"] a, header[data-testid="stHeader"] button,
header[data-testid="stHeader"] span, header[data-testid="stHeader"] p {{ color: #C9D6F2; }}
header[data-testid="stHeader"] [aria-current="page"], header[data-testid="stHeader"] [aria-expanded="true"] {{
    background: #16305E !important; border-radius: 8px;
}}
header[data-testid="stHeader"] [aria-current="page"] * {{ color: #fff !important; font-weight: 600; }}
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], footer, #MainMenu {{ display: none !important; }}
[data-testid="stHeaderLogo"] img, [data-testid="stLogo"] {{ height: 2.25rem !important; max-width: none; }}

[data-testid="stMainBlockContainer"] {{ padding: 4.1rem 2rem 2rem 2rem; max-width: 1440px; }}
[data-testid="stPlotlyChart"] {{ background: #fff; border-radius: 12px; padding: 0.4rem;
                                 box-shadow: 0 8px 24px rgba(10, 31, 68, 0.06); }}
[data-testid="stDataFrame"] {{ border-radius: 12px; overflow: hidden; }}

/* Barra de status (data dos dados e botões) */
.status-dados {{ font-size: 0.85rem; color: {TEXTO_SUAVE}; padding-top: 0.45rem; }}
.status-dados b {{ color: {TEXTO}; font-weight: 600; }}
.ponto {{ width: 9px; height: 9px; border-radius: 50%; background: #2BC48A; display: inline-block;
          margin-right: 0.45rem; vertical-align: 1px; }}
.ponto.alerta {{ background: #E0A43A; }}
.ponto.andamento {{ background: {AZUL}; animation: piscar 1.2s ease-in-out infinite; }}
@keyframes piscar {{ 50% {{ opacity: 0.35; }} }}
@media (prefers-reduced-motion: reduce) {{ .ponto.andamento {{ animation: none; }} }}

/* Faixa azul com o título da tela */
.faixa {{
    position: relative; overflow: hidden; background: {AZUL}; color: #fff;
    margin: 0.5rem -2rem 1.25rem -2rem; padding: 1.9rem 2rem 1.7rem 2rem;
}}
.faixa .hex {{ position: absolute; right: -60px; top: -10px; opacity: 0.9; }}
.faixa .contexto {{ position: relative; margin: 0 0 0.35rem; font-size: 0.82rem; font-weight: 600; color: #CFDDFD; }}
.faixa h1 {{ position: relative; margin: 0; padding: 0; font-family: {FONTE_TITULO}; font-weight: 700;
            font-size: 2.3rem; line-height: 1.12; color: #fff; }}
.faixa .desc {{ position: relative; margin: 0.5rem 0 0; font-size: 0.92rem; color: #DCE6FE; max-width: 60rem; }}

/* Cartões (filtros e blocos com borda) */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{
    background: #fff; border: 1px solid {BORDA}; border-radius: 12px;
    box-shadow: 0 8px 24px rgba(10, 31, 68, 0.06);
}}

/* Títulos de seção */
.secao {{ font-family: {FONTE_TITULO}; font-size: 1.2rem; font-weight: 600; color: {TEXTO};
          margin: 1.6rem 0 0.6rem 0; }}
.secao .ajuda, .totais .ajuda {{ font-family: {FONTE}; font-size: 0.78rem; font-weight: 400; color: {TEXTO_SUAVE};
                                 margin-left: 0.4rem; cursor: help; border-bottom: 1px dotted {TEXTO_SUAVE}; }}

/* Cartões de totais */
.totais {{ display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); gap: 1rem; margin: 0.4rem 0 1.1rem; }}
.totais > div {{ background: #fff; border-radius: 12px; padding: 1.1rem 1.25rem; min-width: 0;
                 box-shadow: 0 8px 24px rgba(10, 31, 68, 0.08); }}
.totais .rot {{ font-size: 0.85rem; font-weight: 600; color: {TEXTO_SUAVE}; }}
.totais .val {{ font-family: {FONTE_TITULO}; font-size: 1.75rem; font-weight: 600; color: {TEXTO};
                margin-top: 0.35rem; font-variant-numeric: tabular-nums; white-space: nowrap;
                overflow: hidden; text-overflow: ellipsis; }}
.totais .val small {{ font-size: 0.95rem; font-weight: 500; color: {TEXTO_SUAVE}; margin-right: 0.3rem; }}
.totais .val.neg {{ color: {NEGATIVO}; }}
.totais .nota {{ font-size: 0.8rem; color: {TEXTO_SUAVE}; margin-top: 0.3rem; }}

/* Campos e botões */
[data-testid="stWidgetLabel"] p {{ font-size: 0.82rem; color: {TEXTO_SUAVE}; font-weight: 500; }}
.stButton button, .stDownloadButton button, [data-testid="stPopover"] button {{ border-radius: 8px; font-weight: 600; }}
.stDownloadButton button {{ border-color: #C9D6F2; color: {AZUL}; background: #fff; }}
[data-testid="stCaptionContainer"] {{ color: {TEXTO_SUAVE}; }}
[data-testid="stExpander"] details {{ background: #fff; border-radius: 10px; border-color: {BORDA}; }}

/* Conversa do assistente */
[data-testid="stChatMessage"] {{ background: #fff; border: 1px solid {BORDA}; border-radius: 14px; padding: 1rem 1.1rem;
                                  box-shadow: 0 8px 24px rgba(10, 31, 68, 0.06); }}

/* Rodapé */
.rodape {{ margin-top: 2.5rem; padding-top: 0.9rem; border-top: 1px solid {BORDA}; font-size: 0.78rem;
           color: {TEXTO_SUAVE}; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.5rem; }}

@media (max-width: 900px) {{
    .totais {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .faixa h1 {{ font-size: 1.7rem; }}
    [data-testid="stMainBlockContainer"] {{ padding-left: 1rem; padding-right: 1rem; }}
    .faixa {{ margin-left: -1rem; margin-right: -1rem; padding-left: 1rem; padding-right: 1rem; }}
}}
</style>
"""

CSS_TV = """
<style>
/* Modo TV: sem menu, letras maiores; a tela se atualiza sozinha */
header[data-testid="stHeader"] { display: none !important; }
[data-testid="stMainBlockContainer"] { padding-top: 1rem; max-width: none; }
.stApp { zoom: 1.15; }
</style>
"""


def logo() -> str:
    """Logotipo do menu (hexágono + sigla), gerado com a sigla da configuração."""
    import tempfile
    from pathlib import Path

    sigla = html.escape(config.SIGLA)
    largura = 64 + 15 * len(config.SIGLA)
    largura = max(largura, 200)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="44" viewBox="0 0 {largura} 44">'
        '<path d="M22 2l18 10.5v21L22 44 4 33.5v-21z" fill="#1652F0"/>'
        '<path d="M15 29v-8M22 29V15M29 29v-5" stroke="#fff" stroke-width="3.2" stroke-linecap="round"/>'
        f'<text x="50" y="21" font-family="Arial, Helvetica, sans-serif" font-size="17" font-weight="700" '
        f'fill="#FFFFFF" letter-spacing="0.5">{sigla}</text>'
        f'<text x="50" y="37" font-family="Arial, Helvetica, sans-serif" font-size="12" fill="#9FB3DA">'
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


def texto_atualizacao() -> tuple[str, str]:
    """(classe do ponto, frase em HTML) sobre a data dos dados. Usada na barra e nas exportações."""
    df = db.ultima_atualizacao()
    if df.empty:
        return "alerta", "Dados ainda não copiados"
    copiado = _quando(df.iloc[0]["copiado_em"])
    origem = _quando(df.iloc[0]["origem_atualizado_em"])
    referencia = origem or copiado
    atrasado = referencia is not None and (pd.Timestamp.now().normalize() - referencia.normalize()).days >= 2
    partes = []
    if origem is not None:
        partes.append(f"{html.escape(config.SISTEMA_ORIGEM)} fechado em <b>{origem:%d/%m/%Y às %H:%M}</b>")
    if copiado is not None:
        partes.append(f"copiado para a plataforma em <b>{copiado:%d/%m/%Y às %H:%M}</b>")
    return ("alerta" if atrasado else ""), " · ".join(partes)


def barra_topo():
    """Data dos dados (a informação que o usuário mais precisa) e os botões de atualizar."""
    from core import auth, carga

    u = st.session_state.get("usuario") or {}
    admin = u.get("perfil") == "admin"
    pedido = carga.ultimo() if admin and carga.disponivel() else None
    em_andamento = bool(pedido and pedido["situacao"] in ("pendente", "em andamento"))
    classe, frase = texto_atualizacao()
    if em_andamento:
        classe, frase = "andamento", frase + " · <b>carga nova em andamento</b>"

    c1, c2, c3, c4 = st.columns([6, 1.25, 1.6, 1.05], vertical_alignment="center")
    with c1:
        st.markdown(
            f'<div class="status-dados"><span class="ponto {classe}"></span>{frase}</div>', unsafe_allow_html=True
        )
    with c2:
        if st.button(
            "Atualizar tela",
            icon=":material/refresh:",
            width="stretch",
            help="Recarrega a tela com os dados mais recentes que já estão na plataforma.",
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
            st.page_link("paginas/minha_conta.py", label="Minha conta", icon=":material/person:")
            st.button("Sair", icon=":material/logout:", on_click=auth.sair, width="stretch")
    if em_andamento or (admin and pedido and pedido["situacao"] == "erro"):
        st.caption(carga.descricao(pedido))
    _aviso_falha_sincronizacao()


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


def cabecalho(titulo: str, descricao: str | None = None, contexto: str | None = None):
    """Faixa azul com o título da tela."""
    ctx = f'<p class="contexto">{html.escape(contexto)}</p>' if contexto else ""
    desc = f'<p class="desc">{html.escape(descricao)}</p>' if descricao else ""
    st.markdown(
        f'<div class="faixa">{HEXAGONOS}{ctx}<h1>{html.escape(titulo)}</h1>{desc}</div>', unsafe_allow_html=True
    )


def _ajuda(texto: str | None) -> str:
    return f'<span class="ajuda" title="{html.escape(texto)}">como é calculado</span>' if texto else ""


def secao(titulo: str, ajuda: str | None = None):
    st.markdown(f'<div class="secao">{html.escape(titulo)}{_ajuda(ajuda)}</div>', unsafe_allow_html=True)


def como_calculado(texto: str):
    """Explicação, em português simples, de como os números da tela são calculados."""
    with st.expander("Como estes números são calculados", icon=":material/calculate:"):
        st.markdown(texto)


def rodape():
    st.markdown(
        f'<div class="rodape"><span>{html.escape(config.SIGLA)} · {html.escape(config.SISTEMA)} · '
        f"versão {__version__}</span><span>Os dados são copiados do {html.escape(config.SISTEMA_ORIGEM)} uma vez "
        "por dia, de madrugada: lançamentos feitos hoje aparecem amanhã.</span></div>",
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


def totais(itens):
    """Cartões de totais. Cada item: (rótulo, valor, tipo[, nota[, ajuda]]).

    tipo: 'moeda', 'inteiro', 'pct' ou 'texto'. nota: linha pequena sob o valor.
    ajuda: como o número é calculado (aparece ao passar o mouse em "como é calculado")."""
    blocos = []
    for item in itens:
        rotulo, valor, tipo = item[:3]
        nota = item[3] if len(item) > 3 else None
        ajuda = item[4] if len(item) > 4 else None
        vazio = valor is None or (not isinstance(valor, str) and pd.isna(valor))
        neg = not vazio and tipo == "moeda" and float(valor) < -0.005
        if vazio:
            texto = "–"
        elif tipo == "moeda":
            texto = f"<small>R$</small>{numero(valor)}"
        elif tipo == "inteiro":
            texto = numero(valor, 0)
        elif tipo == "pct":
            texto = f"{numero(valor, 1)}%"
        else:
            texto = html.escape(str(valor))
        blocos.append(
            f'<div><div class="rot">{html.escape(rotulo)}{_ajuda(ajuda)}</div>'
            f'<div class="val{" neg" if neg else ""}">{texto}</div>'
            + (f'<div class="nota">{html.escape(nota)}</div>' if nota else "")
            + "</div>"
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
    fig.update_yaxes(gridcolor="#EEF2F8", zeroline=True, zerolinecolor=BORDA, tickformat=",.0f", title_text="")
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
