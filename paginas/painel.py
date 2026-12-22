from datetime import date

import plotly.graph_objects as go
import streamlit as st

from core import db, exportar, filtros, ui

ui.cabecalho(
    "Resumo do ano",
    "Receitas (contas do grupo 3) e despesas (grupo 4) da entidade, calculadas a partir dos lançamentos.",
)

with st.container(border=True):
    c1, c2, c3 = st.columns([3, 1, 2])
    with c1:
        entidade = ui.filtro_entidade()
    anos = db.anos(entidade)
    if not anos:
        st.info("Não há dados para esta entidade.")
        st.stop()
    with c2:
        ano = st.selectbox("Exercício", anos)
    with c3:
        meses = st.select_slider(
            "Meses",
            options=list(range(1, 13)),
            value=(1, db.ultimo_mes(entidade, ano)),
            format_func=lambda m: ui.MESES[m - 1],
        )
    with st.expander("Mais filtros: departamento, conta, fundo e restrição"):
        t1, t2, t3 = st.tabs(["Departamento", "Conta", "Fundo e restrição"])
        with t1:
            fd = filtros.departamentos("painel", entidade)
        with t2:
            fc = filtros.contas("painel", mostrar_grupo=False)
        with t3:
            ff = filtros.fundo_restricao("painel", subconta=False)
    flt = fd + fc + ff

ini = date(ano, meses[0], 1)
fim = date(ano + (meses[1] == 12), meses[1] % 12 + 1, 1)
periodo = f"{ui.MESES[meses[0] - 1]} a {ui.MESES[meses[1] - 1]}/{ano}"
resumo_filtros = [f"Entidade {entidade}", f"Período {periodo}"] + flt.resumo
filtros.mostrar_resumo(flt)

base = f"""FROM contabil.fatorazao f
    WHERE f.entidadecod = :e AND f.dataid >= :ini AND f.dataid < :fim {flt.sql}"""
params = {"e": entidade, "ini": ini, "fim": fim, **flt.params}

mensal = db.consultar(
    f"""
    SELECT EXTRACT(MONTH FROM f.dataid)::int AS mes,
           -SUM(f.valor) FILTER (WHERE f.contacod LIKE '3%') AS receitas,
            SUM(f.valor) FILTER (WHERE f.contacod LIKE '4%') AS despesas,
           COUNT(*) AS lancamentos
    {base}
    GROUP BY 1 ORDER BY 1
""",
    params,
).fillna(0)
mensal["resultado"] = mensal["receitas"] - mensal["despesas"]

NOTAS = """
- **Receitas**: soma dos lançamentos nas contas do grupo 3, com o sinal invertido (crédito vira positivo).
- **Despesas**: soma dos lançamentos nas contas do grupo 4 (débito positivo).
- **Resultado**: receitas menos despesas. Negativo (em laranja) quando as despesas são maiores.
- **Lançamentos**: quantidade de linhas de lançamento contábil no período e nos filtros escolhidos.
- Os valores vêm dos lançamentos copiados do sistema contábil; lançamentos feitos hoje aparecem amanhã.
"""
ui.totais(
    [
        ("Receitas", mensal["receitas"].sum(), "moeda", None, "Lançamentos do grupo 3, com sinal invertido."),
        ("Despesas", mensal["despesas"].sum(), "moeda", None, "Lançamentos do grupo 4."),
        ("Resultado", mensal["resultado"].sum(), "moeda", None, "Receitas menos despesas."),
        ("Lançamentos", mensal["lancamentos"].sum(), "inteiro"),
    ]
)
ui.como_calculado(NOTAS)

# --- Evolução mensal --------------------------------------------------------
ui.secao("Receitas e despesas por mês")
if mensal.empty:
    st.info("Nenhum lançamento para os filtros escolhidos.")
    st.stop()
