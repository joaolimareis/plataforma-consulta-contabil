"""Explorador genérico: funciona com QUALQUER tabela copiada para o servidor.

Tabelas novas (ex.: quando o DRACMA for incluído no job) aparecem aqui
automaticamente, sem precisar programar nada.
"""

import streamlit as st

from core import config, db, exportar, ui

LIMITE = 10_000
SCHEMAS_VISIVEIS = ("contabil", "dracma")

ui.cabecalho(
    "Consulta livre de tabelas", "Escolha uma tabela, as colunas e os filtros. Exibe até 10 mil linhas por consulta."
)

# Lista de tabelas e colunas direto do catálogo do PostgreSQL
catalogo = db.consultar(
    """
    SELECT table_schema AS schema, table_name AS tabela, column_name AS coluna,
           data_type AS tipo, ordinal_position AS ordem
    FROM information_schema.columns
    WHERE table_schema = ANY(:schemas)
    ORDER BY table_schema, table_name, ordinal_position
""",
    {"schemas": list(SCHEMAS_VISIVEIS)},
)

if catalogo.empty:
    st.info(f"Nenhuma tabela disponível. Os dados ainda não foram sincronizados com o {config.SISTEMA_ORIGEM}.")
    st.stop()

dic = db.dicionario()
descr = {(r.tabela, r.coluna): r.descricao for r in dic.itertuples() if r.descricao}

tabelas = catalogo[["schema", "tabela"]].drop_duplicates()
opcoes = [f"{s}.{t}" for s, t in tabelas.itertuples(index=False)]
escolha = st.selectbox(
    "Tabela", opcoes, index=opcoes.index("contabil.dimconta") if "contabil.dimconta" in opcoes else 0
)
schema, tabela = escolha.split(".")
cols = catalogo[(catalogo["schema"] == schema) & (catalogo["tabela"] == tabela)]
nomes_col = cols["coluna"].tolist()
tipos = dict(zip(cols["coluna"], cols["tipo"], strict=False))


def rotulo(c):
    d = descr.get((tabela, c))
    return f"{c} — {d}" if d else c


selecionadas = st.multiselect(
    "Colunas",
    nomes_col,
    default=nomes_col[:12],
    help="Passe o mouse no cabeçalho da tabela para ver o significado da coluna.",
)

# --- Filtros dinâmicos -----------------------------------------------------------
ui.secao("Filtros")
qtd = st.number_input("Quantidade de filtros", 0, 6, 0, key=f"qtd_{escolha}")
condicoes, params, descr_filtros = [], {}, []
for i in range(int(qtd)):
    a, b, c = st.columns([2, 1, 2])
    col = a.selectbox("Coluna", nomes_col, key=f"fc_{escolha}_{i}", format_func=rotulo)
    numerico = tipos[col] in ("numeric", "bigint", "integer", "double precision", "real", "smallint")
    data = "timestamp" in tipos[col] or tipos[col] == "date"
    ops = ["=", "≠", ">", ">=", "<", "<="] if (numerico or data) else ["contém", "=", "≠", "começa com"]
    op = b.selectbox("Condição", ops, key=f"fo_{escolha}_{i}")
    val = c.text_input("Valor", key=f"fv_{escolha}_{i}", placeholder="AAAA-MM-DD" if data else "")
    if not val:
        continue
    p = f"p{i}"
    descr_filtros.append(f"{col} {op} {val}")
    ident = f'"{col}"'  # nome validado: veio do catálogo, não do usuário
    if op == "contém":
        condicoes.append(f"CAST({ident} AS text) ILIKE :{p}")
        params[p] = f"%{val}%"
    elif op == "começa com":
        condicoes.append(f"CAST({ident} AS text) ILIKE :{p}")
        params[p] = f"{val}%"
    else:
        sql_op = {"≠": "<>"}.get(op, op)
        if numerico:
            condicoes.append(f"{ident} {sql_op} CAST(:{p} AS numeric)")
        elif data:
            condicoes.append(f"{ident} {sql_op} CAST(:{p} AS timestamp)")
        else:
            condicoes.append(f"CAST({ident} AS text) {sql_op} :{p}")
        params[p] = val.replace(",", ".") if numerico else val

if not selecionadas:
    st.info("Selecione ao menos uma coluna para exibir.")
    st.stop()

# Só as entidades permitidas (em tabelas que têm a coluna de entidade)
if "entidadecod" in nomes_col:
    condicoes.append('"entidadecod" = ANY(:ents_permitidas)')
    params["ents_permitidas"] = db.ENTIDADES_PERMITIDAS

colunas_sql = ", ".join(f'"{c}"' for c in selecionadas)
where = ("WHERE " + " AND ".join(condicoes)) if condicoes else ""
params["lim"] = LIMITE
df = db.consultar(f'SELECT {colunas_sql} FROM "{schema}"."{tabela}" {where} LIMIT :lim', params)

st.caption(
    f"{len(df):,} linhas".replace(",", ".") + (" (limite atingido; refine os filtros)" if len(df) >= LIMITE else "")
)
st.dataframe(
    df,
    hide_index=True,
    width="stretch",
    height=520,
    column_config={c: st.column_config.Column(help=descr.get((tabela, c))) for c in selecionadas},
)
numericas = [c for c in df.columns if tipos.get(c) in ("numeric", "double precision", "real")]
resumo_exp = [f"Tabela {schema}.{tabela}"] + descr_filtros
exportar.botoes(df, f"Consulta – {tabela}", f"consulta_{tabela}", resumo_exp, numericas)
