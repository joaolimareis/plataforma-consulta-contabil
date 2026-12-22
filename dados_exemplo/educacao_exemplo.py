"""Dados fictícios da educação básica (sistema acadêmico).

tabelas_origem() imita o que existe na origem, de propósito com colunas pessoais (nome, RA)
e uma escola de entidade não permitida: os testes conferem que nada disso chega à plataforma.
gravar_plataforma() grava a versão já copiada (o que a sincronização produziria).
"""

import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import educacao  # noqa: E402

ESCOLAS = [
    # id, cod, nome, contabil_cod (entidade|departamento)
    ("ESC-1", "1001-1", "Colégio Exemplo", "1001|101"),
    ("ESC-9", "9999-1", "Escola de Outra Entidade", "9999"),
]
SERIES = [f"{n}º Ano" for n in range(1, 10)]
TURNOS = ["Manhã", "Tarde"]
TIPOS_CONTA = [
    ("TC-EB", "Educação Básica"),
    ("TC-EB2", "Educação Básica"),  # a origem repete nomes com códigos diferentes
    ("TC-PEN", "Pensionato"),
    ("TC-OUT", "Outros"),
]
MOTIVOS = ["Mudança de cidade", "Questões financeiras", "Transferência para escola pública", "Outros"]


def tabelas_origem(hoje: date | None = None, semente: int = 7) -> dict[str, pd.DataFrame]:
    hoje = hoje or date.today()
    rnd = random.Random(semente)
    ano_atual = hoje.year
    anos = list(range(ano_atual - 2, ano_atual + 2))  # ex.: 2024..2027 (o último em rematrícula)

    periodos = pd.DataFrame(
        [
            {
                "id": f"PL-{a}",
                "cod": str(a),
                "nome": f"{a} - Ano Letivo",
                "data_inicio": date(a, 1, 20),
                "data_fim": date(a, 12, 15),
                "matricula_meta": 600 + 10 * i,
                "matricula_meta_de_fe": 650 + 10 * i,
                "periodo_financeiro_id": f"PF-{a}",
            }
            for i, a in enumerate(anos)
        ]
    )

    turmas, matriculas, evasoes, parcelas = [], [], [], []
    alunos = [f"AL-{n:05d}" for n in range(1, 900)]
    for esc_id, _, _, _ in ESCOLAS:
        base = 0 if esc_id == "ESC-1" else 700
        for a in anos:
            for s_i, serie in enumerate(SERIES):
                for turno in TURNOS:
                    t_id = f"T-{esc_id}-{a}-{s_i + 1}-{turno[0]}"
                    turmas.append(
                        {
                            "id": t_id,
                            "cod": f"{s_i + 1}{turno[0]}",
                            "turno": turno,
                            "ativa": 1,
                            "serie_cod": str(s_i + 1),
                            "serie_nome": serie,
                            "nivel_academico_nome": "Fundamental",
                            "curso_nome": "Ensino Fundamental",
                            "periodo_letivo_cod": str(a),
                            "capacidade": 35,
                            "mensalidade_valor": 900.0,
                        }
                    )
                    qtd = rnd.randint(30, 36) if esc_id == "ESC-1" else 5
                    for k in range(qtd):
                        aluno = alunos[(base + s_i * 70 + (0 if turno == "Manhã" else 35) + k) % len(alunos)]
                        if a == anos[-1]:  # ano em rematrícula
                            sit = rnd.choices(["Matriculado", "Reserva de Vaga", "Cancelado"], [86, 11, 3])[0]
                        else:
                            sit = rnd.choices(
                                ["Finalizado", "Cancelado", "Desistente", "Transferido para outra instituição"],
                                [88, 4, 3, 5],
                            )[0]
                        matriculas.append(
                            {
                                "escola_id": esc_id,
                                "periodo_letivo_id": f"PL-{a}",
                                "turma_id": t_id,
                                "aluno_id": aluno,
                                "aluno_ra": f"RA{aluno[-5:]}",  # pessoal: nunca é copiado
                                "aluno_nome": f"Aluno Fictício {aluno[-5:]}",  # pessoal: nunca é copiado
                                "matricula_periodo_data": date(a - 1, 11, 1) + timedelta(days=rnd.randint(0, 60)),
                                "matricula_periodo_status": sit,
                                "matricula_periodo_status_data": date(a, rnd.randint(1, 11), 5),
                                "matricula_periodo_status_motivo": None,
                                "matricula_tipo": rnd.choice(["Rematrícula", "Matrícula nova"]),
                                "aluno_filho_funcionario": int(rnd.random() < 0.05),
                                "aluno_filho_obreiro": int(rnd.random() < 0.08),
                            }
                        )
                        if sit in educacao.SAIDAS:
                            evasoes.append(
                                {
                                    "escola_id": esc_id,
                                    "periodo_letivo_id": f"PL-{a}",
                                    "aluno_id": aluno,
                                    "evasao_data": date(a, rnd.randint(2, 11), 10),
                                    "motivo": rnd.choice(MOTIVOS),
                                    "ano": a,
                                    "evasao_tipo": "Saída",
                                }
                            )
                        if sit in educacao.ATIVOS and a <= ano_atual:
                            for m in range(2, 13):
                                venc = date(a, m, 10)
                                pago = rnd.random() < (0.93 if a < ano_atual else 0.9)
                                atraso = rnd.choice([-3, 0, 0, 2, 5, 15, 40, 100])
                                tipo = "TC-EB" if m % 2 else "TC-EB2"
                                parcelas.append(
                                    {
                                        "escola_id": esc_id,
                                        "turma_id": t_id,
                                        "tipo_conta_a_receber_id": tipo,
                                        "beneficiario_id": aluno,  # pessoal: nunca é copiado
                                        "linha_digitavel": f"0000{rnd.randint(10**9, 10**10)}",  # nunca é copiado
                                        "geracao_parcela_data": date(a, 1, 5),
                                        "vencimento_data": venc,
                                        "parcela_numero": str(m - 1),
                                        "parcela_status": "Paga" if pago and venc <= hoje else "Aberta",
                                        "parcela_valor": 900.0,
                                        "desconto_condicional_previsto_valor": 0.0,
                                        "desconto_financeiro_previsto_valor": 0.0,
                                        "pagamento_data": (
                                            venc + timedelta(days=atraso) if pago and venc <= hoje else None
                                        ),
                                        "pagamento_valor": 900.0 if pago and venc <= hoje else None,
                                        "pagamento_dias_atraso": max(atraso, 0) if pago and venc <= hoje else None,
                                        "parcela_tipo": "Mensalidade",
                                    }
                                )

    parc = pd.DataFrame(parcelas)
    # Inadimplência na posição de hoje, por ano e tipo de conta (como a origem entrega)
    vencidas = parc[pd.to_datetime(parc["vencimento_data"]) <= pd.Timestamp(hoje)].copy()
    vencidas["ano"] = pd.to_datetime(vencidas["vencimento_data"]).dt.year
    inad = (
        vencidas.groupby(["escola_id", "ano", "tipo_conta_a_receber_id"])
        .agg(valor_a_receber=("parcela_valor", "sum"), pagamento=("pagamento_valor", "sum"))
        .reset_index()
    )
    inad["data"] = hoje
    inad["total_a_receber"] = inad["valor_a_receber"]
    for c in ("desconto_condicional_aplicado", "desconto_financeiro_aplicado", "ajuste", "multa", "juros"):
        inad[c] = 0.0
    inad["saldo"] = inad["valor_a_receber"] - inad["pagamento"]
    pens = inad[inad["tipo_conta_a_receber_id"] == "TC-EB"].copy()  # pensionato: um pedaço menor
    pens["tipo_conta_a_receber_id"] = "TC-PEN"
    for c in ("valor_a_receber", "total_a_receber", "pagamento", "saldo"):
        pens[c] = (pens[c] * 0.2).round(2)
    inad = pd.concat([inad, pens], ignore_index=True)

    metas = pd.DataFrame(
        [
            {
                "periodo_letivo_id": r.id,
                "escola_id": e[0],
                "meta": r.matricula_meta,
                "meta_de_fe": r.matricula_meta_de_fe,
            }
            for r in periodos.itertuples()
            for e in ESCOLAS
        ]
    )
    mat = pd.DataFrame(matriculas)
    atual = mat[mat["periodo_letivo_id"] == f"PL-{anos[-1]}"]
    inst = (
        atual.groupby(["escola_id", "matricula_periodo_status", "matricula_tipo"])
        .size()
        .reset_index(name="total")
        .rename(columns={"matricula_periodo_status": "status"})
    )
    inst["data"], inst["ano"] = hoje, anos[-1]

    escolas = pd.DataFrame(
        [
            {
                "id": i,
                "cod": c,
                "nome": n,
                "sigla": c,
                "nivel": "Colégio",
                "contabil_cod": cc,
                "campo_sigla": "EX",
                "uniao_sigla": "UEX",
                "ativa": "Sim",
                "documento": "00.000.000/0001-00",  # não é copiado
            }
            for i, c, n, cc in ESCOLAS
        ]
    )
    return {
        "dim_escola": escolas,
        "dim_periodo_letivo": periodos,
        "dim_turma": pd.DataFrame(turmas),
        "dim_tipo_conta_a_receber": pd.DataFrame(TIPOS_CONTA, columns=["id", "nome"]),
        "dim_aluno": pd.DataFrame(  # existe na origem e NUNCA é copiada
            {"id": alunos, "nome": [f"Aluno Fictício {a[-5:]}" for a in alunos], "cpf": "000.000.000-00"}
        ),
        "fato_meta_matricula": metas,
        "fato_matricula": mat,
        "fato_evasao": pd.DataFrame(evasoes),
        "fato_instantaneo_matricula": inst,
        "fato_inadimplencia_financeira": inad,
        "fato_parcela": parc,
    }


