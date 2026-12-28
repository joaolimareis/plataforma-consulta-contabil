"""Configuração da instituição.

Tudo o que é específico de uma instituição (nome, entidades, origem dos dados,
regras de negócio do assistente) fica em config/instituicao.toml, arquivo que
NÃO vai para o Git. Sem ele, vale config/instituicao.exemplo.toml (dados fictícios),
o que permite rodar e testar o projeto em qualquer máquina.

Variáveis de ambiente têm prioridade sobre o arquivo:
  CONFIG_INSTITUICAO    caminho de outro arquivo de configuração
  ENTIDADES_PERMITIDAS  lista separada por vírgula (ex.: 1001,1002)
"""

import os
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
_PADRAO = RAIZ / "config" / "instituicao.toml"
_EXEMPLO = RAIZ / "config" / "instituicao.exemplo.toml"


def _carregar() -> tuple[dict, Path]:
    caminho = Path(os.environ.get("CONFIG_INSTITUICAO", _PADRAO))
    if not caminho.exists():
        caminho = _EXEMPLO
    with open(caminho, "rb") as f:
        return tomllib.load(f), caminho


_cfg, ARQUIVO = _carregar()
USANDO_EXEMPLO = ARQUIVO == _EXEMPLO

# Instituição e sistema
_inst = _cfg.get("instituicao", {})
SIGLA: str = _inst.get("sigla", "INSTITUIÇÃO")
NOME: str = _inst.get("nome", "Instituição")
SISTEMA: str = _inst.get("sistema", "Consulta Contábil")
SISTEMA_ORIGEM: str = _inst.get("sistema_origem", "sistema contábil")

# Entidades que a plataforma mostra e que o assistente pode consultar
_env_ents = os.environ.get("ENTIDADES_PERMITIDAS", "").strip()
ENTIDADES_PERMITIDAS: list[str] = (
    [e.strip() for e in _env_ents.split(",") if e.strip()]
    if _env_ents
    else [str(e) for e in _cfg.get("entidades", {}).get("permitidas", [])]
)

# Sincronização (origem no Databricks -> schema no PostgreSQL)
_sinc = _cfg.get("sincronizacao", {})
ORIGENS: dict[str, str] = dict(_sinc.get("origens", {}))
TABELA_CONTROLE: str = _sinc.get("tabela_controle", "")
IGNORAR: set[str] = set(_sinc.get("ignorar", []))
MAX_LINHAS_POR_TABELA: int = int(
    os.environ.get("MAX_LINHAS_POR_TABELA", _sinc.get("max_linhas_por_tabela", 15_000_000))
)
# Economia de consultas no Databricks (0.15)
# Carga incremental: tabela -> coluna de data. Copia só desde 1º de janeiro de (ano atual - anos_incremental);
# o resto vem da cópia anterior. No dia da carga completa, tudo é copiado de novo.
INCREMENTAL: dict[str, str] = {k.lower(): v for k, v in dict(_sinc.get("incremental", {})).items()}
ANOS_INCREMENTAL: int = int(_sinc.get("anos_incremental", 1))
# Dia da semana da carga completa e da revisão da estrutura das tabelas (0 = segunda ... 6 = domingo)
DIA_CARGA_COMPLETA: int = int(_sinc.get("dia_carga_completa", 6))
# Conferir no catálogo do Databricks (sem ligar o SQL Warehouse) se a origem mudou, antes de conectar
CONFERIR_PELO_CATALOGO: bool = bool(_sinc.get("conferir_pelo_catalogo", True))

# Educação básica (sistema acadêmico). Vazio = desligado.
_edu = _cfg.get("educacao", {})
EDUCACAO_ORIGEM: str = _edu.get("origem", "").strip()
EDUCACAO_DESTINO: str = _edu.get("destino", "educacao")

# Interface
_ui = _cfg.get("interface", {})
EXEMPLO_PREFIXO_DEPARTAMENTO: str = _ui.get("exemplo_prefixo_departamento", "Ex.: 8 ou 61, 62")

# Controle de acesso
_acesso = _cfg.get("acesso", {})
DOMINIOS_MICROSOFT: list[str] = [d.lower() for d in _acesso.get("dominios_microsoft", [])]
LOGIN_SENHA: bool = bool(_acesso.get("login_senha", True))
# Quanto tempo a TV (usuário de perfil "tela") fica logada antes de pedir a senha de novo
SESSAO_TELA_HORAS: int = int(_acesso.get("sessao_tela_horas", 24))

# Assistente de consultas
_ia = _cfg.get("ia", {})
REGRAS_IA: str = _ia.get("regras_extras", "").strip()
EXEMPLOS_IA: list[str] = list(_ia.get("exemplos", []))
