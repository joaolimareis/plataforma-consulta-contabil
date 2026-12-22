"""Assistente de consultas: transforma uma pergunta em português em consulta SQL,
roda no banco (somente leitura) e escreve a resposta.

Fluxo de cada pergunta:
  1. A IA recebe a pergunta + o dicionário de dados + regras do modelo contábil e devolve um SQL.
  2. O SQL é conferido aqui (só SELECT, só tabelas permitidas) e roda com o usuário
     somente leitura, numa transação somente leitura, com limite de linhas e de tempo.
  3. Se der erro, a IA recebe o erro e tenta corrigir (uma vez).
  4. A IA escreve a resposta em português a partir do resultado.

Configuração (variáveis de ambiente, no .env do servidor):
  IA_PROVEDOR   = anthropic | openai | azure
  IA_CHAVE      = chave da API
  IA_MODELO     = nome do modelo (ou do "deployment", no Azure)
  IA_AZURE_ENDPOINT = https://<recurso>.openai.azure.com   (só para azure)
  IA_ENVIAR_RESULTADOS = sim | nao   (se "nao", a IA não vê os números; a resposta
                                      em texto é montada aqui, sem a IA)
"""

import json
import os
import re
from datetime import date, datetime
from decimal import Decimal

import pandas as pd
from sqlalchemy import text

from core import config, db

LIMITE_LINHAS = 5000
LINHAS_PARA_IA = 60
SCHEMAS_PERMITIDOS = {"contabil", config.EDUCACAO_DESTINO}
TABELAS_FORA = {config.TABELA_CONTROLE.rsplit(".", 1)[-1]} if config.TABELA_CONTROLE else set()

PALAVRAS_PROIBIDAS = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|grant|revoke|truncate|copy|call|do|"
    r"vacuum|analyze|reindex|cluster|comment|security|set|reset|lock|listen|notify|prepare|"
    r"execute|deallocate|refresh|import|load|pg_sleep|pg_read|lo_import|dblink)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
def configurada() -> bool:
    return bool(os.environ.get("IA_CHAVE") and os.environ.get("IA_PROVEDOR"))


def envia_resultados() -> bool:
    return os.environ.get("IA_ENVIAR_RESULTADOS", "sim").strip().lower() not in ("nao", "não", "no", "false", "0")


def _chamar_ia(sistema: str, mensagens: list[dict], max_tokens=2000) -> str:
    """Chama o provedor configurado e devolve o texto da resposta."""
    provedor = os.environ["IA_PROVEDOR"].strip().lower()
    chave = os.environ["IA_CHAVE"]

    if provedor == "anthropic":
        import anthropic

        cliente = anthropic.Anthropic(api_key=chave)
        r = cliente.messages.create(
            model=os.environ.get("IA_MODELO", "claude-sonnet-5-5"),
            max_tokens=max_tokens,
            system=sistema,
            messages=mensagens,
        )
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")

    if provedor in ("openai", "azure"):
        if provedor == "azure":
            from openai import AzureOpenAI

            cliente = AzureOpenAI(
                api_key=chave,
                azure_endpoint=os.environ["IA_AZURE_ENDPOINT"],
                api_version=os.environ.get("IA_AZURE_API_VERSION", "2024-10-21"),
            )
        else:
            from openai import OpenAI

            cliente = OpenAI(api_key=chave)
        modelo = os.environ["IA_MODELO"].strip()
        msgs = [{"role": "system", "content": sistema}, *mensagens]
        # Modelos novos "pensam" antes de responder e esse raciocínio conta no limite: deixamos folga.
        limite = max(max_tokens * 4, 8000)
        try:
            r = cliente.chat.completions.create(model=modelo, max_completion_tokens=limite, messages=msgs)
        except Exception as e:
            if "max_completion_tokens" not in str(e) and "unsupported" not in str(e).lower():
                raise
            # Modelos mais antigos só aceitam max_tokens
            r = cliente.chat.completions.create(model=modelo, max_tokens=max_tokens, messages=msgs)
        return r.choices[0].message.content or ""

    raise RuntimeError(f"IA_PROVEDOR desconhecido: {provedor}. Use anthropic, openai ou azure.")


