"""Cria um banco de TESTE com dados fictícios, na mesma estrutura do modelo contábil.

Serve para testar a plataforma no seu computador antes do servidor real existir.
Uso:  python dados_exemplo/gerar_dados_exemplo.py "postgresql+psycopg://usuario:senha@localhost:5432/contabil"
"""

import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

random.seed(42)
url = sys.argv[1] if len(sys.argv) > 1 else "postgresql+psycopg://postgres@localhost:5432/contabil"
eng = create_engine(url)
colunas = pd.read_csv(Path(__file__).with_name("estrutura_tabelas.tsv"), sep="\t")

TIPOS = {
    "STRING": "text",
    "LONG": "bigint",
    "INT": "integer",
    "BOOLEAN": "boolean",
    "DECIMAL": "numeric(18,2)",
    "DATE": "date",
    "TIMESTAMP": "timestamp",
}

ENTIDADES = [
    ("1001", "Instituição de Ensino Exemplo"),
    ("1002", "Livraria Exemplo"),
    ("9999", "Entidade Não Permitida"),
]  # 9999: não deve aparecer na plataforma
CONTAS = [  # (codigo, nome, pai, natureza, aceita)
    ("3", "Receitas", None, "C", False),
    ("31", "Receitas de Ensino", "3", "C", False),
    ("3111", "Mensalidades", "31", "C", True),
    ("3112", "Taxas Acadêmicas", "31", "C", True),
    ("4", "Despesas", None, "D", False),
    ("41", "Pessoal", "4", "D", False),
    ("4111", "Salários", "41", "D", True),
    ("4112", "Encargos Sociais", "41", "D", True),
    ("42", "Despesas Gerais", "4", "D", False),
    ("4211", "Energia Elétrica", "42", "D", True),
    ("4212", "Água e Esgoto", "42", "D", True),
    ("4213", "Material de Escritório", "42", "D", True),
    ("4214", "Manutenção Predial", "42", "D", True),
]
DEPTOS = [
    ("100", "Administração", None),
    ("110", "Financeiro", "100"),
    ("120", "TI", "100"),
    ("200", "Acadêmico", None),
    ("210", "Graduação", "200"),
    ("220", "Pós-Graduação", "200"),
    ("800", "Projetos", None),
    ("801", "Projeto de Extensão", "800"),
    ("80101", "Bolsas de Extensão", "801"),
    ("805", "Pesquisa", "800"),
    ("8012", "Empreendimento Imobiliário", None),
]
HIST = [
    "Pagamento energia",
    "Folha de pagamento",
    "Compra material escritório",
    "Mensalidades recebidas",
    "Manutenção ar-condicionado",
    "Taxa de matrícula",
    "Conta de água",
    "Encargos INSS",
]


def vazio(tabela):
    cols = colunas[colunas.table_name == tabela]
    return {c.lower(): None for c in cols.column_name}


def gravar(tabela, linhas):
    cols = colunas[colunas.table_name == tabela]
    with eng.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS contabil.{tabela} CASCADE"))
        defs = ", ".join(
            f"{c.lower()} {TIPOS.get(t.upper(), 'text')}"
            for c, t in zip(cols.column_name, cols.data_type, strict=False)
        )
        conn.execute(text(f"CREATE TABLE contabil.{tabela} ({defs})"))
    if linhas:
        df = pd.DataFrame(linhas)[[c.lower() for c in cols.column_name]]
        df = df.dropna(axis=1, how="all")  # colunas vazias ficam NULL no banco
        df.to_sql(tabela, eng, schema="contabil", if_exists="append", index=False, chunksize=5000, method="multi")
    print(f"{tabela}: {len(linhas)} linhas")


with eng.begin() as conn:
    conn.execute(text("CREATE SCHEMA IF NOT EXISTS contabil"))
    conn.execute(text("CREATE SCHEMA IF NOT EXISTS plataforma"))

# Cadastros ----------------------------------------------------------------------
gravar(
    "dimentidade",
    [
        {
            **vazio("dimentidade"),
            "entidadecod": c,
            "entidadenome": n,
            "areacod": "AAS",
            "areanome_br": "Associação",
            "moedabase": "BRL",
        }
        for c, n in ENTIDADES
    ],
)
gravar(
    "dimconta",
    [
        {
            **vazio("dimconta"),
            "contabusinesskey": f"PC1|{c}",
            "contacod": c,
            "planocontascod": "PC1",
            "contapai": p,
            "contanome_br": n,
            "contanatureza": nat,
            "aceitalancamentos": a,
        }
        for c, n, p, nat, a in CONTAS
    ],
)
depts = []
for e, _ in ENTIDADES:
    for c, n, p in DEPTOS:
        depts.append(
            {
                **vazio("dimdepartamento"),
                "departamentobusinesskey": f"{e}|{c}",
                "departamentocod": c,
                "entidadecod": e,
                "departamentonome_br": n,
                "departamentopaibusinesskey": f"{e}|{p}" if p else None,
                "departamentopaicod": p,
                "aceitalancamentos": p is not None,
                "epadrao": False,
            }
        )
