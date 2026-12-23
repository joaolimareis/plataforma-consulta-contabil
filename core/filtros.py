"""Filtros avançados reaproveitados em todas as páginas.

Cada função desenha os campos na tela e devolve um Filtro com:
  - sql:     trecho "AND ..." para colocar no WHERE (a tabela principal tem o apelido f)
  - params:  valores usados no trecho
  - resumo:  frases legíveis ("Departamento começa com 8"), usadas na tela e nas exportações
"""

from dataclasses import dataclass, field

import streamlit as st

from core import config, db

GRUPOS_CONTA = {
    "1": "1 – Ativo",
    "2": "2 – Passivo e Patrimônio Social",
    "3": "3 – Receitas",
    "4": "4 – Despesas",
    "5": "5 – Compensação",
}


@dataclass
class Filtro:
    sql: str = ""
    params: dict = field(default_factory=dict)
    resumo: list = field(default_factory=list)

    def __add__(self, outro: "Filtro") -> "Filtro":
        return Filtro(self.sql + outro.sql, {**self.params, **outro.params}, self.resumo + outro.resumo)


def _lista_texto(valores, limite=6):
    valores = list(valores)
    if len(valores) <= limite:
        return ", ".join(valores)
    return ", ".join(valores[:limite]) + f" e mais {len(valores) - limite}"


def _prefixos(texto: str) -> list[str]:
    """'8, 61' -> ['8', '61']"""
    return [p.strip() for p in texto.replace(";", ",").split(",") if p.strip()]


# ---------------------------------------------------------------------------
# Conta
# ---------------------------------------------------------------------------
def contas(chave: str, grupos_padrao=None, mostrar_grupo=True) -> Filtro:
    df = db.contas()
    nomes = dict(zip(df["contabusinesskey"], df["contacod"] + " – " + df["contanome_br"].fillna(""), strict=False))
    c1, c2 = st.columns([3, 2])
    with c1:
        escolhidas = st.multiselect(
            "Contas",
            list(nomes),
            key=f"{chave}_contas",
            format_func=lambda k: nomes.get(k, k),
            placeholder="Todas as contas (digite código ou nome para buscar)",
        )
    with c2:
        grupos = (
            st.multiselect(
                "Grupo de contas",
                list(GRUPOS_CONTA),
                default=grupos_padrao or [],
                key=f"{chave}_grupos",
                format_func=GRUPOS_CONTA.get,
                placeholder="Todos os grupos",
            )
            if mostrar_grupo
            else []
        )
    c3, c4, c5 = st.columns([2, 2, 1.4])
    with c3:
        prefixo = st.text_input(
            "Código da conta começa com", key=f"{chave}_cprefixo", placeholder="Ex.: 4122 ou 41, 42"
        )
    with c4:
        descricao = st.text_input("Descrição da conta contém", key=f"{chave}_cdesc", placeholder="Ex.: energia")
    with c5:
        st.write("")
        filhas = st.checkbox(
            "Incluir contas abaixo",
            value=True,
            key=f"{chave}_cfilhas",
            help="Ao escolher uma conta sintética, inclui todas as contas abaixo dela.",
        )

    f = Filtro()
    if escolhidas:
        if filhas:
            f.sql += """ AND (f.contabusinesskey = ANY(:contas_sel) OR f.contabusinesskey IN (
                SELECT contabusinesskey FROM contabil.bridgeconta WHERE contabusinesskeyreference = ANY(:contas_sel)))"""
        else:
            f.sql += " AND f.contabusinesskey = ANY(:contas_sel)"
        f.params["contas_sel"] = escolhidas
        f.resumo.append(
            "Contas: "
            + _lista_texto(nomes[k].split(" – ")[0] for k in escolhidas)
            + (" (com as contas abaixo)" if filhas else "")
        )
    if grupos:
        f.sql += " AND LEFT(f.contacod, 1) = ANY(:grupos_sel)"
        f.params["grupos_sel"] = grupos
        f.resumo.append("Grupo: " + ", ".join(GRUPOS_CONTA[g] for g in grupos))
    pref = _prefixos(prefixo)
    if pref:
        f.sql += " AND f.contacod LIKE ANY(:conta_pref)"
        f.params["conta_pref"] = [p + "%" for p in pref]
        f.resumo.append("Conta começa com " + " ou ".join(pref))
    if descricao.strip():
        f.sql += """ AND f.contabusinesskey IN (SELECT contabusinesskey FROM contabil.dimconta
                    WHERE contanome_br ILIKE :conta_desc)"""
        f.params["conta_desc"] = f"%{descricao.strip()}%"
        f.resumo.append(f'Descrição da conta contém "{descricao.strip()}"')
    return f


