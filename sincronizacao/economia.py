"""Economia de consultas no Databricks.

1. Catálogo: antes de ligar o SQL Warehouse, pergunta à API do catálogo (Unity Catalog) quando a tabela
   de controle da origem mudou pela última vez. Essa pergunta não usa o Warehouse.
2. Confiança: a data do catálogo só passa a decidir sozinha depois de a plataforma observar, em algumas
   cargas, que ela muda sempre que a origem atualiza (cada conferência feita pelo Warehouse vira uma
   observação). Até lá, ou se algo não bater, a conferência continua pelo Warehouse, como antes.
3. Segurança: mesmo confiando no catálogo, a cada 48 horas a origem é conferida pelo Warehouse, e depois
   de uma carga que falhou o catálogo não decide.
"""

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

log = logging.getLogger("sincronizar")

CLIENTE_OAUTH = "databricks-sql-python"  # o mesmo cliente que o conector usa no login pelo navegador
CONFERENCIA_OBRIGATORIA = timedelta(hours=48)
MIN_OBSERVACOES = 3  # pares de observações consecutivas
MIN_MUDANCAS = 2  # atualizações da origem vistas pelo catálogo


@dataclass
class Observacao:
    verificado_em: datetime
    catalogo_em: datetime
    origem_em: datetime


# ---------------------------------------------------------------------------
# Regras (sem rede nem banco: testadas diretamente)
# ---------------------------------------------------------------------------
def catalogo_confiavel(observacoes: list[Observacao]) -> bool:
    """O catálogo é confiável quando, nas observações recentes, toda atualização da origem também mudou a
    data do catálogo. O erro perigoso é o catálogo ficar parado com a origem atualizada (a carga pularia
    dado novo); por isso basta UMA falha dessas para não confiar."""
    pares = list(zip(observacoes, observacoes[1:], strict=False))
    if len(pares) < MIN_OBSERVACOES:
        return False
    mudancas = 0
    for antes, depois in pares:
        if depois.origem_em != antes.origem_em:
            mudancas += 1
            if depois.catalogo_em <= antes.catalogo_em:
                return False
    return mudancas >= MIN_MUDANCAS


def pode_pular(observacoes: list[Observacao], catalogo_agora, ultimo_status, agora: datetime) -> bool:
    """True = a origem não mudou desde a última conferência; dá para encerrar sem ligar o Warehouse."""
    if catalogo_agora is None or not observacoes:
        return False
    if ultimo_status in ("ERRO", "LOGIN_VENCIDO"):  # a última carga falhou: o que mudou pode não estar aqui
        return False
    if not catalogo_confiavel(observacoes):
        return False
    ultima = observacoes[-1]
    if agora - ultima.verificado_em > CONFERENCIA_OBRIGATORIA:
        return False
    return catalogo_agora <= ultima.catalogo_em


