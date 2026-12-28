"""Pedido de carga: o administrador pede dados novos e o servidor atende em até 5 minutos.

A plataforma não roda a carga ela mesma (ela não tem acesso ao Databricks nem ao Docker):
só grava o pedido em acesso.pedidos_carga. No servidor, scripts/atender_pedidos.sh (cron a
cada 5 minutos) vê o pedido e roda a mesma sincronização da madrugada.
"""

from datetime import datetime, timedelta

from core import auth

ESPERA_ENTRE_PEDIDOS = timedelta(hours=2)  # cada carga leva ~10 min e usa o SQL Warehouse da origem


def disponivel() -> bool:
    try:
        r = auth._executar("SELECT to_regclass('acesso.pedidos_carga') IS NOT NULL AS ok", retorno=True)
        return bool(r[0]["ok"])
    except Exception:
        return False


def ultimo() -> dict | None:
    r = auth._executar(
        "SELECT id, pedido_em, pedido_por, situacao, iniciado_em, concluido_em, mensagem "
        "FROM acesso.pedidos_carga ORDER BY id DESC LIMIT 1",
        retorno=True,
    )
    return dict(r[0]) if r else None


def pedir(email: str) -> str | None:
    """Registra o pedido. Devolve None se deu certo, ou o motivo de não ter registrado."""
    u = ultimo()
    if u and u["situacao"] in ("pendente", "em andamento"):
        return "Já existe uma carga pedida ou em andamento."
    if u and u["situacao"] == "concluido" and u["concluido_em"]:
        espera = u["concluido_em"] + ESPERA_ENTRE_PEDIDOS - datetime.now()
        if espera > timedelta(0):
            minutos = int(espera.total_seconds() // 60) + 1
            return f"A última carga terminou há pouco. Peça de novo em {minutos} min."
    auth._executar("INSERT INTO acesso.pedidos_carga (pedido_por) VALUES (:e)", {"e": email})
    auth.registrar(email, "pedido_carga", "buscar dados novos")
    return None


def descricao(u: dict | None) -> str:
    """Frase curta sobre o último pedido, para mostrar na tela. Pedidos cancelados ou terminados há mais
    de 24 horas não aparecem (não é notícia)."""
    if not u:
        return ""
    quando = f"{u['pedido_em']:%d/%m às %H:%M}"
    if u["situacao"] == "pendente":
        return f"Carga pedida em {quando}. Começa em até 5 minutos."
    if u["situacao"] == "em andamento":
        return f"Carga em andamento desde {u['iniciado_em']:%H:%M}. Leva alguns minutos."
    fim = u.get("concluido_em")
    if u["situacao"] == "cancelado" or not fim or datetime.now() - fim > timedelta(hours=24):
        return ""
    if u["situacao"] == "erro":
        return f"A carga pedida em {quando} falhou: {u['mensagem'] or 'veja o log no servidor'}."
    if u.get("mensagem"):
        return f"Pedido de {quando}: {u['mensagem']}"
    return f"Carga pedida em {quando} concluída às {fim:%H:%M}."
