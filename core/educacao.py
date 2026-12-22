"""Educação básica: o que é copiado do sistema acadêmico e como os números são contados.

A cópia usa uma LISTA FECHADA de tabelas e colunas. Tudo o que não está aqui fica de fora:
nomes, documentos, endereços, contatos, responsáveis, saúde, deficiência, notas e frequência.
O código interno do aluno é trocado, na cópia, por um código irreversível (pseudônimo), que só
serve para contar alunos sem repetir.
"""

import hashlib

# Situações da matrícula no ano letivo
ATIVOS = ("Matriculado", "Finalizado")  # contam como matrícula do ano
RESERVA = "Reserva de Vaga"
SAIDAS = (
    "Cancelado",
    "Desistente",
    "Transferido para outra instituição",
    "Abandono",
    "Trancado",
)

# tabela -> colunas copiadas (nomes como estão na origem, em minúsculo)
TABELAS: dict[str, list[str]] = {
    "dim_escola": ["id", "cod", "nome", "sigla", "nivel", "contabil_cod", "campo_sigla", "uniao_sigla", "ativa"],
    "dim_periodo_letivo": [
        "id",
        "cod",
        "nome",
        "data_inicio",
        "data_fim",
        "matricula_meta",
        "matricula_meta_de_fe",
    ],
    "dim_turma": [
        "id",
        "cod",
        "turno",
        "ativa",
        "serie_cod",
        "serie_nome",
        "nivel_academico_nome",
        "curso_nome",
        "periodo_letivo_cod",
        "capacidade",
        "mensalidade_valor",
    ],
    "dim_tipo_conta_a_receber": ["id", "nome"],
    "fato_meta_matricula": ["periodo_letivo_id", "escola_id", "meta", "meta_de_fe"],
    "fato_matricula": [
        "escola_id",
        "periodo_letivo_id",
        "turma_id",
        "aluno_id",
        "matricula_periodo_data",
        "matricula_periodo_status",
        "matricula_periodo_status_data",
        "matricula_periodo_status_motivo",
        "matricula_tipo",
        "aluno_filho_funcionario",
        "aluno_filho_obreiro",
    ],
    "fato_evasao": ["escola_id", "periodo_letivo_id", "aluno_id", "evasao_data", "motivo", "ano", "evasao_tipo"],
    "fato_instantaneo_matricula": ["escola_id", "data", "ano", "status", "matricula_tipo", "total"],
    "fato_inadimplencia_financeira": [
        "data",
        "ano",
        "escola_id",
        "tipo_conta_a_receber_id",
        "total_a_receber",
        "desconto_condicional_aplicado",
        "desconto_financeiro_aplicado",
        "ajuste",
        "multa",
        "juros",
        "valor_a_receber",
        "pagamento",
        "saldo",
    ],
    "fato_parcela": [
        "escola_id",
        "turma_id",
        "tipo_conta_a_receber_id",
        "geracao_parcela_data",
        "vencimento_data",
        "parcela_numero",
        "parcela_status",
        "parcela_valor",
        "desconto_condicional_previsto_valor",
        "desconto_financeiro_previsto_valor",
        "pagamento_data",
        "pagamento_valor",
        "pagamento_dias_atraso",
        "parcela_tipo",
    ],
}

# Tabelas que só trazem as escolas das entidades permitidas: tabela -> coluna da escola
FILTRO_ESCOLA: dict[str, str] = {
    "dim_escola": "id",
    "fato_meta_matricula": "escola_id",
    "fato_matricula": "escola_id",
    "fato_evasao": "escola_id",
    "fato_instantaneo_matricula": "escola_id",
    "fato_inadimplencia_financeira": "escola_id",
    "fato_parcela": "escola_id",
}

# Colunas trocadas por pseudônimo durante a cópia
PSEUDONIMIZAR = {"aluno_id"}

INDICES: dict[str, list[str]] = {
    "fato_matricula": ["periodo_letivo_id, escola_id", "turma_id"],
    "fato_evasao": ["periodo_letivo_id"],
    "fato_parcela": ["pagamento_data", "vencimento_data"],
    "fato_inadimplencia_financeira": ["ano"],
}


def pseudonimo(valor) -> str | None:
    """Código irreversível e estável: o mesmo aluno gera sempre o mesmo código, sem revelar o original."""
    if valor is None:
        return None
    return hashlib.sha256(f"plataforma-contabil:{valor}".encode()).hexdigest()[:32]


def filtro_escolas(origem: str, entidades: list[str]) -> str:
    """Subconsulta com os ids das escolas cujo código contábil é de uma entidade permitida.

    O código contábil vem como "1001" ou "1001|101" (entidade|departamento)."""
    validas = [e for e in entidades if e.isalnum()]  # só letras e números: nada de SQL vindo da configuração
    condicoes = " OR ".join(f"contabil_cod = '{e}' OR contabil_cod LIKE '{e}|%'" for e in validas) or "1 = 0"
    return f"SELECT id FROM {origem}.dim_escola WHERE {condicoes}"
