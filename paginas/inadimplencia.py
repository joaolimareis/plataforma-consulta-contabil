"""Educação básica: valores a receber, recebidos e em aberto; recebimentos por mês e pontualidade."""

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import config, db, exportar, ui

E = config.EDUCACAO_DESTINO

ui.cabecalho("Inadimplência e recebimentos")

if not bool(
    db.consultar("SELECT to_regclass(:t) IS NOT NULL AS ok", {"t": f"{E}.fato_inadimplencia_financeira"})["ok"].iloc[0]
):
    st.info("Os dados da educação básica ainda não foram copiados. Eles chegam na próxima sincronização.")
    st.stop()

posicao = db.consultar(f"SELECT MAX(data) AS d FROM {E}.fato_inadimplencia_financeira")["d"].iloc[0]
if posicao is None or pd.isna(posicao):
    st.info("Ainda não há posição de inadimplência copiada.")
    st.stop()
posicao = pd.Timestamp(posicao).date()

escolas = db.consultar(f"""
    SELECT e.id, e.cod, e.nome FROM {E}.dim_escola e
    WHERE e.id IN (SELECT DISTINCT escola_id FROM {E}.fato_inadimplencia_financeira)
    ORDER BY e.cod
""")
tipos = db.consultar(f"""
    SELECT DISTINCT TRIM(t.nome) AS nome FROM {E}.dim_tipo_conta_a_receber t
    WHERE t.id IN (SELECT DISTINCT tipo_conta_a_receber_id FROM {E}.fato_inadimplencia_financeira)
    ORDER BY 1
""")["nome"].tolist()

with st.container(border=True):
    c1, c2, c3 = st.columns([2, 1, 3])
    with c1:
        opcoes = ["Todas"] + escolas["id"].tolist() if len(escolas) > 1 else escolas["id"].tolist()
        nomes = dict(zip(escolas["id"], escolas["cod"] + " – " + escolas["nome"], strict=False))
        escolha = st.selectbox("Escola", opcoes, format_func=lambda i: nomes.get(i, "Todas as escolas"))
    ids = escolas["id"].tolist() if escolha == "Todas" else [escolha]
    anos_disp = (
        db.consultar(
            f"""SELECT DISTINCT ano FROM {E}.fato_inadimplencia_financeira
            WHERE escola_id = ANY(:esc) AND data = :pos AND COALESCE(valor_a_receber, 0) > 0 ORDER BY 1 DESC""",
            {"esc": ids, "pos": posicao},
        )["ano"]
        .astype(int)
        .tolist()
    )
    if not anos_disp:
        st.info("Nenhum valor a receber para a escola escolhida.")
        st.stop()
    with c2:
        hoje = date.today().year
        ano = st.selectbox("Ano", anos_disp, index=anos_disp.index(hoje) if hoje in anos_disp else 0)
    with c3:
        f_tipos = st.multiselect("Tipo de conta", tipos, placeholder="Todos")

cond_tipo, params = "", {"esc": ids, "pos": posicao}
if f_tipos:
    cond_tipo = f" AND f.tipo_conta_a_receber_id IN (SELECT id FROM {E}.dim_tipo_conta_a_receber WHERE TRIM(nome) = ANY(:tipos))"
    params["tipos"] = f_tipos
filtros_txt = [f"Escola: {nomes.get(escolha, 'todas')}", f"Posição em {posicao:%d/%m/%Y}"] + (
    [f"Tipos de conta: {', '.join(f_tipos)}"] if f_tipos else []
)

base = db.consultar(
    f"""
    SELECT f.ano::int AS ano, COALESCE(TRIM(t.nome), 'Sem tipo') AS tipo_de_conta,
           SUM(COALESCE(f.valor_a_receber, 0)) AS a_receber,
           SUM(COALESCE(f.pagamento, 0)) AS recebido,
           SUM(COALESCE(f.saldo, 0)) AS em_aberto
    FROM {E}.fato_inadimplencia_financeira f
    LEFT JOIN {E}.dim_tipo_conta_a_receber t ON t.id = f.tipo_conta_a_receber_id
    WHERE f.escola_id = ANY(:esc) AND f.data = :pos {cond_tipo}
    GROUP BY 1, 2
    """,
    params,
)
for c in ("a_receber", "recebido", "em_aberto"):
    base[c] = base[c].astype(float)


def pct(aberto, total):
    return round(aberto / total * 100, 1) if total else None


