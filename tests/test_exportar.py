from datetime import date
from io import BytesIO

import numpy as np
import pandas as pd
from openpyxl import load_workbook

from core import exportar


def _dados():
    return pd.DataFrame(
        {
            "data": [date(2026, 1, 5), date(2026, 1, 6)],
            "conta": ["4211", "3111"],
            "historico": ["Energia elétrica", "Mensalidades"],
            "comentario": [None, None],  # coluna toda vazia
            "valor": [1500.5, -2000.0],
            "debito": [1500.5, np.nan],
            "credito": [np.nan, 2000.0],
        }
    )


def test_excel_tem_cabecalho_dados_e_total():
    conteudo = exportar.excel(
        _dados(),
        "Razão – 1001 – 01/01/2026 a 31/01/2026",
        ["Entidade 1001"],
        ["valor", "debito", "credito"],
        (),
        "21/12/2026 03:30",
    )
    ws = load_workbook(BytesIO(conteudo)).active
    assert ws.title == "Razão"  # "/" do título não pode ir para o nome da aba
    assert ws["A3"].value.startswith("Razão")
    assert "Entidade 1001" in ws["A4"].value
    assert ws["A7"].value == "Data" and ws["E7"].value == "Valor"
    assert ws["E8"].value == 1500.5
    assert ws["E10"].value.startswith("=SUBTOTAL(9,E8:E9")


def test_pdf_e_gerado_mesmo_com_coluna_vazia():
    conteudo = exportar.pdf(_dados(), "Razão – 1001", ["Entidade 1001"], ["valor", "debito", "credito"], (), "x")
    assert conteudo.startswith(b"%PDF")
    assert len(conteudo) > 1000


def test_pdf_limita_linhas():
    grande = pd.concat([_dados()] * (exportar.LIMITE_PDF // 2 + 10), ignore_index=True)
    conteudo = exportar.pdf(grande, "Grande", [], ["valor"], (), "x")
    assert conteudo.startswith(b"%PDF")