# Permite trocar a IA nos testes automáticos
chamar_ia = _chamar_ia


# ---------------------------------------------------------------------------
# Contexto enviado à IA: estrutura das tabelas (nunca os dados)
# ---------------------------------------------------------------------------
def _schemas() -> list[str]:
    return ["contabil"] + ([config.EDUCACAO_DESTINO] if config.EDUCACAO_ORIGEM else [])


def _descricao_tabelas() -> str:
    dic = db.dicionario()
    cat = db.consultar(
        """
        SELECT table_schema AS esquema, table_name AS tabela, column_name AS coluna, data_type AS tipo
        FROM information_schema.columns
        WHERE table_schema = ANY(:schemas)
        ORDER BY table_schema, table_name, ordinal_position
    """,
        {"schemas": _schemas()},
    )
    descr = {(r.tabela, r.coluna): r.descricao for r in dic.itertuples() if r.descricao}
    linhas = []
    for (esquema, tabela), cols in cat.groupby(["esquema", "tabela"], sort=True):
        if tabela in TABELAS_FORA:
            continue
        partes = []
        for c in cols.itertuples():
            d = descr.get((tabela, c.coluna))
            partes.append(f"{c.coluna} {c.tipo}" + (f" -- {d}" if d else ""))
        linhas.append(f"{esquema}.{tabela}(\n  " + ",\n  ".join(partes) + "\n)")
    return "\n".join(linhas)


REGRAS = """
REGRAS DO MODELO DE DADOS (contabilidade)
- Banco PostgreSQL. Todas as tabelas ficam no schema "contabil" e as colunas estão em minúsculo.
- fatosaldo: saldos MENSAIS por entidade/conta/departamento/fundo/restrição (colunas ano, mes).
  Para totais de débitos, créditos ou movimento de um período, prefira esta tabela:
  debitomensallegal, creditomensallegal, saldomensallegal (movimento do mês),
  saldoacumuladolegal (saldo no fim do mês). Versões "ajustado" incluem lotes AJ.
- fatorazao: cada lançamento contábil (dataid = data, valor, historico, tipolote, numerolote).
  Use quando a pergunta envolver datas exatas, histórico, lote, fornecedor ou texto do lançamento.
- fatoorcamento: orçamento mensal (valor) por entidade/ano/mes/conta/departamento.
- Nomes: dimconta (contacod, contanome_br) liga por contabusinesskey;
  dimdepartamento (departamentocod, departamentonome_br) liga por departamentobusinesskey;
  dimentidade (entidadecod, entidadenome); dimfundo por fundocod; dimrestricao por restricaocod.
- Hierarquia: as contas e os departamentos formam árvores. Para "a conta X e todas abaixo dela":
    f.contabusinesskey IN (SELECT contabusinesskey FROM contabil.bridgeconta
                           WHERE contabusinesskeyreference = <chave da conta X>)
  O mesmo com bridgedepartamento (departamentobusinesskey / departamentobusinesskeyreference).
- Para achar uma conta ou departamento pelo nome, use ILIKE com %termo% em contanome_br ou
  departamentonome_br e prefira a conta mais alta da árvore que corresponda ao termo.
- ENTIDADES: só existem para consulta as entidades permitidas no contexto. Sempre filtre por entidadecod.
  Use a entidade selecionada, a não ser que a pergunta peça outra das permitidas ou todas as permitidas.
  Nunca consulte entidades fora da lista permitida.
- SINAIS: em fatorazao.valor e nos saldos, débito é positivo e crédito é negativo.
  Receitas = -SUM(valor) das contas que começam com 3. Despesas = SUM(valor) das contas que começam com 4.
  Resultado = receitas - despesas. Apresente receitas e despesas como números positivos.
- ORÇAMENTO: em fatoorcamento.valor as receitas são positivas e as despesas negativas. Para comparar com o
  realizado, use ABS() nos totais por grupo ou inverta o sinal do realizado.
{regras_instituicao}
- Se a pergunta não disser o período, use o ano corrente até o último mês com dados.
- Arredonde valores com ROUND(x, 2). Dê nomes claros às colunas em português (ex.: total_debitos).
- Inclua no resultado as colunas que identificam o que foi somado (conta, departamento, mês...).
- Nunca use SELECT *. Ordene o resultado de forma útil. No máximo 200 linhas, salvo pedido explícito.
"""

