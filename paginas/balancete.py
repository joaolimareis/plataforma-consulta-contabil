import streamlit as st

from core import db, exportar, filtros, ui

ui.cabecalho("Balancete", "Saldo anterior, débitos, créditos e saldo atual por conta no mês de referência.")

with st.container(border=True):
    c1, c2, c3, c4 = st.columns([4, 1, 1.3, 1.3])
    with c1:
        entidade = ui.filtro_entidade()
    anos = db.anos(entidade)
    if not anos:
        st.info("Não há saldos para esta entidade.")
        st.stop()
    with c2:
        ano = st.selectbox("Exercício", anos)
    with c3:
        mes = st.selectbox(
            "Mês de referência",
            range(1, 13),
            index=db.ultimo_mes(entidade, ano) - 1,
            format_func=lambda m: ui.MESES_LONGOS[m - 1],
        )
    with c4:
        base = st.selectbox(
            "Tipo de saldo",
            ["Legal", "Ajustado"],
            help="Legal: não inclui lotes de ajuste (AJ). Ajustado: inclui lotes AJ.",
        )
    c5, c6, c7 = st.columns([2, 2, 2])
    with c5:
        natureza = st.selectbox("Natureza da conta", ["Todas", "Devedoras (D)", "Credoras (C)"])
    with c6:
        agrupar = st.selectbox("Agrupar por", ["Conta", "Conta e departamento", "Conta e fundo"])
    with c7:
        st.write("")
        ocultar_zeradas = st.checkbox("Ocultar contas sem saldo", value=True)
    with st.expander("Mais filtros: conta, departamento, fundo, restrição e subconta"):
        t1, t2, t3 = st.tabs(["Conta", "Departamento", "Fundo, restrição e subconta"])
        with t1:
            fc = filtros.contas("bal")
        with t2:
            fd = filtros.departamentos("bal", entidade)
        with t3:
            ff = filtros.fundo_restricao("bal")
    flt = fc + fd + ff

if base == "Legal":
    colunas = """
        SUM(f.saldoanteriorlegal)  AS saldo_anterior,
        SUM(f.debitomensallegal)   AS debitos,
        SUM(f.creditomensallegal)  AS creditos,
        SUM(f.saldoacumuladolegal) AS saldo_acumulado"""
else:
    colunas = """
        SUM(f.saldoacumuladoajustado - f.saldomensalajustado) AS saldo_anterior,
        SUM(f.debitomensalajustado)   AS debitos,
        SUM(f.creditomensalajustado)  AS creditos,
        SUM(f.saldoacumuladoajustado) AS saldo_acumulado"""

extra_sel, extra_join, extra_grp = "", "", ""
if agrupar == "Conta e departamento":
    extra_sel = ", f.departamentocod AS departamento, d.departamentonome_br AS departamento_nome"
    extra_join = "LEFT JOIN contabil.dimdepartamento d ON d.departamentobusinesskey = f.departamentobusinesskey"
    extra_grp = ", 4, 5"
elif agrupar == "Conta e fundo":
    extra_sel = ", f.fundocod AS fundo, fu.fundonome_br AS fundo_nome"
    extra_join = "LEFT JOIN contabil.dimfundo fu ON fu.fundocod = f.fundocod"
    extra_grp = ", 4, 5"
sql_nat = {"Devedoras (D)": " AND c.contanatureza = 'D'", "Credoras (C)": " AND c.contanatureza = 'C'"}.get(
    natureza, ""
)

df = db.consultar(
    f"""
    SELECT f.contacod AS conta, c.contanome_br AS nome, c.contanatureza AS natureza {extra_sel},
           {colunas}
    FROM contabil.fatosaldo f
    LEFT JOIN contabil.dimconta c ON c.contabusinesskey = f.contabusinesskey
    {extra_join}
    WHERE f.entidadecod = :e AND f.ano = :a AND f.mes = :m {sql_nat} {flt.sql}
    GROUP BY 1, 2, 3 {extra_grp}
    ORDER BY 1 {extra_grp}
""",
    {"e": entidade, "a": ano, "m": mes, **flt.params},
)

valores = ["saldo_anterior", "debitos", "creditos", "saldo_acumulado"]
if ocultar_zeradas and not df.empty:
    df = df[(df[valores].fillna(0).abs() >= 0.005).any(axis=1)]

NOTAS = """
- **Saldo anterior**: soma de todos os lançamentos da conta até o fim do mês anterior ao de referência.
- **Débitos do mês** e **Créditos do mês**: lançamentos do mês de referência; créditos aparecem negativos.
- **Saldo atual** = saldo anterior + débitos + créditos.
- Saldo **legal** usa os lançamentos oficiais; o saldo **gerencial** inclui os ajustes gerenciais.
- Contas de natureza credora (receitas, passivo) ficam negativas: é a convenção do plano de contas.
"""
filtros.mostrar_resumo(flt)
ui.totais(
    [
        ("Saldo anterior", df["saldo_anterior"].sum(), "moeda"),
        ("Débitos do mês", df["debitos"].sum(), "moeda"),
        ("Créditos do mês", df["creditos"].sum(), "moeda"),
        ("Saldo atual", df["saldo_acumulado"].sum(), "moeda", None, "Saldo anterior + débitos + créditos."),
    ]
)
ui.como_calculado(NOTAS)

if df.empty:
    st.info("Nenhuma conta com saldo para os filtros escolhidos.")
    st.stop()

ui.tabela(df, valores)
st.caption(f"{len(df)} linhas em {ui.MESES_LONGOS[mes - 1].lower()} de {ano}, saldo {base.lower()}.")
resumo = (
    [
        f"Entidade {entidade}",
        f"{ui.MESES_LONGOS[mes - 1]}/{ano}",
        f"Saldo {base.lower()}",
        f"Agrupado por {agrupar.lower()}",
    ]
    + ([f"Natureza {natureza.lower()}"] if natureza != "Todas" else [])
    + flt.resumo
)
exportar.botoes(
    df,
    f"Balancete – {entidade} – {ui.MESES_LONGOS[mes - 1]}/{ano}",
    f"balancete_{entidade}_{ano}_{mes:02d}_{base.lower()}",
    resumo,
    valores,
    notas=NOTAS,
)