gravar("dimdepartamento", depts)

# Bridges (hierarquia: cada folha aponta para ela mesma e para todos os ancestrais)
pai_conta = {c: p for c, _, p, _, _ in CONTAS}
bconta = []
for c, _, _, _, aceita in CONTAS:
    if not aceita:
        continue
    nivel, atual = 0, c
    while atual:
        bconta.append(
            {"contabusinesskey": f"PC1|{c}", "contabusinesskeyreference": f"PC1|{atual}", "recursionlevel": nivel}
        )
        atual, nivel = pai_conta[atual], nivel + 1
gravar("bridgeconta", bconta)

pai_dep = {c: p for c, _, p in DEPTOS}
bdep = []
for e, _ in ENTIDADES:
    for c, _, p in DEPTOS:
        if p is None:
            continue
        nivel, atual = 0, c
        while atual:
            bdep.append(
                {
                    "departamentobusinesskey": f"{e}|{c}",
                    "departamentobusinesskeyreference": f"{e}|{atual}",
                    "recursionlevel": nivel,
                }
            )
            atual, nivel = pai_dep[atual], nivel + 1
gravar("bridgedepartamento", bdep)

gravar(
    "dimfundo",
    [
        {**vazio("dimfundo"), "fundocod": c, "fundonome_br": n, "aceitalancamentos": True}
        for c, n in [("10", "Fundo Operativo"), ("17", "Fundo Operativo - Educacional")]
    ],
)
gravar(
    "dimrestricao",
    [
        {**vazio("dimrestricao"), "restricaocod": c, "restricaonome_br": n, "aceitalancamentos": True}
        for c, n in [("0A", "Abertura"), ("2", "Sem Restrição")]
    ],
)
gravar(
    "dimtipolote",
    [
        {**vazio("dimtipolote"), "tipolote": c, "tipolotedescricao": n}
        for c, n in [
            ("BB", "Saldo inicial"),
            ("MI", "Movimento interno"),
            ("PG", "Pagamentos"),
            ("RH", "Recursos humanos"),
        ]
    ],
)
for t in [
    "dimarea",
    "dimdepartamentoentidade",
    "dimplanocontas",
    "dimsubconta",
    "bridgeanalises",
    "bridgedepartamentoentidade",
    "bridgefundo",
    "bridgeperiodoentidade",
    "bridgerestricao",
    "fatoalocacao",
]:
    gravar(t, [])

# Lançamentos, saldos e orçamento -------------------------------------------------
folhas = [c for c, *_, a in CONTAS if a]
deptos_folha = [c for c, _, p in DEPTOS if p]
razao, orc = [], []
hoje = date.today()
for e, _ in ENTIDADES:
    for ano in (hoje.year - 1, hoje.year):
        for mes in range(1, 13):
            if date(ano, mes, 1) > hoje:
                break
            for lote in range(1, 6):
                tipo = random.choice(["MI", "PG", "RH"])
                for item in range(1, random.randint(4, 12)):
                    c = random.choice(folhas)
                    d = random.choice(deptos_folha)
                    v = round(random.uniform(100, 25000), 2) * (-1 if c.startswith("3") else 1)
                    razao.append(
                        {
                            **vazio("fatorazao"),
                            "entidadecod": e,
                            "dataid": datetime(ano, mes, random.randint(1, 28)),
                            "tipolote": tipo,
                            "numerolote": f"{mes:02d}{lote:03d}",
                            "item": item,
                            "subitem": 0,
                            "contabusinesskey": f"PC1|{c}",
                            "contacod": c,
                            "planocontascod": "PC1",
                            "departamentobusinesskey": f"{e}|{d}",
                            "departamentocod": d,
                            "fundocod": random.choice(["10", "17"]),
                            "restricaocod": "2",
                            "valor": v,
                            "moedabase": "BRL",
                            "historico": random.choice(HIST),
                            "lotecriadopor": random.choice(["ana.exemplo", "bruno.exemplo", "carla.exemplo"]),
                            "loteassinadopor": "aprovador.exemplo",
                            "_source": "teste",
                        }
                    )
            for c in folhas:
                for d in deptos_folha:
                    orc.append(
                        {
                            **vazio("fatoorcamento"),
                            "entidadecod": e,
                            "ano": ano,
                            "mes": mes,
                            "datai": None,
                            "dataid": datetime(ano, mes, 1),
                            "fundocod": "10",
                            "departamentobusinesskey": f"{e}|{d}",
                            "departamentocod": d,
                            "contabusinesskey": f"PC1|{c}",
                            "contacod": c,
                            "restricaocod": "0",
                            # convenção do orçamento: receitas positivas, despesas negativas
                            "valor": round(random.uniform(500, 8000), 2) * (1 if c.startswith("3") else -1),
                            "moedabase": "BRL",
                        }
                    )
