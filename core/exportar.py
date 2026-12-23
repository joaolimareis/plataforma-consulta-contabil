"""Exportações no modelo institucional: Excel e PDF com cabeçalho da instituição,
filtros aplicados, data dos dados e linha de totais.

Para usar o logotipo, coloque o arquivo em assets/logo.png (fundo transparente ou branco).
"""

import os
import re
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st

from core import config, db, ui

_RAIZ = os.path.dirname(os.path.dirname(__file__))
_LOGO_INSTITUICAO = os.path.join(_RAIZ, "assets", "logo.png")
LOGO = _LOGO_INSTITUICAO if os.path.exists(_LOGO_INSTITUICAO) else os.path.join(_RAIZ, "static", "icone.png")
INSTITUICAO = config.NOME
SISTEMA = config.SISTEMA
LIMITE_PDF = 5000

AZUL_ESCURO = "003B6F"
AZUL = "E3A008"
AZUL_CLARO = "E6EEF6"
CINZA = "F6F8FC"
TEXTO_SUAVE = "5A6878"
NEGATIVO = "B42318"


def _data_dados() -> str:
    """Frase sobre a data dos dados, igual à da barra no topo da tela."""
    df = db.ultima_atualizacao()
    if df.empty:
        return "dados ainda não copiados"
    origem = df.iloc[0].get("origem_atualizado_em")
    copiado = df.iloc[0].get("copiado_em")
    partes = []
    if origem is not None and not pd.isna(origem):
        partes.append(f"{config.SISTEMA_ORIGEM} fechado em {pd.Timestamp(origem):%d/%m/%Y às %H:%M}")
    if copiado is not None and not pd.isna(copiado):
        partes.append(f"copiado em {pd.Timestamp(copiado):%d/%m/%Y às %H:%M}")
    return " · ".join(partes) or "data dos dados desconhecida"


def _por(email: str) -> str:
    """Marca de quem gerou o arquivo: se ele circular fora da instituição, dá para saber a origem."""
    return f" por {email}" if email else ""


def _tamanho_texto(serie: pd.Series, n=300) -> int:
    """Tamanho típico (90%) do texto de uma coluna; colunas vazias contam como 0."""
    tam = serie.head(n).map(lambda v: 0 if v is None or (not isinstance(v, str) and pd.isna(v)) else len(str(v)))
    return int(tam.quantile(0.9)) if len(tam) else 0