rot = [ui.MESES[int(m) - 1] for m in mensal["mes"]]
fig = go.Figure(
    [
        go.Bar(
            name="Receitas",
            x=rot,
            y=mensal["receitas"].astype(float),
            marker_color=ui.AZUL,
            hovertemplate="%{x}: R$ %{y:,.2f}<extra>Receitas</extra>",
        ),
        go.Bar(
            name="Despesas",
            x=rot,
            y=mensal["despesas"].astype(float),
            marker_color=ui.CINZA_SERIE,
            hovertemplate="%{x}: R$ %{y:,.2f}<extra>Despesas</extra>",
        ),
    ]
)
st.plotly_chart(ui.estilo_grafico(fig, 300), width="stretch", config={"displayModeBar": False})

tab_mensal = mensal.assign(mes=mensal["mes"].map(lambda m: ui.MESES_LONGOS[int(m) - 1]))
tab_mensal["receitas_acumuladas"] = mensal["receitas"].cumsum()
tab_mensal["despesas_acumuladas"] = mensal["despesas"].cumsum()
tab_mensal["resultado_acumulado"] = mensal["resultado"].cumsum()
tab_mensal = tab_mensal[
    [
        "mes",
        "receitas",
        "despesas",
        "resultado",
        "receitas_acumuladas",
        "despesas_acumuladas",
        "resultado_acumulado",
        "lancamentos",
    ]
]
with st.expander("Ver tabela mensal"):
    vals_m = ["receitas", "despesas", "resultado", "receitas_acumuladas", "despesas_acumuladas", "resultado_acumulado"]
    ui.tabela(tab_mensal, vals_m)
    exportar.botoes(
        tab_mensal,
        f"Receitas e despesas por mês – {entidade} – {periodo}",
        f"resumo_mensal_{entidade}_{ano}",
        resumo_filtros,
        vals_m,
        chave="mensal",
        notas=NOTAS,
    )

# --- Por departamento ------------------------------------------------------------
ui.secao("Por departamento")
por_dep = db.consultar(
    f"""
    SELECT f.departamentocod AS codigo, d.departamentonome_br AS departamento,
           COALESCE(-SUM(f.valor) FILTER (WHERE f.contacod LIKE '3%'), 0) AS receitas,
           COALESCE( SUM(f.valor) FILTER (WHERE f.contacod LIKE '4%'), 0) AS despesas
    {base.replace("FROM contabil.fatorazao f", "FROM contabil.fatorazao f LEFT JOIN contabil.dimdepartamento d ON d.departamentobusinesskey = f.departamentobusinesskey")}
      AND (f.contacod LIKE '3%' OR f.contacod LIKE '4%')
    GROUP BY 1, 2
    ORDER BY despesas DESC
""",
    params,
)
por_dep["resultado"] = por_dep["receitas"] - por_dep["despesas"]
ui.tabela(por_dep, ["receitas", "despesas", "resultado"])
exportar.botoes(
    por_dep,
    f"Resultado por departamento – {entidade} – {periodo}",
    f"resultado_por_departamento_{entidade}_{ano}",
    resumo_filtros,
    ["receitas", "despesas", "resultado"],
    chave="dep",
    notas=NOTAS,
)

# --- Por conta -------------------------------------------------------------------
ui.secao("Por conta de receita e despesa")
por_conta = db.consultar(
    f"""
    SELECT f.contacod AS conta, c.contanome_br AS nome,
           CASE WHEN f.contacod LIKE '3%' THEN 'Receita' ELSE 'Despesa' END AS natureza,
           CASE WHEN f.contacod LIKE '3%' THEN -SUM(f.valor) ELSE SUM(f.valor) END AS valor,
           COUNT(*) AS lancamentos
    {base.replace("FROM contabil.fatorazao f", "FROM contabil.fatorazao f LEFT JOIN contabil.dimconta c ON c.contabusinesskey = f.contabusinesskey")}
      AND (f.contacod LIKE '3%' OR f.contacod LIKE '4%')
    GROUP BY 1, 2, 3
    ORDER BY 3 DESC, 1
""",
    params,
)
ui.tabela(por_conta, ["valor"])
exportar.botoes(
    por_conta,
    f"Receitas e despesas por conta – {entidade} – {periodo}",
    f"receitas_despesas_por_conta_{entidade}_{ano}",
    resumo_filtros,
    ["valor"],
    chave="conta",
    notas=NOTAS,
)