REGRAS_EDUCACAO = """
REGRAS DA EDUCAÇÃO BÁSICA (schema "{e}")
- Dados do sistema acadêmico, já restritos às escolas das entidades permitidas: nessas tabelas não existe
  entidadecod e não é preciso filtrar entidade.
- Matrículas: {e}.fato_matricula tem uma linha por aluno e turma. Conte SEMPRE COUNT(DISTINCT aluno_id).
  Matriculado no ano letivo = matricula_periodo_status IN ('Matriculado', 'Finalizado').
  Reserva de vaga = 'Reserva de Vaga'. Saídas = 'Cancelado', 'Desistente', 'Transferido para outra instituição',
  'Abandono', 'Trancado'.
- Ano letivo: {e}.dim_periodo_letivo (id, nome, data_inicio), ligada por periodo_letivo_id;
  o ano é EXTRACT(YEAR FROM data_inicio).
- Meta: dim_periodo_letivo.matricula_meta e matricula_meta_de_fe. Se estiverem zeradas, use SUM(meta) e
  SUM(meta_de_fe) de {e}.fato_meta_matricula do mesmo periodo_letivo_id.
- Série, turno e vagas: {e}.dim_turma (serie_nome, turno, capacidade), ligada por turma_id.
- Inadimplência: {e}.fato_inadimplencia_financeira traz a posição do dia (use a maior data). Por ano de vencimento
  (ano) e tipo de conta (tipo_conta_a_receber_id -> {e}.dim_tipo_conta_a_receber.nome; agrupe pelo nome, que se
  repete com códigos diferentes). A receber = valor_a_receber, recebido = pagamento, em aberto = saldo,
  inadimplência (%) = saldo / valor_a_receber.
- Evolução da inadimplência: {e}.historico_inadimplencia (mesmas colunas, uma posição por data).
- Pagamentos e atrasos: {e}.fato_parcela (vencimento_data, pagamento_data, pagamento_valor, pagamento_dias_atraso).
- Não há dados pessoais: aluno_id é um código que não identifica ninguém. Nunca liste alunos, só totais.
"""

SISTEMA_SQL = """Você é o assistente de consultas contábeis da {sigla} ({nome}).
Transforme a pergunta do usuário em UMA consulta SQL de leitura (SELECT ou WITH ... SELECT) para PostgreSQL.

{regras}

TABELAS DISPONÍVEIS
{tabelas}

CONTEXTO
- Data de hoje: {hoje}
- Entidades permitidas: {permitidas}
- Entidade selecionada: {entidade} – {entidade_nome}
- Exercícios com dados para essa entidade: {anos}

RESPONDA SOMENTE com um JSON, sem texto fora dele, em um destes formatos:
{{"sql": "<consulta>", "explicacao": "<em 1 ou 2 frases, o que a consulta soma/filtra, em português simples>"}}
{{"pergunta": "<pergunta curta ao usuário, quando for impossível responder sem um esclarecimento>"}}
"""

SISTEMA_RESPOSTA = """Você é o assistente de consultas contábeis da instituição. Responda ao usuário em português do Brasil,
de forma direta e completa, usando SOMENTE os números do resultado da consulta abaixo (nunca invente valores).
- Comece pela resposta (o total pedido), em negrito, no formato R$ 1.234.567,89.
- Diga em seguida o que foi considerado: entidade, período, contas/departamentos e tipo de saldo.
- Se houver poucas linhas, cite as mais relevantes. Se houver muitas, resuma (maiores valores, totais).
- Não mostre o SQL. Não use títulos. No máximo 8 linhas.
- Se o resultado estiver vazio, diga que não foram encontrados lançamentos e sugira como reformular."""


# ---------------------------------------------------------------------------
# Conferência e execução do SQL
# ---------------------------------------------------------------------------
class SQLRecusado(Exception):
    pass


