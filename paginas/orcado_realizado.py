"""Orçado x realizado.

O orçamento e o saldo contábil usam sinais diferentes (no sistema de origem, o orçamento guarda receitas
positivas e despesas negativas; no saldo, débito é positivo e crédito é negativo). Para comparar,
cada grupo de contas é colocado em valor "natural": receitas e despesas aparecem positivas, e
contas redutoras (ex.: descontos e bolsas) aparecem negativas.
"""

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import db, exportar, filtros, ui

ui.cabecalho(
    "Orçado x realizado", "Orçamento comparado ao realizado nas contas com orçamento, acumulado até o mês escolhido."
)

with st.container(border=True):
    c1, c2, c3, c4 = st.columns([4, 1, 1.3, 1.3])
    with c1:
        entidade = ui.filtro_entidade()
    anos = db.anos(entidade)
    if not anos:
        st.info("Não há dados para esta entidade.")
        st.stop()
    with c2:
        ano = st.selectbox("Exercício", anos)
    with c3:
        ate_mes = st.selectbox(
            "Acumulado até",
            range(1, 13),
            index=db.ultimo_mes(entidade, ano) - 1,
            format_func=lambda m: ui.MESES_LONGOS[m - 1],
        )
    with c4:
        base = st.selectbox(
            "Realizado pelo saldo",
            ["Ajustado", "Legal"],
            help="Ajustado inclui lotes de ajuste (AJ); Legal não inclui.",
        )
    c5, c6 = st.columns([2, 4])
    with c5:
        visao = st.selectbox("Mostrar", ["Receitas e despesas", "Só receitas", "Só despesas"])
    with c6:
        situacao = st.multiselect(
            "Situação", ["Acima do orçado", "Dentro do orçado", "Sem orçamento"], placeholder="Todas as situações"
        )
    with st.expander("Mais filtros: conta, departamento, fundo e restrição"):
        t1, t2, t3 = st.tabs(["Conta", "Departamento", "Fundo e restrição"])
        with t1:
            fc = filtros.contas("orc", mostrar_grupo=False)
        with t2:
            fd = filtros.departamentos("orc", entidade)
        with t3:
            ff = filtros.fundo_restricao("orc", subconta=False)
    flt = fc + fd + ff

grupos = {"Receitas e despesas": ["3", "4"], "Só receitas": ["3"], "Só despesas": ["4"]}[visao]
col_real = "saldomensalajustado" if base == "Ajustado" else "saldomensallegal"
params = {"e": entidade, "a": ano, "m": ate_mes, "grupos": grupos, **flt.params}

df = db.consultar(
    f"""
    WITH orc AS (
        SELECT f.contabusinesskey, f.contacod, f.mes, SUM(f.valor) AS orcado
        FROM contabil.fatoorcamento f
        WHERE f.entidadecod = :e AND f.ano = :a AND f.mes <= :m
          AND LEFT(f.contacod, 1) = ANY(:grupos) {flt.sql}
        GROUP BY 1, 2, 3
    ),
    real AS (
        SELECT f.contabusinesskey, f.contacod, f.mes, SUM(f.{col_real}) AS realizado
        FROM contabil.fatosaldo f
        WHERE f.entidadecod = :e AND f.ano = :a AND f.mes <= :m
          AND LEFT(f.contacod, 1) = ANY(:grupos) {flt.sql}
        GROUP BY 1, 2, 3
    )
    SELECT COALESCE(o.contabusinesskey, r.contabusinesskey) AS chave,
           COALESCE(o.contacod, r.contacod) AS conta,
           COALESCE(o.mes, r.mes) AS mes,
           COALESCE(o.orcado, 0) AS orcado,
           COALESCE(r.realizado, 0) AS realizado
    FROM orc o
    FULL OUTER JOIN real r ON r.contabusinesskey = o.contabusinesskey AND r.mes = o.mes
""",
    params,
)

if df.empty:
    st.info("Não há orçamento nem movimento para os filtros escolhidos.")
    st.stop()

# --- Alinhamento de sinais por grupo (receitas / despesas) ---------------------
df["grupo"] = df["conta"].str[0].map({"3": "Receita", "4": "Despesa"})
for _grupo, sub in df.groupby("grupo"):
    s_orc = np.sign(sub["orcado"].sum()) or 1.0
    s_real = np.sign(sub["realizado"].sum()) or s_orc
    df.loc[sub.index, "orcado"] = sub["orcado"] * s_orc
    df.loc[sub.index, "realizado"] = sub["realizado"] * s_real


