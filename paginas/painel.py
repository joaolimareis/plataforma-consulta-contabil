from datetime import date

import plotly.graph_objects as go
import streamlit as st

from core import db, exportar, filtros, ui

ui.cabecalho("Resumo do ano")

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
    with st.expander("Mais filtros"):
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
SQL_MENSAL = f"""
    SELECT EXTRACT(MONTH FROM f.dataid)::int AS mes,
           -SUM(f.valor) FILTER (WHERE f.contacod LIKE '3%') AS receitas,
            SUM(f.valor) FILTER (WHERE f.contacod LIKE '4%') AS despesas,
           COUNT(*) AS lancamentos
    {base}
    GROUP BY 1 ORDER BY 1
"""
mensal = db.consultar(SQL_MENSAL, params).fillna(0)
mensal["resultado"] = mensal["receitas"] - mensal["despesas"]
# Mesmo período do ano anterior, para a comparação nos cartões
anterior = db.consultar(
    SQL_MENSAL, {**params, "ini": ini.replace(year=ano - 1), "fim": fim.replace(year=fim.year - 1)}
).fillna(0)
ant = {c: float(anterior[c].sum()) if not anterior.empty else None for c in ("receitas", "despesas")}
ant["resultado"] = None if ant["receitas"] is None else ant["receitas"] - ant["despesas"]

NOTAS = """
- **Receitas**: soma dos lançamentos nas contas do grupo 3, com o sinal invertido (crédito vira positivo).
- **Despesas**: soma dos lançamentos nas contas do grupo 4 (débito positivo).
- **Resultado**: receitas menos despesas. Negativo quando as despesas são maiores.
- **Comparação**: mesmo período do ano anterior, com os mesmos filtros.
- Os valores vêm dos lançamentos copiados do sistema contábil; lançamentos feitos hoje aparecem amanhã.
"""
comp = f"vs {ano - 1}"
tot = {c: float(mensal[c].sum()) for c in ("receitas", "despesas", "resultado")}
ui.cartoes(
    [
        {
            "rotulo": f"Resultado · {periodo}",
            "valor": tot["resultado"],
            "tipo": "moeda",
            "heroi": True,
            "delta": ui.variacao(tot["resultado"], ant["resultado"]),
            "comparacao": comp,
            "spark": mensal["resultado"].cumsum().tolist(),
            "ajuda": "Receitas menos despesas no período. A linha mostra o resultado acumulado mês a mês.",
        },
        {
            "rotulo": "Receitas",
            "valor": tot["receitas"],
            "tipo": "moeda",
            "delta": ui.variacao(tot["receitas"], ant["receitas"]),
            "comparacao": comp,
            "spark": mensal["receitas"].tolist(),
            "ajuda": "Contas do grupo 3, com o sinal invertido.",
        },
        {
            "rotulo": "Despesas",
            "valor": tot["despesas"],
            "tipo": "moeda",
            "delta": ui.variacao(tot["despesas"], ant["despesas"]),
            "sentido": -1,
            "comparacao": comp,
            "spark": mensal["despesas"].tolist(),
            "ajuda": "Contas do grupo 4.",
        },
        {
            "rotulo": "Margem",
            "valor": tot["resultado"] / tot["receitas"] * 100 if tot["receitas"] else None,
            "tipo": "pct",
            "nota": f"{ui.numero(mensal['lancamentos'].sum(), 0)} lançamentos",
            "ajuda": "Resultado ÷ receitas × 100.",
        },
    ]
)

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
        go.Scatter(
            name="Resultado",
            x=rot,
            y=mensal["resultado"].astype(float),
            mode="lines+markers",
            line=dict(color=ui.DESTAQUE, width=2.5),
            marker=dict(size=6),
            hovertemplate="%{x}: R$ %{y:,.2f}<extra>Resultado</extra>",
        ),
    ]
)
st.plotly_chart(ui.estilo_grafico(fig, 320), width="stretch", config={"displayModeBar": False})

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
with st.expander("Tabela mensal"):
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
ui.secao("Despesas por departamento")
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
g, t = st.columns([2, 3])
with g:
    maiores = por_dep.nlargest(8, "despesas").iloc[::-1]
    fig_dep = go.Figure(
        go.Bar(
            x=maiores["despesas"].astype(float),
            y=maiores["departamento"].fillna(maiores["codigo"]).str.slice(0, 28),
            orientation="h",
            marker_color=ui.TINTA,
            hovertemplate="%{y}: R$ %{x:,.2f}<extra></extra>",
        )
    )
    fig_dep = ui.estilo_grafico(fig_dep, 34 * max(len(maiores), 3) + 40)
    fig_dep.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10))
    fig_dep.update_xaxes(showgrid=True, gridcolor="#EDF1F5", tickformat=",.0f")
    fig_dep.update_yaxes(showgrid=False)
    st.plotly_chart(fig_dep, width="stretch", config={"displayModeBar": False})
with t:
    ui.tabela(por_dep, ["receitas", "despesas", "resultado"], altura=34 * max(min(len(por_dep), 8), 3) + 60)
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