doano = base[base["ano"] == ano]
tot = doano[["a_receber", "recebido", "em_aberto"]].sum()
NOTAS = """
- **A receber**: valor das parcelas com vencimento no ano, já com descontos, multa e juros.
- **Recebido**: valor pago dessas parcelas até a data da posição.
- **Em aberto** = a receber − recebido (só parcelas já vencidas).
- **Inadimplência** = em aberto ÷ a receber × 100.
- Nenhum dado pessoal de aluno ou responsável é copiado: só valores somados.
"""
por_ano = base.groupby("ano")[["a_receber", "em_aberto"]].sum()
por_ano = por_ano[por_ano["a_receber"] > 0]
taxas = (por_ano["em_aberto"] / por_ano["a_receber"] * 100).loc[lambda x: x.index <= ano]
taxa = pct(tot["em_aberto"], tot["a_receber"])
taxa_ant = taxas.get(ano - 1)
ui.cartoes(
    [
        {
            "rotulo": f"Inadimplência {ano} · posição {posicao:%d/%m/%Y}",
            "valor": taxa,
            "tipo": "pct",
            "heroi": True,
            "delta": None if taxa is None or taxa_ant is None else taxa - taxa_ant,
            "sentido": -1,
            "comparacao": f"vs {ano - 1}",
            "unidade_delta": " p.p.",
            "spark": taxas.tolist(),
            "ajuda": "Em aberto ÷ a receber × 100. A linha mostra a taxa de cada ano.",
        },
        {"rotulo": "A receber", "valor": tot["a_receber"], "tipo": "moeda", "ajuda": "Com descontos, multa e juros."},
        {
            "rotulo": "Recebido",
            "valor": tot["recebido"],
            "tipo": "moeda",
            "nota": f"{ui.numero(tot['recebido'] / tot['a_receber'] * 100, 1)}% do total" if tot["a_receber"] else None,
        },
        {"rotulo": "Em aberto", "valor": tot["em_aberto"], "tipo": "moeda", "ajuda": "A receber menos recebido."},
    ]
)

# --- Por ano -------------------------------------------------------------------
c1, c2 = st.columns([2, 3])
with c1:
    ui.secao("Inadimplência por ano")
    anual = base.groupby("ano", as_index=False)[["a_receber", "recebido", "em_aberto"]].sum()
    anual = anual[anual["a_receber"] > 0].sort_values("ano")
    anual["inadimplencia_%"] = (anual["em_aberto"] / anual["a_receber"] * 100).round(1)
    fig = go.Figure(
        go.Bar(
            x=anual["ano"].astype(str),
            y=anual["inadimplencia_%"],
            marker_color=[ui.AZUL if a == ano else ui.CINZA_SERIE for a in anual["ano"]],
            text=[f"{ui.numero(v, 1)}%" for v in anual["inadimplencia_%"]],
            textposition="outside",
            hovertemplate="%{x}: %{y:.1f}%<extra></extra>",
        )
    )
    fig = ui.estilo_grafico(fig, 300)
    fig.update_yaxes(tickformat=".1f", ticksuffix="%", rangemode="tozero")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
with c2:
    ui.secao(f"{ano} por tipo de conta")
    por_tipo = doano.drop(columns="ano").sort_values("a_receber", ascending=False)
    total = pd.DataFrame([{"tipo_de_conta": "Total", **tot.to_dict()}])
    por_tipo = pd.concat([por_tipo, total], ignore_index=True)
    por_tipo["inadimplencia_%"] = [
        pct(a, r) for a, r in zip(por_tipo["em_aberto"], por_tipo["a_receber"], strict=False)
    ]
    vals = ["a_receber", "recebido", "em_aberto"]
    ui.tabela(por_tipo, vals, percentuais=["inadimplencia_%"])

exportar.botoes(
    por_tipo,
    f"Inadimplência {ano} por tipo de conta",
    f"inadimplencia_{ano}",
    filtros_txt,
    vals,
    ["inadimplencia_%"],
    chave="inad_tipo",
    notas=NOTAS,
)