# ---------------------------------------------------------------------------
# Departamento
# ---------------------------------------------------------------------------
def departamentos(chave: str, entidade: str) -> Filtro:
    df = db.departamentos(entidade)
    nomes = dict(
        zip(
            df["departamentobusinesskey"],
            df["departamentocod"] + " – " + df["departamentonome_br"].fillna(""),
            strict=False,
        )
    )
    codigos = dict(zip(df["departamentobusinesskey"], df["departamentocod"], strict=False))
    c1, c2 = st.columns([3, 2])
    with c1:
        incluir = st.multiselect(
            "Departamentos",
            list(nomes),
            key=f"{chave}_dsel",
            format_func=lambda k: nomes.get(k, k),
            placeholder="Todos os departamentos (digite código ou nome)",
        )
    with c2:
        excluir = st.multiselect(
            "Excluir departamentos",
            list(nomes),
            key=f"{chave}_dexc",
            format_func=lambda k: nomes.get(k, k),
            placeholder="Nenhum",
        )
    c3, c4, c5 = st.columns([2, 2, 1.4])
    with c3:
        prefixo = st.text_input(
            "Código do departamento começa com",
            key=f"{chave}_dprefixo",
            placeholder=config.EXEMPLO_PREFIXO_DEPARTAMENTO,
        )
    with c4:
        nome = st.text_input("Nome do departamento contém", key=f"{chave}_dnome", placeholder="Ex.: teologia")
    with c5:
        st.write("")
        filhos = st.checkbox(
            "Incluir subordinados",
            value=True,
            key=f"{chave}_dfilhos",
            help="Ao escolher um departamento, inclui os que estão abaixo dele.",
        )

    f = Filtro()
    if incluir:
        if filhos:
            f.sql += """ AND (f.departamentobusinesskey = ANY(:dep_sel) OR f.departamentobusinesskey IN (
                SELECT departamentobusinesskey FROM contabil.bridgedepartamento
                WHERE departamentobusinesskeyreference = ANY(:dep_sel)))"""
        else:
            f.sql += " AND f.departamentobusinesskey = ANY(:dep_sel)"
        f.params["dep_sel"] = incluir
        f.resumo.append(
            "Departamentos: " + _lista_texto(codigos[k] for k in incluir) + (" (com subordinados)" if filhos else "")
        )
    pref = _prefixos(prefixo)
    if pref:
        f.sql += " AND f.departamentocod LIKE ANY(:dep_pref)"
        f.params["dep_pref"] = [p + "%" for p in pref]
        f.resumo.append("Departamento começa com " + " ou ".join(pref))
    if excluir:
        f.sql += " AND f.departamentobusinesskey <> ALL(:dep_exc)"
        f.params["dep_exc"] = excluir
        f.resumo.append("Exceto departamentos " + _lista_texto(codigos[k] for k in excluir))
    if nome.strip():
        f.sql += """ AND f.departamentobusinesskey IN (SELECT departamentobusinesskey FROM contabil.dimdepartamento
                    WHERE departamentonome_br ILIKE :dep_nome)"""
        f.params["dep_nome"] = f"%{nome.strip()}%"
        f.resumo.append(f'Nome do departamento contém "{nome.strip()}"')
    return f


# ---------------------------------------------------------------------------
# Fundo, restrição, subconta
# ---------------------------------------------------------------------------
def fundo_restricao(chave: str, subconta=True) -> Filtro:
    fu, rs = db.fundos(), db.restricoes()
    nfu = dict(zip(fu["fundocod"], fu["fundocod"] + " – " + fu["fundonome_br"].fillna(""), strict=False))
    nrs = dict(zip(rs["restricaocod"], rs["restricaocod"] + " – " + rs["restricaonome_br"].fillna(""), strict=False))
    cols = st.columns(3 if subconta else 2)
    with cols[0]:
        fundos = st.multiselect(
            "Fundos",
            list(nfu),
            key=f"{chave}_fundos",
            format_func=lambda k: nfu.get(k, k),
            placeholder="Todos os fundos",
        )
    with cols[1]:
        restr = st.multiselect(
            "Restrições",
            list(nrs),
            key=f"{chave}_restr",
            format_func=lambda k: nrs.get(k, k),
            placeholder="Todas as restrições",
        )
    sub = ""
    if subconta:
        with cols[2]:
            sub = st.text_input("Subconta", key=f"{chave}_sub", placeholder="Código exato")
    f = Filtro()
    if fundos:
        f.sql += " AND f.fundocod = ANY(:fundos_sel)"
        f.params["fundos_sel"] = fundos
        f.resumo.append("Fundos: " + _lista_texto(fundos))
    if restr:
        f.sql += " AND f.restricaocod = ANY(:restr_sel)"
        f.params["restr_sel"] = restr
        f.resumo.append("Restrições: " + _lista_texto(restr))
    if sub.strip():
        f.sql += " AND f.subcontacod = :subconta"
        f.params["subconta"] = sub.strip()
        f.resumo.append(f"Subconta {sub.strip()}")
    return f