def gravar_origem(eng, schema: str, hoje: date | None = None):
    """Grava as tabelas como estão na origem (usado nos testes da sincronização)."""
    with eng.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    for nome, df in tabelas_origem(hoje).items():
        df.to_sql(nome, eng, schema=schema, index=False, chunksize=2000, method="multi")


def gravar_plataforma(eng, schema: str = "educacao", entidades=("1001", "1002"), hoje: date | None = None):
    """Grava o que a sincronização produziria: lista fechada de colunas, só escolas permitidas, pseudônimos."""
    hoje = hoje or date.today()
    origem = tabelas_origem(hoje)
    esc = origem["dim_escola"]
    permitidas = set(esc[esc["contabil_cod"].str.split("|").str[0].isin(entidades)]["id"])
    with eng.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    for nome, cols in educacao.TABELAS.items():
        df = origem[nome]
        col_esc = educacao.FILTRO_ESCOLA.get(nome)
        if col_esc:
            df = df[df[col_esc].isin(permitidas)]
        df = df[[c for c in cols if c in df.columns]].copy()
        for c in educacao.PSEUDONIMIZAR & set(df.columns):
            df[c] = df[c].map(educacao.pseudonimo)
        df.to_sql(nome, eng, schema=schema, index=False, chunksize=2000, method="multi")
    # Histórico: a posição de hoje e uma de 30 dias atrás, para a tela mostrar a evolução
    inad = pd.read_sql(f"SELECT * FROM {schema}.fato_inadimplencia_financeira", eng)
    antes = inad.copy()
    antes["data"] = hoje - timedelta(days=30)
    antes["saldo"] = (antes["saldo"] * 1.15).round(2)
    pd.concat([antes, inad]).to_sql("historico_inadimplencia", eng, schema=schema, index=False)
    with eng.begin() as conn:
        conn.execute(
            text(f"""DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leitura_plataforma') THEN
                GRANT USAGE ON SCHEMA {schema} TO leitura_plataforma;
                GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO leitura_plataforma;
            END IF; END $$""")
        )