def _preparar(df: pd.DataFrame, valores, percentuais) -> pd.DataFrame:
    out = df.rename(columns=ui.rotulo).copy()
    for c in [ui.rotulo(v) for v in list(valores) + list(percentuais)]:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    return out


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
def excel(
    df: pd.DataFrame,
    titulo: str,
    filtros: list[str],
    valores=(),
    percentuais=(),
    data_dados="",
    notas: str | None = None,
    inteiros=(),
    gerado_por: str = "",
) -> bytes:
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    dados = _preparar(df, valores, percentuais)
    col_val = {ui.rotulo(v) for v in valores}
    col_pct = {ui.rotulo(v) for v in percentuais}
    col_int = {ui.rotulo(v) for v in inteiros}
    ncol = max(len(dados.columns), 4)

    wb = Workbook()
    ws = wb.active
    ws.title = (re.sub(r"[\\/*?:\[\]]", "-", titulo.split(" – ")[0]) or "Relatório")[:31]
    fonte = "Arial"
    faixa = PatternFill("solid", fgColor=AZUL_ESCURO)

    # Cabeçalho institucional (linhas 1 a 5)
    for linha in (1, 2):
        for j in range(1, ncol + 1):
            ws.cell(row=linha, column=j).fill = faixa
    ws.row_dimensions[1].height = 24
    ws.row_dimensions[2].height = 18
    inicio_txt = 1
    if os.path.exists(LOGO):
        img = Image(LOGO)
        img.height, img.width = 38, int(38 * img.width / img.height)
        ws.add_image(img, "A1")
        inicio_txt = 2
    ws.cell(row=1, column=inicio_txt, value=config.SIGLA).font = Font(name=fonte, size=14, bold=True, color="FFFFFF")
    ws.cell(row=2, column=inicio_txt, value=f"{INSTITUICAO} · {SISTEMA}").font = Font(
        name=fonte, size=9, color="C9D6F2"
    )
    ws.cell(row=3, column=1, value=titulo).font = Font(name=fonte, size=13, bold=True, color=AZUL_ESCURO)
    ws.row_dimensions[3].height = 22
    ws.cell(row=4, column=1, value="Filtros: " + ("; ".join(filtros) if filtros else "nenhum")).font = Font(
        name=fonte, size=9, color=TEXTO_SUAVE
    )
    ws.cell(
        row=5,
        column=1,
        value=f"Dados: {data_dados} · Gerado em {datetime.now():%d/%m/%Y às %H:%M}{_por(gerado_por)} · {len(dados):,} linhas".replace(
            ",", "."
        ),
    ).font = Font(name=fonte, size=9, color=TEXTO_SUAVE)
    if notas:
        ws.cell(row=6, column=1, value="Como os números são calculados: veja a aba Notas").font = Font(
            name=fonte, size=9, italic=True, color=AZUL
        )

    # Tabela
    lin_cab = 7
    Border(bottom=Side(style="thin", color="D3D9DF"))
    for j, nome in enumerate(dados.columns, 1):
        c = ws.cell(row=lin_cab, column=j, value=nome)
        c.font = Font(name=fonte, size=10, bold=True, color="FFFFFF")
        c.fill = faixa
        c.alignment = Alignment(
            horizontal="right" if nome in col_val | col_pct | col_int else "left", vertical="center", wrap_text=True
        )
    ws.row_dimensions[lin_cab].height = 28
    moeda = '#,##0.00;[Red]-#,##0.00;"-"'
    inteiro = '#,##0;[Red]-#,##0;"0"'
    fnorm = Font(name=fonte, size=10)
    for i, linha in enumerate(dados.itertuples(index=False), lin_cab + 1):
        for j, v in enumerate(linha, 1):
            if v is None or (not isinstance(v, str) and pd.isna(v)):
                continue
            if hasattr(v, "item"):
                v = v.item()
            c = ws.cell(row=i, column=j, value=v)
            c.font = fnorm
            nome = dados.columns[j - 1]
            if nome in col_val:
                c.number_format = moeda
            elif nome in col_pct:
                c.number_format = "0.0;[Red]-0.0"
            elif nome in col_int:
                c.number_format = inteiro
            elif isinstance(v, (datetime, pd.Timestamp)) or type(v).__name__ == "date":
                c.number_format = "DD/MM/YYYY"
    ultima = lin_cab + len(dados)

    # Totais (fórmulas)
    if col_val and len(dados):
        tot = ultima + 1
        ws.cell(row=tot, column=1, value="Total").font = Font(name=fonte, size=10, bold=True)
        for j, nome in enumerate(dados.columns, 1):
            celula = ws.cell(row=tot, column=j)
            celula.fill = PatternFill("solid", fgColor=AZUL_CLARO)
            celula.border = Border(top=Side(style="thin", color=AZUL_ESCURO))
            if nome in col_val:
                letra = get_column_letter(j)
                celula.value = f"=SUBTOTAL(9,{letra}{lin_cab + 1}:{letra}{ultima})"
                celula.number_format = moeda
                celula.font = Font(name=fonte, size=10, bold=True)
        ws.cell(
            row=tot + 1, column=1, value="O total soma só as linhas visíveis quando o filtro está ativo."
        ).font = Font(name=fonte, size=8, italic=True, color=TEXTO_SUAVE)

    # Larguras
    for j, nome in enumerate(dados.columns, 1):
        largura = max(len(str(nome)), _tamanho_texto(dados.iloc[:, j - 1], 200))
        if nome in col_val:
            largura = max(largura, 14)
        ws.column_dimensions[get_column_letter(j)].width = min(max(largura + 4, 11), 55)
    ws.freeze_panes = ws.cell(row=lin_cab + 1, column=1)
    if len(dados):
        ws.auto_filter.ref = f"A{lin_cab}:{get_column_letter(len(dados.columns))}{ultima}"
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{lin_cab}:{lin_cab}"
    ws.oddFooter.left.text = f"{config.SIGLA} · {titulo}"
    ws.oddFooter.left.size = 8
    ws.oddFooter.right.text = "Página &P de &N"
    ws.oddFooter.right.size = 8

    if notas:
        wn = wb.create_sheet("Notas")
        wn.sheet_view.showGridLines = False
        wn.column_dimensions["A"].width = 110
        wn.cell(row=1, column=1, value=f"{titulo} – como os números são calculados").font = Font(
            name=fonte, size=12, bold=True, color=AZUL_ESCURO
        )
        linhas = [t.strip().lstrip("-• ").replace("**", "") for t in notas.strip().splitlines() if t.strip()]
        linhas += ["", f"Filtros: {'; '.join(filtros) if filtros else 'nenhum'}", f"Dados: {data_dados}"]
        for i, texto in enumerate(linhas, 3):
            c = wn.cell(row=i, column=1, value=texto)
            c.font = Font(name=fonte, size=10)
            c.alignment = Alignment(wrap_text=True, vertical="top")

    buf = BytesIO()
    wb.properties.creator = gerado_por or config.SIGLA
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def pdf(
    df: pd.DataFrame,
    titulo: str,
    filtros: list[str],
    valores=(),
    percentuais=(),
    data_dados="",
    notas: str | None = None,
    inteiros=(),
    gerado_por: str = "",
) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as canvas_mod
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    dados = _preparar(df, valores, percentuais)
    cortado = len(dados) > LIMITE_PDF
    total_linhas = len(dados)
    col_val = [c for c in dados.columns if c in {ui.rotulo(v) for v in valores}]
    col_pct = [c for c in dados.columns if c in {ui.rotulo(v) for v in percentuais}]
    col_int = [c for c in dados.columns if c in {ui.rotulo(v) for v in inteiros}]
    totais = {c: dados[c].sum() for c in col_val}
    dados = dados.head(LIMITE_PDF)

    azul = colors.HexColor("#" + AZUL_ESCURO)
    suave = colors.HexColor("#" + TEXTO_SUAVE)
    pagina = landscape(A4)
    margem = 12 * mm
    largura_util = pagina[0] - 2 * margem
    gerado = f"{datetime.now():%d/%m/%Y %H:%M}"

    def moldura(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(azul)
        canvas.rect(0, pagina[1] - 16 * mm, pagina[0], 16 * mm, stroke=0, fill=1)
        x = margem
        if os.path.exists(LOGO):
            canvas.drawImage(
                LOGO,
                x,
                pagina[1] - 13.5 * mm,
                height=11 * mm,
                width=28 * mm,
                preserveAspectRatio=True,
                mask="auto",
                anchor="w",
            )
            x += 31 * mm
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(x, pagina[1] - 9 * mm, config.SIGLA)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#C9D6F2"))
        canvas.drawString(x, pagina[1] - 13 * mm, f"{INSTITUICAO} · {SISTEMA}")
        canvas.drawRightString(pagina[0] - margem, pagina[1] - 10 * mm, f"Dados: {data_dados}")
        canvas.setFillColor(colors.HexColor("#" + AZUL))
        canvas.rect(0, pagina[1] - 16.8 * mm, pagina[0], 0.8 * mm, stroke=0, fill=1)
        canvas.setFillColor(suave)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(margem, 7 * mm, f"Gerado em {gerado}{_por(gerado_por)} · {titulo}"[:160])
        canvas.restoreState()

    est_titulo = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=14, textColor=azul, spaceAfter=3)
    est_info = ParagraphStyle("i", fontName="Helvetica", fontSize=7.5, textColor=suave, leading=9.5)
    est_nota_tit = ParagraphStyle("nt", fontName="Helvetica-Bold", fontSize=9, textColor=azul, spaceBefore=8)
    est_nota = ParagraphStyle("n", fontName="Helvetica", fontSize=7.5, textColor=suave, leading=10)
    est_cel = ParagraphStyle("c", fontName="Helvetica", fontSize=6.5, leading=8)
    est_cab = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=6.8, leading=8, textColor=colors.white)
    est_cab_dir = ParagraphStyle("hd", parent=est_cab, alignment=2)

    elementos = [
        Paragraph(escape(titulo), est_titulo),
        Paragraph("Filtros: " + escape("; ".join(filtros) if filtros else "nenhum"), est_info),
        Paragraph(
            f"{total_linhas:,} linhas".replace(",", ".")
            + (
                f" (o PDF mostra as primeiras {LIMITE_PDF:,}; use o Excel para a lista completa)".replace(",", ".")
                if cortado
                else ""
            ),
            est_info,
        ),
        Spacer(1, 4 * mm),
    ]

    def fmt(c, v):
        if v is None or (not isinstance(v, str) and pd.isna(v)):
            return ""
        if c in col_val:
            return ui.numero(v)
        if c in col_pct:
            return ui.numero(v, 1)
        if c in col_int:
            return ui.numero(v, 0)
        if hasattr(v, "strftime"):
            return v.strftime("%d/%m/%Y")
        texto = str(v)
        return texto if len(texto) <= 90 else texto[:87] + "..."

    colunas = list(dados.columns)
    corpo = [
        [
            Paragraph(escape(c), est_cab_dir if (c in col_val or c in col_pct or c in col_int) else est_cab)
            for c in colunas
        ]
    ]
    for linha in dados.itertuples(index=False):
        corpo.append(
            [
                fmt(c, v) if (c in col_val or c in col_pct or c in col_int) else Paragraph(escape(fmt(c, v)), est_cel)
                for c, v in zip(colunas, linha, strict=False)
            ]
        )
    if col_val:
        corpo.append(["Total"] + [ui.numero(totais[c]) if c in col_val else "" for c in colunas[1:]])

    # Larguras proporcionais ao conteúdo
    pesos = []
    for c in colunas:
        if c in col_val or c in col_pct or c in col_int:
            pesos.append(11)
        else:
            pesos.append(min(max(len(c), _tamanho_texto(dados[c]), 5), 45))
    soma = sum(pesos)
    larguras = [largura_util * p / soma for p in pesos]

    tabela = LongTable(corpo, colWidths=larguras, repeatRows=1)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), azul),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 6.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#" + CINZA)]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D3D9DF")),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    for c in col_val + col_pct + col_int:
        j = colunas.index(c)
        estilo.append(("ALIGN", (j, 1), (j, -1), "RIGHT"))
        for i, linha in enumerate(corpo[1:], 1):
            texto = linha[j]
            if isinstance(texto, str) and texto.startswith("-"):
                estilo.append(("TEXTCOLOR", (j, i), (j, i), colors.HexColor("#" + NEGATIVO)))
    if col_val:
        estilo += [
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#" + AZUL_CLARO)),
            ("LINEABOVE", (0, -1), (-1, -1), 0.6, azul),
        ]
    tabela.setStyle(TableStyle(estilo))
    elementos.append(tabela)
    if notas:
        elementos.append(Paragraph("Como os números são calculados", est_nota_tit))
        for t in notas.strip().splitlines():
            t = t.strip().lstrip("-• ")
            if t:
                elementos.append(Paragraph(re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(t)), est_nota))

    class _Paginas(canvas_mod.Canvas):
        """Escreve "Página X de Y" depois de saber o total de páginas."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._estados = []

        def showPage(self):  # noqa: N802 (nome da ReportLab)
            self._estados.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._estados)
            for estado in self._estados:
                self.__dict__.update(estado)
                self.setFont("Helvetica", 7)
                self.setFillColor(suave)
                self.drawRightString(pagina[0] - margem, 7 * mm, f"Página {self._pageNumber} de {total}")
                super().showPage()
            super().save()

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagina,
        leftMargin=margem,
        rightMargin=margem,
        topMargin=22 * mm,
        bottomMargin=13 * mm,
        title=titulo,
        author=gerado_por or config.SIGLA,
    )
    doc.build(elementos, onFirstPage=moldura, onLaterPages=moldura, canvasmaker=_Paginas)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Botões
# ---------------------------------------------------------------------------
def botoes(
    df: pd.DataFrame,
    titulo: str,
    nome_arquivo: str,
    filtros: list[str],
    valores=(),
    percentuais=(),
    chave: str | None = None,
    notas: str | None = None,
    inteiros=(),
):
    """Dois botões lado a lado. Os arquivos só são gerados quando a pessoa clica.

    notas: como os números são calculados (vai para a aba Notas do Excel e para o fim do PDF)."""
    from core import auth

    u = st.session_state.get("usuario") or {}
    if u.get("perfil") == "tela":  # a TV só mostra; não exporta
        return
    email = u.get("email", "")
    chave = chave or nome_arquivo
    quando = _data_dados()  # calculado aqui: o arquivo é gerado fora da execução da página

    def gerar(formato):
        auth.registrar(email, "exportacao", f"{formato}: {titulo} ({len(df)} linhas)")
        funcao = excel if formato == "excel" else pdf
        return funcao(df, titulo, filtros, valores, percentuais, quando, notas, inteiros, email)

    c1, c2, _ = st.columns([1, 1, 4])
    with c1:
        st.download_button(
            "Exportar Excel",
            icon=":material/table_view:",
            data=lambda: gerar("excel"),
            file_name=f"{nome_arquivo}.xlsx",
            key=f"xls_{chave}",
            width="stretch",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            on_click="ignore",
        )
    with c2:
        st.download_button(
            "Exportar PDF",
            icon=":material/picture_as_pdf:",
            data=lambda: gerar("pdf"),
            file_name=f"{nome_arquivo}.pdf",
            key=f"pdf_{chave}",
            width="stretch",
            mime="application/pdf",
            on_click="ignore",
        )