# ---------------------------------------------------------------------------
# Lançamentos (só para o razão)
# ---------------------------------------------------------------------------
def lancamentos(chave: str, entidade: str) -> Filtro:
    tl = db.tipos_lote()
    ntl = dict(zip(tl["tipolote"], tl["tipolote"] + " – " + tl["tipolotedescricao"].fillna(""), strict=False))
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        tipos = st.multiselect(
            "Tipos de lote",
            list(ntl),
            key=f"{chave}_tl",
            format_func=lambda k: ntl.get(k, k),
            placeholder="Todos os tipos",
        )
    with c2:
        lote = st.text_input("Número do lote", key=f"{chave}_lote")
    with c3:
        natureza = st.selectbox("Débito ou crédito", ["Todos", "Só débitos", "Só créditos"], key=f"{chave}_nat")
    c4, c5, c6 = st.columns([2, 1, 1])
    with c4:
        texto = st.text_input(
            "Histórico ou comentário contém",
            key=f"{chave}_hist",
            placeholder="Ex.: energia, nome do fornecedor, número da nota",
        )
    with c5:
        vmin = st.number_input(
            "Valor mínimo (absoluto)", min_value=0.0, value=0.0, step=100.0, key=f"{chave}_vmin", format="%.2f"
        )
    with c6:
        vmax = st.number_input(
            "Valor máximo (absoluto)",
            min_value=0.0,
            value=0.0,
            step=100.0,
            key=f"{chave}_vmax",
            format="%.2f",
            help="Deixe 0 para não limitar.",
        )
    usuarios = db.usuarios_lote(entidade)
    c7, c8 = st.columns(2)
    with c7:
        criado = st.multiselect("Lote criado por", usuarios, key=f"{chave}_criado", placeholder="Qualquer usuário")
    with c8:
        assinado = st.text_input("Lote assinado por contém", key=f"{chave}_assin", placeholder="Ex.: joao")

    f = Filtro()
    if tipos:
        f.sql += " AND f.tipolote = ANY(:tipos_sel)"
        f.params["tipos_sel"] = tipos
        f.resumo.append("Tipos de lote: " + _lista_texto(tipos))
    if lote.strip():
        f.sql += " AND f.numerolote = :lote"
        f.params["lote"] = lote.strip()
        f.resumo.append(f"Lote {lote.strip()}")
    if natureza == "Só débitos":
        f.sql += " AND f.valor > 0"
        f.resumo.append("Só débitos")
    elif natureza == "Só créditos":
        f.sql += " AND f.valor < 0"
        f.resumo.append("Só créditos")
    if texto.strip():
        f.sql += " AND (f.historico ILIKE :hist OR f.comentario ILIKE :hist)"
        f.params["hist"] = f"%{texto.strip()}%"
        f.resumo.append(f'Histórico contém "{texto.strip()}"')
    if vmin > 0:
        f.sql += " AND ABS(f.valor) >= :vmin"
        f.params["vmin"] = vmin
        f.resumo.append(f"Valor a partir de {vmin:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
    if vmax > 0:
        f.sql += " AND ABS(f.valor) <= :vmax"
        f.params["vmax"] = vmax
        f.resumo.append(f"Valor até {vmax:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
    if criado:
        f.sql += " AND f.lotecriadopor = ANY(:criado)"
        f.params["criado"] = criado
        f.resumo.append("Criado por " + _lista_texto(criado, 3))
    if assinado.strip():
        f.sql += " AND f.loteassinadopor ILIKE :assinado"
        f.params["assinado"] = f"%{assinado.strip()}%"
        f.resumo.append(f'Assinado por contém "{assinado.strip()}"')
    return f


def mostrar_resumo(filtro: Filtro):
    """Mantida por compatibilidade: os filtros já aparecem no próprio bloco de filtros (tela limpa)."""
    return None