# --- Totais ------------------------------------------------------------------------
def indicadores(g):
    sub = df[df["grupo"] == g]
    o, r = sub["orcado"].sum(), sub["realizado"].sum()
    return o, r, (r / o * 100 if o else None)


itens = []
for g, nome in (("Receita", "Receitas"), ("Despesa", "Despesas")):
    if g in df["grupo"].values:
        o, r, e = indicadores(g)
        itens += [
            (f"{nome} orçadas", o, "moeda"),
            (f"{nome} realizadas", r, "moeda"),
            (f"Execução {nome.lower()}", e, "pct", None, "Realizado ÷ orçado × 100."),
        ]
NOTAS = """
- **Orçado**: soma do orçamento das contas de receita e despesa, de janeiro até o mês escolhido.
- **Realizado**: soma dos lançamentos das mesmas contas no mesmo período (saldo legal ou gerencial).
- **Execução** = realizado ÷ orçado × 100. Acima de 100% nas despesas indica gasto maior que o previsto.
- **Diferença** = realizado − orçado.
- Valores em sentido natural: receitas e despesas positivas; contas redutoras (descontos, bolsas) negativas.
"""
filtros.mostrar_resumo(flt)
if len(itens) == 6:
    ui.totais(itens[:3])
    ui.totais(itens[3:])
else:
    ui.totais(itens)
ui.como_calculado(NOTAS)

# --- Evolução mensal -----------------------------------------------------------------
ui.secao("Evolução mensal")
mensal = df.groupby(["mes", "grupo"], as_index=False)[["orcado", "realizado"]].sum()
fig = go.Figure()
cores = {"Receita": (ui.CINZA_SERIE, ui.AZUL), "Despesa": ("#C9D2E0", ui.MARINHO)}
for g in ("Receita", "Despesa"):
    m = mensal[mensal["grupo"] == g].sort_values("mes")
    if m.empty:
        continue
    rot = [ui.MESES[int(x) - 1] for x in m["mes"]]
    fig.add_bar(name=f"{g} orçada", x=rot, y=m["orcado"].astype(float), marker_color=cores[g][0])
    fig.add_bar(name=f"{g} realizada", x=rot, y=m["realizado"].astype(float), marker_color=cores[g][1])
st.plotly_chart(ui.estilo_grafico(fig, 300), width="stretch", config={"displayModeBar": False})

# --- Por conta -------------------------------------------------------------------------
contas = db.contas()[["contabusinesskey", "contanome_br"]]
tab = (
    df.groupby(["chave", "conta", "grupo"], as_index=False)[["orcado", "realizado"]]
    .sum()
    .merge(contas, left_on="chave", right_on="contabusinesskey", how="left")
)
tab["diferenca"] = tab["realizado"] - tab["orcado"]
tab["execucao"] = np.where(tab["orcado"] != 0, tab["realizado"] / tab["orcado"].where(tab["orcado"] != 0) * 100, np.nan)


def classificar(r):
    if r["orcado"] == 0:
        return "Sem orçamento"
    if r["grupo"] == "Despesa":
        return "Acima do orçado" if r["realizado"] > r["orcado"] else "Dentro do orçado"
    return "Acima do orçado" if r["realizado"] > r["orcado"] else "Dentro do orçado"


tab["situacao"] = tab.apply(classificar, axis=1)
if situacao:
    tab = tab[tab["situacao"].isin(situacao)]
tab = tab.rename(columns={"contanome_br": "nome"})[
    ["conta", "nome", "grupo", "orcado", "realizado", "diferenca", "execucao", "situacao"]
].sort_values(["grupo", "conta"], ascending=[False, True])

ui.secao("Por conta")
ui.tabela(tab, ["orcado", "realizado", "diferenca"], percentuais=["execucao"])
st.caption(
    "Valores em sentido natural: receitas e despesas positivas; contas redutoras (descontos, bolsas) "
    'aparecem negativas. Para despesas, "Acima do orçado" indica gasto maior que o previsto.'
)
resumo = (
    [
        f"Entidade {entidade}",
        f"Acumulado até {ui.MESES_LONGOS[ate_mes - 1]}/{ano}",
        f"Realizado pelo saldo {base.lower()}",
        visao,
    ]
    + ([f"Situação: {', '.join(situacao)}"] if situacao else [])
    + flt.resumo
)
exportar.botoes(
    tab,
    f"Orçado x realizado – {entidade} – até {ui.MESES_LONGOS[ate_mes - 1]}/{ano}",
    f"orcado_realizado_{entidade}_{ano}_ate_{ate_mes:02d}",
    resumo,
    ["orcado", "realizado", "diferenca"],
    ["execucao"],
    notas=NOTAS,
)
