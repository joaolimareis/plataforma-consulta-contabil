"""Educação básica: matrículas por ano letivo, comparadas com a meta e a meta de fé."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import config, db, educacao, exportar, ui

E = config.EDUCACAO_DESTINO
ATIVOS, SAIDAS, RESERVA = list(educacao.ATIVOS), list(educacao.SAIDAS), educacao.RESERVA

ui.cabecalho("Matrículas e metas")

if not bool(db.consultar("SELECT to_regclass(:t) IS NOT NULL AS ok", {"t": f"{E}.fato_matricula"})["ok"].iloc[0]):
    st.info("Os dados da educação básica ainda não foram copiados. Eles chegam na próxima sincronização.")
    st.stop()

escolas = db.consultar(f"""
    SELECT e.id, e.cod, e.nome FROM {E}.dim_escola e
    WHERE e.id IN (SELECT DISTINCT escola_id FROM {E}.fato_matricula)
    ORDER BY e.cod
""")
if escolas.empty:
    st.info("Nenhuma matrícula encontrada para as escolas das entidades permitidas.")
    st.stop()

with st.container(border=True):
    c1, c2, c3, c4 = st.columns([2, 1.4, 2, 1.4])
    with c1:
        opcoes = ["Todas"] + escolas["id"].tolist() if len(escolas) > 1 else escolas["id"].tolist()
        nomes = dict(zip(escolas["id"], escolas["cod"] + " – " + escolas["nome"], strict=False))
        escolha = st.selectbox("Escola", opcoes, format_func=lambda i: nomes.get(i, "Todas as escolas"))
    ids = escolas["id"].tolist() if escolha == "Todas" else [escolha]

    periodos = db.consultar(
        f"""
        SELECT p.id, TRIM(p.nome) AS nome, EXTRACT(YEAR FROM p.data_inicio)::int AS ano,
               COALESCE(NULLIF(p.matricula_meta, 0), m.meta) AS meta,
               COALESCE(NULLIF(p.matricula_meta_de_fe, 0), m.meta_de_fe) AS meta_de_fe
        FROM {E}.dim_periodo_letivo p
        LEFT JOIN (SELECT periodo_letivo_id, SUM(meta) AS meta, SUM(meta_de_fe) AS meta_de_fe
                   FROM {E}.fato_meta_matricula WHERE escola_id = ANY(:esc) GROUP BY 1) m
               ON m.periodo_letivo_id = p.id
        WHERE p.id IN (SELECT DISTINCT periodo_letivo_id FROM {E}.fato_matricula WHERE escola_id = ANY(:esc))
        ORDER BY p.data_inicio DESC
        """,
        {"esc": ids},
    )
    with c2:
        periodo = st.selectbox(
            "Ano letivo",
            periodos["id"].tolist(),
            format_func=dict(zip(periodos["id"], periodos["nome"], strict=False)).get,
        )
    turmas = db.consultar(
        f"""
        SELECT DISTINCT t.serie_cod, t.serie_nome, t.turno
        FROM {E}.fato_matricula f JOIN {E}.dim_turma t ON t.id = f.turma_id
        WHERE f.escola_id = ANY(:esc) AND f.periodo_letivo_id = :p
        """,
        {"esc": ids, "p": periodo},
    )
    series = (
        turmas.drop_duplicates("serie_nome")
        .assign(ordem=lambda d: pd.to_numeric(d["serie_cod"], errors="coerce"))
        .sort_values(["ordem", "serie_nome"])["serie_nome"]
        .dropna()
        .tolist()
    )
    with c3:
        f_series = st.multiselect("Série", series, placeholder="Todas")
    with c4:
        f_turnos = st.multiselect("Turno", sorted(turmas["turno"].dropna().unique()), placeholder="Todos")

per = periodos.set_index("id").loc[periodo]
filtrado = bool(f_series or f_turnos)
cond_turma = ""
params = {"esc": ids, "ativos": ATIVOS, "saidas": SAIDAS, "reserva": RESERVA}
if filtrado:
    cond_turma = f" AND f.turma_id IN (SELECT id FROM {E}.dim_turma WHERE TRUE"
    if f_series:
        cond_turma += " AND serie_nome = ANY(:series)"
        params["series"] = f_series
    if f_turnos:
        cond_turma += " AND turno = ANY(:turnos)"
        params["turnos"] = f_turnos
    cond_turma += ")"

# Resumo de todos os anos letivos (para a tabela ano a ano) – uma consulta só
por_ano = db.consultar(
    f"""
    SELECT f.periodo_letivo_id AS id,
           COUNT(DISTINCT f.aluno_id) FILTER (WHERE f.matricula_periodo_status = ANY(:ativos)) AS matriculados,
           COUNT(DISTINCT f.aluno_id) FILTER (WHERE f.matricula_periodo_status = :reserva) AS reservas,
           COUNT(DISTINCT f.aluno_id) FILTER (WHERE f.matricula_periodo_status = ANY(:saidas)) AS saidas
    FROM {E}.fato_matricula f
    WHERE f.escola_id = ANY(:esc) {cond_turma}
    GROUP BY 1
    """,
    params,
)
anos = periodos.merge(por_ano, on="id", how="left").fillna({"matriculados": 0, "reservas": 0, "saidas": 0})
for c in ("matriculados", "reservas", "saidas", "meta", "meta_de_fe"):
    anos[c] = pd.to_numeric(anos[c], errors="coerce").round().astype("Int64")
anos["pct_meta"] = (anos["matriculados"] / anos["meta"].where(anos["meta"] > 0) * 100).round(1)
atual = anos.set_index("id").loc[periodo]

matr, meta, meta_fe = int(atual["matriculados"]), atual["meta"], atual["meta_de_fe"]
tem_meta = not filtrado and pd.notna(meta) and meta > 0
NOTAS = """
- **Matriculados**: alunos diferentes com situação Matriculado ou Finalizado no ano letivo (cada aluno conta uma vez).
- **Meta** e **meta de fé**: cadastradas no sistema escolar para o ano letivo da escola.
- **Da meta** = matriculados ÷ meta × 100. **Faltam para a meta** = meta − matriculados.
- **Reservas de vaga**: alunos com reserva ainda não convertida em matrícula.
- **Saídas no ano**: transferências, cancelamentos e desistências registrados no ano letivo.
- Nenhum dado pessoal de aluno é copiado: só contagens.
"""
ordem = anos.sort_values("ano").reset_index(drop=True)
pos = ordem.index[ordem["id"] == periodo][0]
anterior = ordem.iloc[pos - 1] if pos > 0 else None
itens = [
    {
        "rotulo": f"Matriculados · {per['nome']}",
        "valor": matr,
        "tipo": "inteiro",
        "heroi": True,
        "delta": ui.variacao(matr, anterior["matriculados"]) if anterior is not None else None,
        "comparacao": f"vs {anterior['nome']}" if anterior is not None else "",
        "spark": ordem["matriculados"].iloc[: pos + 1].astype(float).tolist(),
        "progresso": matr / float(meta) if tem_meta else None,
        "ajuda": "Alunos diferentes com situação Matriculado ou Finalizado. A barra mostra o caminho até a meta.",
    }
]
if tem_meta:
    itens += [
        {
            "rotulo": "Meta",
            "valor": meta,
            "tipo": "inteiro",
            "nota": f"Meta de fé: {ui.numero(meta_fe, 0)}" if pd.notna(meta_fe) else None,
        },
        {"rotulo": "Da meta", "valor": atual["pct_meta"], "tipo": "pct", "ajuda": "Matriculados ÷ meta × 100."},
        {"rotulo": "Faltam para a meta", "valor": max(int(meta) - matr, 0), "tipo": "inteiro"},
    ]
itens += [
    {"rotulo": "Reservas de vaga", "valor": atual["reservas"], "tipo": "inteiro"},
    {"rotulo": "Saídas no ano", "valor": atual["saidas"], "tipo": "inteiro"},
]
ui.cartoes(itens)

# --- Progresso até a meta ------------------------------------------------------------
if tem_meta:
    ui.secao(f"{per['nome']}: {ui.numero(atual['pct_meta'], 1)}% da meta")
    fe = 0.0 if pd.isna(meta_fe) else float(meta_fe)
    topo = max(fe, float(meta), matr + float(atual["reservas"])) * 1.2
    fig = go.Figure()
    fig.add_bar(
        y=[""],
        x=[matr],
        orientation="h",
        name="Matriculados",
        marker_color=ui.AZUL,
        hovertemplate="Matriculados: %{x}<extra></extra>",
    )
    fig.add_bar(
        y=[""],
        x=[atual["reservas"]],
        orientation="h",
        name="Reservas de vaga",
        marker_color=ui.CINZA_SERIE,
        hovertemplate="Reservas de vaga: %{x}<extra></extra>",
    )
    for valor, nome, cor, lado in (
        (meta, "Meta", ui.AZUL_ESCURO, "top left"),
        (meta_fe, "Meta de fé", ui.DESTAQUE, "top right"),
    ):
        if pd.notna(valor) and valor:
            fig.add_vline(
                x=float(valor),
                line_width=2,
                line_color=cor,
                annotation_text=f"{nome}: {int(valor)}",
                annotation_position=lado,
            )
    fig.update_layout(barmode="stack", xaxis_range=[0, topo], showlegend=True)
    fig.update_layout(legend_traceorder="normal")
    st.plotly_chart(ui.estilo_grafico(fig, 170), width="stretch", config={"displayModeBar": False})

# --- Ano a ano ---------------------------------------------------------------------
ui.secao("Ano a ano")
tab_anos = anos[["nome", "matriculados", "meta", "pct_meta", "meta_de_fe", "reservas", "saidas"]].rename(
    columns={"nome": "ano_letivo", "pct_meta": "da_meta_%", "saidas": "saidas_no_ano"}
)
if filtrado:
    tab_anos = tab_anos.drop(columns=["meta", "da_meta_%", "meta_de_fe"])
ui.tabela(tab_anos, percentuais=["da_meta_%"] if not filtrado else ())
filtros_txt = (
    [f"Escola: {nomes.get(escolha, 'todas')}"]
    + ([f"Séries: {', '.join(f_series)}"] if f_series else [])
    + ([f"Turnos: {', '.join(f_turnos)}"] if f_turnos else [])
)
exportar.botoes(
    tab_anos,
    "Matrículas por ano letivo",
    "matriculas_por_ano",
    filtros_txt,
    percentuais=["da_meta_%"] if not filtrado else (),
    chave="mat_anos",
    notas=NOTAS,
    inteiros=["matriculados", "meta", "meta_de_fe", "reservas", "saidas"],
)

# --- Por série ---------------------------------------------------------------------
ui.secao(f"Por série – {per['nome']}")
por_serie = db.consultar(
    f"""
    WITH m AS (
        SELECT f.turma_id, f.aluno_id, f.matricula_periodo_status AS st
        FROM {E}.fato_matricula f
        WHERE f.escola_id = ANY(:esc) AND f.periodo_letivo_id = :p {cond_turma}
    )
    SELECT t.serie_nome AS serie, MIN(t.serie_cod) AS ordem,
           COUNT(DISTINCT m.aluno_id) FILTER (WHERE m.st = ANY(:ativos)) AS matriculados,
           COUNT(DISTINCT m.aluno_id) FILTER (WHERE m.st = :reserva) AS reservas,
           COUNT(DISTINCT m.aluno_id) FILTER (WHERE m.st = ANY(:saidas)) AS saidas,
           COUNT(DISTINCT t.id) AS turmas,
           (SELECT SUM(capacidade) FROM {E}.dim_turma t2
             WHERE t2.serie_nome = t.serie_nome AND t2.id IN (SELECT turma_id FROM m)) AS vagas
    FROM m JOIN {E}.dim_turma t ON t.id = m.turma_id
    GROUP BY t.serie_nome
    """,
    {**params, "p": periodo},
)
if por_serie.empty:
    st.info("Nenhuma matrícula para os filtros escolhidos.")
else:
    por_serie = por_serie.assign(o=pd.to_numeric(por_serie["ordem"], errors="coerce")).sort_values(["o", "serie"])
    for c in ("matriculados", "reservas", "saidas", "turmas", "vagas"):
        por_serie[c] = pd.to_numeric(por_serie[c], errors="coerce").round().astype("Int64")
    por_serie["ocupacao_%"] = (
        por_serie["matriculados"] / por_serie["vagas"].where(por_serie["vagas"] > 0) * 100
    ).round(1)
    tab_serie = por_serie[["serie", "turmas", "vagas", "matriculados", "ocupacao_%", "reservas", "saidas"]]
    ui.tabela(tab_serie, percentuais=["ocupacao_%"])
    exportar.botoes(
        tab_serie,
        f"Matrículas por série – {per['nome']}",
        "matriculas_por_serie",
        filtros_txt,
        percentuais=["ocupacao_%"],
        chave="mat_serie",
    )

# --- Situação e motivos de saída ---------------------------------------------------------
c1, c2 = st.columns(2)
with c1:
    ui.secao("Situação das matrículas")
    sit = db.consultar(
        f"""
        SELECT f.matricula_periodo_status AS situacao, COUNT(DISTINCT f.aluno_id) AS alunos
        FROM {E}.fato_matricula f
        WHERE f.escola_id = ANY(:esc) AND f.periodo_letivo_id = :p {cond_turma}
        GROUP BY 1 ORDER BY 2 DESC
        """,
        {**params, "p": periodo},
    )
    ui.tabela(sit)
with c2:
    ui.secao("Motivos de saída")
    motivos = db.consultar(
        f"""
        SELECT COALESCE(NULLIF(TRIM(v.motivo), ''), 'Não informado') AS motivo, COUNT(DISTINCT v.aluno_id) AS alunos
        FROM {E}.fato_evasao v
        WHERE v.escola_id = ANY(:esc) AND v.periodo_letivo_id = :p
        GROUP BY 1 ORDER BY 2 DESC
        """,
        {"esc": ids, "p": periodo},
    )
    if motivos.empty:
        st.caption("Nenhuma saída registrada neste ano letivo.")
    else:
        ui.tabela(motivos)