# ---------------------------------------------------------------------------
# Observações guardadas no banco
# ---------------------------------------------------------------------------
def _preparar(pg):
    with pg.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS plataforma.observacao_catalogo (
                verificado_em timestamp NOT NULL, catalogo_em timestamp NOT NULL, origem_em timestamp NOT NULL)
        """)
    pg.commit()


def ler_observacoes(pg, limite: int = 8) -> list[Observacao]:
    _preparar(pg)
    with pg.cursor() as cur:
        cur.execute(
            "SELECT verificado_em, catalogo_em, origem_em FROM plataforma.observacao_catalogo "
            "ORDER BY verificado_em DESC LIMIT %s",
            (limite,),
        )
        linhas = cur.fetchall()
    pg.commit()
    return [Observacao(*linha) for linha in reversed(linhas)]


def observar(pg, catalogo_em, origem_em, agora: datetime):
    """Guarda o que o catálogo dizia quando o Warehouse conferiu a origem."""
    if catalogo_em is None or origem_em is None:
        return
    _preparar(pg)
    with pg.cursor() as cur:
        cur.execute(
            "INSERT INTO plataforma.observacao_catalogo (verificado_em, catalogo_em, origem_em) VALUES (%s, %s, %s)",
            (agora, catalogo_em, origem_em),
        )
        cur.execute(
            "DELETE FROM plataforma.observacao_catalogo WHERE verificado_em < %s", (agora - timedelta(days=60),)
        )
    pg.commit()


# ---------------------------------------------------------------------------
# API do catálogo (não usa o SQL Warehouse)
# ---------------------------------------------------------------------------
def _host() -> str:
    return os.environ["DATABRICKS_HOST"].replace("https://", "").strip("/")


def _pedir(url: str, token: str | None = None, dados: dict | None = None, timeout: int = 20) -> dict:
    corpo = urllib.parse.urlencode(dados).encode() if dados else None
    pedido = urllib.request.Request(url, data=corpo)
    if token:
        pedido.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
        return json.loads(resposta.read().decode())


def _salvar_login(arquivo: Path, hostname: str, access_token: str, refresh_token: str):
    """Mesmo formato e mesma proteção do login salvo pela carga (arquivo 0600, troca atômica)."""
    temporario = arquivo.with_suffix(".tmp")
    fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(
            {
                "hostname": hostname,
                "access_token": access_token,
                "refresh_token": refresh_token,
                "salvo_em": datetime.now(UTC).isoformat(timespec="seconds"),
            },
            f,
        )
    os.replace(temporario, arquivo)


def _token(arquivo_login: str, renovar: bool = False) -> str | None:
    """Token de acesso pela mesma credencial da carga: token, usuário de serviço ou login salvo."""
    token = os.environ.get("DATABRICKS_TOKEN", "").strip()
    if token and not token.startswith("dapixxxx"):
        return token
    if os.environ.get("DATABRICKS_CLIENT_ID", "").strip():
        from databricks.sdk.core import Config

        cfg = Config(
            host=f"https://{_host()}",
            client_id=os.environ["DATABRICKS_CLIENT_ID"],
            client_secret=os.environ["DATABRICKS_CLIENT_SECRET"],
        )
        return cfg.authenticate()["Authorization"].split(" ", 1)[1]
    arquivo = Path(arquivo_login)
    if not arquivo.exists():
        return None
    dados = json.loads(arquivo.read_text())
    if dados.get("hostname") != _host():
        return None
    if not renovar:
        return dados["access_token"]
    novo = _pedir(
        f"https://{_host()}/oidc/v1/token",
        dados={"grant_type": "refresh_token", "refresh_token": dados["refresh_token"], "client_id": CLIENTE_OAUTH},
    )
    _salvar_login(arquivo, dados["hostname"], novo["access_token"], novo.get("refresh_token", dados["refresh_token"]))
    return novo["access_token"]


def data_no_catalogo(tabela: str, arquivo_login: str) -> datetime | None:
    """Quando a tabela mudou pela última vez, segundo o catálogo. None se não der para saber
    (sem credencial, sem permissão, tabela fora do Unity Catalog): aí a conferência é pelo Warehouse."""
    nome = urllib.parse.quote(tabela.replace("`", ""), safe="")
    try:
        url = f"https://{_host()}/api/2.1/unity-catalog/tables/{nome}"
        token = _token(arquivo_login)
        if not token:
            return None
        try:
            info = _pedir(url, token)
        except urllib.error.HTTPError as e:
            if e.code not in (401, 403):
                raise
            token = _token(arquivo_login, renovar=True)  # token vencido: renova e tenta uma vez
            info = _pedir(url, token)
        valor = info.get("updated_at")
        if not valor:
            return None
        return datetime.fromtimestamp(int(valor) / 1000, UTC).replace(tzinfo=None)
    except Exception as e:  # nunca impede a carga: só perde a economia desta vez
        log.info(
            "Catálogo do Databricks não consultado (%s): a origem será conferida pelo Warehouse.", type(e).__name__
        )
        return None