# --- Evolução (posições guardadas dia a dia) ----------------------------------------------
hist = (
    db.consultar(
        f"""
    SELECT f.data, SUM(COALESCE(f.saldo, 0)) AS em_aberto, SUM(COALESCE(f.valor_a_receber, 0)) AS a_receber
    FROM {E}.historico_inadimplencia f
    WHERE f.escola_id = ANY(:esc) AND f.ano = :ano {cond_tipo}
    GROUP BY 1 ORDER BY 1
    """,
        {**params, "ano": ano},
    )
    if bool(
        db.consultar("SELECT to_regclass(:t) IS NOT NULL AS ok", {"t": f"{E}.historico_inadimplencia"})["ok"].iloc[0]
    )
    else pd.DataFrame()
)
if len(hist) >= 2:
    ui.secao(f"Evolução do valor em aberto de {ano}")
    fig = go.Figure(
        go.Scatter(
            x=pd.to_datetime(hist["data"]),
            y=hist["em_aberto"].astype(float),
            mode="lines+markers",
            line_color=ui.AZUL,
            hovertemplate="%{x|%d/%m/%Y}: R$ %{y:,.2f}<extra></extra>",
        )
    )
    fig = ui.estilo_grafico(fig, 260)
    fig.update_xaxes(tickformat="%d/%m")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

# --- Recebimentos por mês ----------------------------------------------------------------
ui.secao(f"Recebimentos por mês – {ano}")
cond_tipo_p = cond_tipo.replace("f.tipo_conta", "p.tipo_conta")
receb = db.consultar(
    f"""
    SELECT EXTRACT(MONTH FROM p.pagamento_data)::int AS mes, COUNT(*) AS parcelas,
           SUM(COALESCE(p.pagamento_valor, 0)) AS valor_pago
    FROM {E}.fato_parcela p
    WHERE p.escola_id = ANY(:esc) AND p.pagamento_data IS NOT NULL
      AND EXTRACT(YEAR FROM p.pagamento_data) = :ano {cond_tipo_p}
    GROUP BY 1 ORDER BY 1
    """,
    {**params, "ano": ano},
)
if receb.empty:
    st.info(f"Nenhum pagamento registrado em {ano}.")
else:
    receb["valor_pago"] = receb["valor_pago"].astype(float)
    fig = go.Figure(
        go.Bar(
            x=[ui.MESES[m - 1] for m in receb["mes"]],
            y=receb["valor_pago"],
            marker_color=ui.AZUL,
            hovertemplate="%{x}: R$ %{y:,.2f}<extra></extra>",
        )
    )
    st.plotly_chart(ui.estilo_grafico(fig, 260), width="stretch", config={"displayModeBar": False})
    tab_receb = receb.assign(mes=receb["mes"].map(lambda m: ui.MESES_LONGOS[m - 1]))
    tab_receb["parcelas"] = tab_receb["parcelas"].astype("Int64")
    with st.expander("Ver tabela mensal"):
        ui.tabela(tab_receb, ["valor_pago"])
        exportar.botoes(
            tab_receb,
            f"Recebimentos por mês – {ano}",
            f"recebimentos_{ano}",
            filtros_txt,
            ["valor_pago"],
            chave="inad_receb",
        )

    # --- Pontualidade ---------------------------------------------------------------
    ui.secao(f"Pontualidade dos pagamentos de {ano}")
    pont = db.consultar(
        f"""
        SELECT CASE WHEN COALESCE(p.pagamento_dias_atraso, 0) <= 0 THEN 1
                    WHEN p.pagamento_dias_atraso <= 30 THEN 2
                    WHEN p.pagamento_dias_atraso <= 90 THEN 3 ELSE 4 END AS ordem,
               COUNT(*) AS parcelas, SUM(COALESCE(p.pagamento_valor, 0)) AS valor_pago
        FROM {E}.fato_parcela p
        WHERE p.escola_id = ANY(:esc) AND p.pagamento_data IS NOT NULL
          AND EXTRACT(YEAR FROM p.pagamento_data) = :ano {cond_tipo_p}
        GROUP BY 1 ORDER BY 1
        """,
        {**params, "ano": ano},
    )
    faixas = {1: "Em dia", 2: "1 a 30 dias de atraso", 3: "31 a 90 dias de atraso", 4: "Mais de 90 dias de atraso"}
    pont["faixa"] = pont["ordem"].map(faixas)
    pont["parcelas"] = pont["parcelas"].astype("Int64")
    pont["valor_pago"] = pont["valor_pago"].astype(float)
    pont["participacao_%"] = (pont["valor_pago"] / pont["valor_pago"].sum() * 100).round(1)
    tab_pont = pont[["faixa", "parcelas", "valor_pago", "participacao_%"]]
    ui.tabela(tab_pont, ["valor_pago"], percentuais=["participacao_%"])
    exportar.botoes(
        tab_pont,
        f"Pontualidade dos pagamentos – {ano}",
        f"pontualidade_{ano}",
        filtros_txt,
        ["valor_pago"],
        ["participacao_%"],
        chave="inad_pont",
    )
