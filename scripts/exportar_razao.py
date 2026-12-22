"""Exporta o razão (lançamentos) para Excel direto do banco do servidor, sem usar o Databricks.

Gera uma aba por entidade, com cabeçalho fixo, filtro e valores formatados. Aguenta
centenas de milhares de linhas (escrita em fluxo, sem carregar tudo na memória).

Uso (no servidor, dentro do container da plataforma):
  sudo docker compose exec -T plataforma python scripts/exportar_razao.py \\
       --inicio 2026-01-01 --fim 2026-11-30 --saida /tmp/razao.xlsx
  sudo docker compose cp plataforma:/tmp/razao.xlsx ./

Opções:
  --entidades 1001,1002      (padrão: as entidades permitidas da configuração)
  --departamento-prefixo 8   (só departamentos que começam com 8)
  --excluir-departamentos 8012
"""

import argparse
import os
import sys
import time
from pathlib import Path

import psycopg
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import config  # noqa: E402

CABECALHO = [
    "Entidade",
    "Nome da entidade",
    "Data",
    "Tipo lote",
    "Lote",
    "Item",
    "Subitem",
    "Conta",
    "Descrição da conta",
    "Subconta",
    "Departamento",
    "Nome do departamento",
    "Fundo",
    "Nome do fundo",
    "Restrição",
    "Valor",
    "Débito",
    "Crédito",
    "Histórico",
    "Comentário",
    "Criado por",
    "Assinado por",
]
LARGURAS = [9, 30, 11, 8, 8, 6, 8, 10, 38, 10, 13, 32, 7, 26, 9, 15, 15, 15, 50, 30, 28, 28]
MOEDA = '#,##0.00;[Red]-#,##0.00;"-"'

SQL = """
SELECT f.entidadecod, e.entidadenome, f.dataid::date, f.tipolote, f.numerolote, f.item, f.subitem,
       f.contacod, c.contanome_br, f.subcontacod, f.departamentocod, d.departamentonome_br,
       f.fundocod, fu.fundonome_br, f.restricaocod, f.valor,
       CASE WHEN f.valor > 0 THEN f.valor END, CASE WHEN f.valor < 0 THEN -f.valor END,
       f.historico, f.comentario, f.lotecriadopor, f.loteassinadopor
FROM contabil.fatorazao f
LEFT JOIN contabil.dimentidade e ON e.entidadecod = f.entidadecod
LEFT JOIN contabil.dimconta c ON c.contabusinesskey = f.contabusinesskey
LEFT JOIN contabil.dimdepartamento d ON d.departamentobusinesskey = f.departamentobusinesskey
LEFT JOIN contabil.dimfundo fu ON fu.fundocod = f.fundocod
WHERE f.entidadecod = %(ent)s AND f.dataid >= %(ini)s AND f.dataid < (%(fim)s::date + 1)
  {filtros}
ORDER BY f.dataid, f.tipolote, f.numerolote, f.item, f.subitem
"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--inicio", required=True, help="data inicial, AAAA-MM-DD")
    p.add_argument("--fim", required=True, help="data final (inclusive), AAAA-MM-DD")
    p.add_argument("--entidades", default=",".join(config.ENTIDADES_PERMITIDAS))
    p.add_argument("--departamento-prefixo", default="")
    p.add_argument("--excluir-departamentos", default="")
    p.add_argument("--saida", default="/tmp/razao.xlsx")
    a = p.parse_args()

    entidades = [e.strip() for e in a.entidades.split(",") if e.strip()]
    fora = set(entidades) - set(config.ENTIDADES_PERMITIDAS)
    if fora:
        sys.exit(f"Entidades fora das permitidas na configuração: {', '.join(sorted(fora))}")

    filtros, params = "", {"ini": a.inicio, "fim": a.fim}
    if a.departamento_prefixo:
        filtros += " AND f.departamentocod LIKE %(prefixo)s"
        params["prefixo"] = a.departamento_prefixo + "%"
    if a.excluir_departamentos:
        filtros += " AND f.departamentocod <> ALL(%(excluir)s)"
        params["excluir"] = [d.strip() for d in a.excluir_departamentos.split(",") if d.strip()]

    url = os.environ["POSTGRES_URL"].replace("postgresql+psycopg", "postgresql")
    fonte_cab = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    fundo_cab = PatternFill("solid", fgColor="17324D")
    wb = Workbook(write_only=True)
    total, t0 = 0, time.time()

    with psycopg.connect(url) as conn:
        for ent in entidades:
            ws = wb.create_sheet(f"Razão {ent}")
            for i, largura in enumerate(LARGURAS):
                ws.column_dimensions[chr(65 + i)].width = largura
            ws.freeze_panes = "A2"
            cab = []
            for titulo in CABECALHO:
                c = WriteOnlyCell(ws, value=titulo)
                c.font, c.fill = fonte_cab, fundo_cab
                cab.append(c)
            ws.append(cab)

            n = 0
            with conn.cursor(name=f"razao_{ent}") as cur:
                cur.itersize = 20000
                cur.execute(SQL.format(filtros=filtros), {**params, "ent": ent})
                for registro in cur:
                    # textos com caracteres de controle (vindos do sistema de origem) quebram o Excel
                    linha = [ILLEGAL_CHARACTERS_RE.sub("", c) if isinstance(c, str) else c for c in registro]
                    data = WriteOnlyCell(ws, value=linha[2])
                    data.number_format = "DD/MM/YYYY"
                    linha[2] = data
                    for k in (15, 16, 17):
                        if linha[k] is not None:
                            v = WriteOnlyCell(ws, value=float(linha[k]))
                            v.number_format = MOEDA
                            linha[k] = v
                    ws.append(linha)
                    n += 1
                    if n % 100_000 == 0:
                        print(f"  {ent}: {n:,} linhas...".replace(",", "."), flush=True)
            ws.auto_filter.ref = f"A1:V{n + 1}"
            print(f"Entidade {ent}: {n:,} linhas".replace(",", "."), flush=True)
            total += n

    wb.save(a.saida)
    print(f"Pronto: {total:,} linhas em {time.time() - t0:.0f}s -> {a.saida}".replace(",", "."))


if __name__ == "__main__":
    main()
