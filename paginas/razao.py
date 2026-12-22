from datetime import date

import streamlit as st

from core import db, exportar, filtros, ui

LIMITE = 50_000

ui.cabecalho("Razão", "Lançamentos contábeis da entidade no período. Até 50 mil lançamentos por consulta.")

with st.container(border=True):
    c1, c2 = st.columns([3, 2])
    with c1:
        entidade = ui.filtro_entidade()
    with c2:
        hoje = date.today()
        periodo = st.date_input("Período", (hoje.replace(day=1), hoje), format="DD/MM/YYYY")
    t1, t2, t3, t4 = st.tabs(["Lançamento", "Conta", "Departamento", "Fundo, restrição e subconta"])
    with t1:
        fl = filtros.lancamentos("raz", entidade)
    with t2:
        fc = filtros.contas("raz")
    with t3:
        fd = filtros.departamentos("raz", entidade)
    with t4:
        ff = filtros.fundo_restricao("raz")
    flt = fl + fc + fd + ff

if not isinstance(periodo, tuple) or len(periodo) != 2:
    st.info("Informe a data inicial e a data final do período.")
    st.stop()
inicio, fim = periodo

df = db.consultar(
    f"""
    SELECT f.dataid::date AS data, f.tipolote, f.numerolote AS lote, f.item, f.subitem,
           f.contacod AS conta, c.contanome_br AS nome_conta, f.subcontacod AS subconta,
           f.departamentocod AS departamento, d.departamentonome_br AS departamento_nome,
           f.fundocod AS fundo, f.restricaocod AS restricao,
           f.valor,
           CASE WHEN f.valor > 0 THEN f.valor END AS debito,
           CASE WHEN f.valor < 0 THEN -f.valor END AS credito,
           f.historico, f.comentario,
           f.lotecriadopor AS criado_por, f.loteassinadopor AS assinado_por
    FROM contabil.fatorazao f
    LEFT JOIN contabil.dimconta c ON c.contabusinesskey = f.contabusinesskey
    LEFT JOIN contabil.dimdepartamento d ON d.departamentobusinesskey = f.departamentobusinesskey
    WHERE f.entidadecod = :e
      AND f.dataid >= :ini AND f.dataid < (CAST(:fim AS date) + 1)
      {flt.sql}
    ORDER BY f.dataid, f.tipolote, f.numerolote, f.item, f.subitem
    LIMIT :lim
""",
    {"e": entidade, "ini": inicio, "fim": fim, "lim": LIMITE, **flt.params},
)

NOTAS = """
- Cada linha é um lançamento contábil (item do lote) da entidade no período.
- **Débitos** e **Créditos** separam o valor pelo sentido; créditos aparecem negativos.
- **Lotes**: combinações distintas de tipo e número de lote.
- A consulta traz no máximo 50.000 lançamentos; acima disso, use mais filtros.
"""
filtros.mostrar_resumo(flt)
ui.totais(
    [
        ("Lançamentos", len(df), "inteiro"),
        ("Lotes", df[["tipolote", "lote"]].drop_duplicates().shape[0] if not df.empty else 0, "inteiro"),
        ("Débitos", df["debito"].sum() if not df.empty else 0, "moeda"),
        ("Créditos", df["credito"].sum() if not df.empty else 0, "moeda"),
    ]
)

if df.empty:
    st.info("Nenhum lançamento encontrado. Amplie o período ou remova algum filtro.")
    st.stop()
if len(df) >= LIMITE:
    st.warning("A consulta atingiu o limite de 50.000 lançamentos. Reduza o período ou use mais filtros.")

ui.tabela(
    df,
    ["valor", "debito", "credito"],
    altura=560,
    column_config={"Data": st.column_config.DateColumn(format="DD/MM/YYYY")},
)
st.caption(f"Período de {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}.")
resumo = [f"Entidade {entidade}", f"Período {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}"] + flt.resumo
exportar.botoes(
    df,
    f"Razão – {entidade} – {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}",
    f"razao_{entidade}_{inicio:%Y%m%d}_{fim:%Y%m%d}",
    resumo,
    ["valor", "debito", "credito"],
    notas=NOTAS,
)