gravar("fatorazao", razao)
gravar("fatoorcamento", [{k: v for k, v in o.items() if k != "datai"} for o in orc])

# Saldos mensais calculados a partir do razão
r = pd.DataFrame(razao)
r["ano"], r["mes"] = r.dataid.dt.year, r.dataid.dt.month
r["deb"], r["cred"] = r.valor.clip(lower=0), r.valor.clip(upper=0)
g = r.groupby(
    ["entidadecod", "contabusinesskey", "contacod", "departamentobusinesskey", "departamentocod", "ano", "mes"],
    as_index=False,
).agg(deb=("deb", "sum"), cred=("cred", "sum"), mov=("valor", "sum"))
g = g.sort_values(["entidadecod", "contabusinesskey", "departamentobusinesskey", "ano", "mes"])
g["acum"] = g.groupby(["entidadecod", "contabusinesskey", "departamentobusinesskey", "ano"])["mov"].cumsum()
saldos = []
for x in g.itertuples():
    saldos.append(
        {
            **vazio("fatosaldo"),
            "entidadecod": x.entidadecod,
            "dataid": date(x.ano, x.mes, 1),
            "ano": x.ano,
            "mes": x.mes,
            "contabusinesskey": x.contabusinesskey,
            "contacod": x.contacod,
            "planocontascod": "PC1",
            "departamentobusinesskey": x.departamentobusinesskey,
            "departamentocod": x.departamentocod,
            "fundocod": "10",
            "restricaocod": "0",
            "saldoanteriorlegal": round(x.acum - x.mov, 2),
            "debitomensallegal": round(x.deb, 2),
            "creditomensallegal": round(x.cred, 2),
            "saldomensallegal": round(x.mov, 2),
            "saldoacumuladolegal": round(x.acum, 2),
            "debitomensalajustado": round(x.deb, 2),
            "creditomensalajustado": round(x.cred, 2),
            "saldomensalajustado": round(x.mov, 2),
            "saldoacumuladoajustado": round(x.acum, 2),
            "moedabase": "BRL",
        }
    )
gravar("fatosaldo", saldos)

agora = datetime.now()
gravar(
    "infojobrefresh_last",
    [
        {
            "data_inicial": agora - timedelta(minutes=10),
            "data_final": agora,
            "status": "SUCCEEDED",
            "run_id": "1",
            "job_id": "1",
            "nome_tarefa": "contabil_silver_accounting_airbyte",
        }
    ],
)

# Dicionário e log (no real, quem grava é o job do Databricks)
dic = colunas.rename(
    columns={"table_name": "tabela", "column_name": "coluna", "data_type": "tipo", "comment": "descricao"}
)
dic["coluna"] = dic["coluna"].str.lower()
dic["descricao"] = dic["descricao"].replace("null", None)
dic["schema_destino"] = "contabil"
dic["ordem"] = dic.groupby("tabela").cumcount() + 1
# mesma ordem de colunas usada pela sincronização
dic = dic[["schema_destino", "tabela", "coluna", "tipo", "descricao", "ordem"]]
dic.to_sql("dicionario", eng, schema="plataforma", if_exists="replace", index=False)
with eng.begin() as conn:
    conn.execute(
        text("""
        CREATE TABLE IF NOT EXISTS plataforma.log_copia (
            copiado_em timestamp, origem_atualizado_em timestamp, tabelas integer,
            linhas bigint, segundos integer, status text, erro text)""")
    )
    conn.execute(
        text("INSERT INTO plataforma.log_copia VALUES (:a, :a, 22, 0, 0, 'OK', 'dados de teste')"), {"a": agora}
    )
    # Libera leitura para o usuário da plataforma (se existir)
    conn.execute(
        text("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'leitura_plataforma') THEN
            GRANT USAGE ON SCHEMA contabil, plataforma TO leitura_plataforma;
            GRANT SELECT ON ALL TABLES IN SCHEMA contabil, plataforma TO leitura_plataforma;
          END IF;
        END $$;""")
    )
# Educação básica (matrículas, metas, inadimplência), já no formato copiado pela sincronização
sys.path.insert(0, str(Path(__file__).resolve().parent))
import educacao_exemplo  # noqa: E402

educacao_exemplo.gravar_plataforma(eng)
print("Educação básica: pronto.")
print("Banco de teste pronto.")