def conferir_sql(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        raise SQLRecusado("A consulta tem mais de um comando.")
    if not re.match(r"^(select|with)\b", s, re.IGNORECASE):
        raise SQLRecusado("Só são permitidas consultas de leitura (SELECT).")
    sem_textos = re.sub(r"'(?:[^']|'')*'", "''", s)  # ignora textos entre aspas simples
    sem_textos = re.sub(r'"(?:[^"]|"")*"', '"x"', sem_textos)  # e nomes de coluna entre aspas
    proibida = PALAVRAS_PROIBIDAS.search(sem_textos)
    if proibida:
        raise SQLRecusado(f"Comando não permitido na consulta: {proibida.group(0)}.")
    for schema in re.findall(r"\b([a-z_][a-z0-9_]*)\s*\.\s*[a-z_]", sem_textos, re.IGNORECASE):
        if schema.lower() not in SCHEMAS_PERMITIDOS and schema.lower() in (
            "pg_catalog",
            "information_schema",
            "plataforma",
            "public",
            "carga",
            "pg_temp",
            "acesso",
        ):
            raise SQLRecusado(f"A consulta acessa uma área não permitida: {schema}.")
    citadas = set(re.findall(r"entidadecod\s*(?:=|in\s*\(|<>|!=)\s*'?(\w+)", sem_textos, re.IGNORECASE))
    citadas |= set(re.findall(r"'(\d{3,6})'", s)) & set(re.findall(r"entidadecod[^;]*?'(\d{3,6})'", s, re.IGNORECASE))
    fora = {c for c in citadas if c.isdigit() and c not in db.ENTIDADES_PERMITIDAS}
    if fora:
        raise SQLRecusado(f"A consulta usa entidade fora das permitidas: {', '.join(sorted(fora))}.")
    so_educacao = (
        bool(config.EDUCACAO_ORIGEM)
        and re.search(rf"\b{config.EDUCACAO_DESTINO}\s*\.", sem_textos, re.IGNORECASE)
        and not re.search(r"\bcontabil\s*\.", sem_textos, re.IGNORECASE)
    )
    if not so_educacao and "entidadecod" not in s.lower():
        raise SQLRecusado("A consulta precisa filtrar a entidade.")
    return s


def executar(sql: str) -> pd.DataFrame:
    s = conferir_sql(sql)
    with db.engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '30s'"))
        res = conn.execute(text(f"SELECT * FROM ({s}) AS resposta LIMIT {LIMITE_LINHAS}"))
        df = pd.DataFrame(res.fetchall(), columns=list(res.keys()))
        conn.rollback()
    # Valores do banco (Decimal) viram número comum, para somar e formatar na tela
    for c in df.columns:
        if (
            df[c].dtype == object
            and df[c].map(lambda v: isinstance(v, Decimal) or v is None).all()
            and df[c].notna().any()
        ):
            df[c] = df[c].astype(float)
    return df


# ---------------------------------------------------------------------------
# Pergunta completa
# ---------------------------------------------------------------------------
def _json(texto: str) -> dict:
    m = re.search(r"\{.*\}", texto, re.DOTALL)
    if not m:
        raise ValueError("A IA não devolveu uma consulta válida.")
    return json.loads(m.group(0))


def _numeros_br(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return v


def _resposta_local(df: pd.DataFrame, explicacao: str) -> str:
    """Resposta sem enviar números para a IA (quando IA_ENVIAR_RESULTADOS=nao)."""
    if df.empty:
        return "Não foram encontrados registros para essa pergunta. Tente outro período ou outro termo."
    numericas = df.select_dtypes("number").columns
    if len(df) == 1 and len(numericas) >= 1:
        partes = [f"**{c.replace('_', ' ').capitalize()}: R$ {_numeros_br(float(df.iloc[0][c]))}**" for c in numericas]
        return "\n\n".join(partes) + f"\n\n{explicacao}"
    return f"Resultado com {len(df)} linhas, na tabela abaixo. {explicacao}"


def perguntar(
    pergunta: str, entidade: str, entidade_nome: str, anos: list[int], historico: list[dict] | None = None
) -> dict:
    """Devolve {'tipo': 'resposta'|'pergunta'|'erro', 'texto', 'sql', 'explicacao', 'dados'}."""
    sistema = SISTEMA_SQL.format(
        regras=REGRAS.replace("{regras_instituicao}", config.REGRAS_IA)
        + (REGRAS_EDUCACAO.replace("{e}", config.EDUCACAO_DESTINO) if config.EDUCACAO_ORIGEM else ""),
        tabelas=_descricao_tabelas(),
        sigla=config.SIGLA,
        nome=config.NOME,
        hoje=date.today().strftime("%d/%m/%Y"),
        entidade=entidade,
        entidade_nome=entidade_nome,
        anos=", ".join(map(str, anos)) or "nenhum",
        permitidas=", ".join(db.ENTIDADES_PERMITIDAS),
    )
    mensagens = []
    for h in (historico or [])[-6:]:  # contexto das últimas perguntas (ex.: "e em 2025?")
        mensagens.append({"role": "user", "content": h["pergunta"]})
        if h.get("sql"):
            mensagens.append(
                {
                    "role": "assistant",
                    "content": json.dumps({"sql": h["sql"], "explicacao": h.get("explicacao", "")}, ensure_ascii=False),
                }
            )
    mensagens.append({"role": "user", "content": pergunta})

    plano, df, erro = None, None, None
    for _tentativa in range(2):
        plano = _json(chamar_ia(sistema, mensagens))
        if "pergunta" in plano and "sql" not in plano:
            return {"tipo": "pergunta", "texto": plano["pergunta"], "sql": None, "explicacao": None, "dados": None}
        try:
            df = executar(plano["sql"])
            erro = None
            break
        except SQLRecusado as e:
            return {
                "tipo": "erro",
                "texto": f"A consulta gerada foi bloqueada por segurança: {e}",
                "sql": plano.get("sql"),
                "explicacao": None,
                "dados": None,
            }
        except Exception as e:  # erro do banco: devolve para a IA corrigir
            erro = str(e).split("\n")[0][:500]
            mensagens += [
                {"role": "assistant", "content": json.dumps(plano, ensure_ascii=False)},
                {"role": "user", "content": f"A consulta deu erro no PostgreSQL: {erro}. Corrija e devolva o JSON."},
            ]

    if erro:
        return {
            "tipo": "erro",
            "texto": "Não consegui montar uma consulta válida para essa pergunta. "
            "Tente reformular, citando a conta, o departamento ou o período.",
            "sql": plano.get("sql"),
            "explicacao": plano.get("explicacao"),
            "dados": None,
        }

    explicacao = plano.get("explicacao", "")
    if envia_resultados():
        amostra = df.head(LINHAS_PARA_IA).map(_numeros_br).to_csv(index=False, sep=";")
        texto = chamar_ia(
            SISTEMA_RESPOSTA,
            [
                {
                    "role": "user",
                    "content": f"Pergunta: {pergunta}\nEntidade: {entidade} – {entidade_nome}\n"
                    f"O que a consulta fez: {explicacao}\n"
                    f"Resultado ({len(df)} linhas{', mostrando as primeiras ' + str(LINHAS_PARA_IA) if len(df) > LINHAS_PARA_IA else ''}):\n{amostra}",
                }
            ],
            max_tokens=800,
        )
    else:
        texto = _resposta_local(df, explicacao)

    _registrar(pergunta, entidade, plano.get("sql"), len(df))
    return {"tipo": "resposta", "texto": texto.strip(), "sql": plano["sql"], "explicacao": explicacao, "dados": df}


def _registrar(pergunta, entidade, sql, linhas):
    """Guarda as perguntas feitas (sem os resultados) para melhorar o assistente com o tempo."""
    pasta = os.environ.get("IA_PASTA_REGISTRO", "/app/registros")
    try:
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, "perguntas.jsonl"), "a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "quando": datetime.now().isoformat(timespec="seconds"),
                        "entidade": entidade,
                        "pergunta": pergunta,
                        "sql": sql,
                        "linhas": linhas,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    except OSError:
        pass
