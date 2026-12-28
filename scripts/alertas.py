"""Alertas da plataforma num canal do Teams (webhook do Power Automate / Workflows).

Roda no SERVIDOR (fora do Docker), pelo cron, só com a biblioteca padrão do Python:

    python3 scripts/alertas.py --resumo     # uma vez por dia: como está tudo
    python3 scripts/alertas.py --criticos   # a cada 15 min: só o que precisa de atenção agora

Configuração no .env (nunca no Git):
    TEAMS_WEBHOOK_URL=...          endereço gerado pelo workflow do Teams
    CERTIFICADO_HTTPS=/caminho.crt  (opcional) para avisar quando o certificado estiver para vencer

As mensagens levam só contagens e situações: nenhum e-mail, nome, IP ou valor contábil sai do servidor.
Um mesmo alerta crítico não se repete por 24 horas (registros/alertas_enviados.json).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ESTADO = RAIZ / "registros" / "alertas_enviados.json"
REPETIR_APOS = timedelta(hours=24)
LIMITE_FALHAS_15MIN = 10
LIMITE_DISCO = 90  # % usado
DIAS_CERTIFICADO = 15
HORAS_SEM_CARGA = 72


# ---------------------------------------------------------------------------
# Coleta (cada função devolve dados simples; as regras ficam em avaliar())
# ---------------------------------------------------------------------------
def ler_env() -> dict:
    valores = {}
    arquivo = RAIZ / ".env"
    if arquivo.exists():
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                chave, valor = linha.split("=", 1)
                valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return {**valores, **{k: v for k, v in os.environ.items() if k in valores or k.startswith("TEAMS_")}}


def sql(env: dict, consulta: str) -> list[list[str]]:
    """Consulta no banco pelo container (psql), sem expor senha na linha de comando."""
    comando = [
        "docker", "compose", "exec", "-T", "banco", "psql", "-At", "-F", "\t",
        "-U", env.get("BANCO_ADMIN", "postgres"), "-d", env.get("BANCO_NOME", "postgres"), "-c", consulta,
    ]  # fmt: skip
    saida = subprocess.run(comando, cwd=RAIZ, capture_output=True, text=True, timeout=60, check=True).stdout
    return [linha.split("\t") for linha in saida.splitlines() if linha]


def coletar(env: dict) -> dict:
    dados: dict = {"erros_coleta": []}

    def tentar(nome, funcao):
        try:
            dados[nome] = funcao()
        except Exception as e:  # um item que falha não impede os outros
            dados[nome] = None
            dados["erros_coleta"].append(f"{nome}: {type(e).__name__}")

    tentar(
        "acessos",
        lambda: dict(
            sql(
                env,
                """SELECT 'falhas_24h', COUNT(*) FROM acesso.registro
                       WHERE evento = 'falha_login' AND quando > now() - interval '24 hours'
                   UNION ALL SELECT 'falhas_15min', COUNT(*) FROM acesso.registro
                       WHERE evento = 'falha_login' AND quando > now() - interval '15 minutes'
                   UNION ALL SELECT 'bloqueios_24h', COUNT(*) FROM acesso.registro
                       WHERE evento = 'falha_login' AND detalhe LIKE '%bloqueado%' AND quando > now() - interval '24 hours'
                   UNION ALL SELECT 'logins_24h', COUNT(*) FROM acesso.registro
                       WHERE evento = 'login' AND quando > now() - interval '24 hours'
                   UNION ALL SELECT 'exportacoes_24h', COUNT(*) FROM acesso.registro
                       WHERE evento = 'exportacao' AND quando > now() - interval '24 hours'
                   UNION ALL SELECT 'admin_alterado_15min', COUNT(*) FROM acesso.registro
                       WHERE evento = 'usuario_salvo' AND detalhe LIKE '%(admin,%'
                         AND quando > now() - interval '15 minutes'
                   UNION ALL SELECT 'admins_ativos', COUNT(*) FROM acesso.usuarios WHERE perfil = 'admin' AND ativo""",
            )
        ),
    )
    tentar(
        "carga",
        lambda: (
            sql(
                env,
                """SELECT status, to_char(copiado_em, 'YYYY-MM-DD HH24:MI'),
                          EXTRACT(EPOCH FROM now() - (SELECT MAX(copiado_em) FROM plataforma.log_copia
                                                      WHERE status = 'OK'))::int / 3600
                   FROM plataforma.log_copia ORDER BY copiado_em DESC LIMIT 1""",
            )
            or [[None, None, None]]
        )[0],
    )
    tentar("containers", lambda: _containers())
    tentar("disco", lambda: _disco())
    tentar("certificado", lambda: _dias_certificado(env.get("CERTIFICADO_HTTPS", "")))
    tentar("saude", lambda: _saude(env))
    return dados


def _containers() -> dict:
    saida = subprocess.run(
        ["docker", "compose", "ps", "--format", "{{.Service}}\t{{.State}}"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    ).stdout
    return dict(linha.split("\t", 1) for linha in saida.splitlines() if "\t" in linha)


def _disco() -> int:
    uso = shutil.disk_usage(RAIZ)
    return round(uso.used / uso.total * 100)


def _dias_certificado(caminho: str) -> int | None:
    if not caminho or not Path(caminho).exists():
        return None
    saida = subprocess.run(
        ["openssl", "x509", "-enddate", "-noout", "-in", caminho],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    ).stdout.strip()
    fim = datetime.strptime(saida.split("=", 1)[1], "%b %d %H:%M:%S %Y %Z")
    return (fim - datetime.utcnow()).days


def _saude(env: dict) -> bool:
    porta = env.get("PORTA_PLATAFORMA", "127.0.0.1:8501").split(":")[-1]
    with urllib.request.urlopen(f"http://127.0.0.1:{porta}/_stcore/health", timeout=10) as r:
        return r.status == 200


# ---------------------------------------------------------------------------
# Regras
# ---------------------------------------------------------------------------
def avaliar(d: dict) -> list[tuple[str, str]]:
    """Lista de (código, texto) dos problemas críticos encontrados."""
    problemas = []
    a = {k: int(v) for k, v in (d.get("acessos") or {}).items()}
    if a.get("falhas_15min", 0) >= LIMITE_FALHAS_15MIN:
        problemas.append(("falhas_login", f"{a['falhas_15min']} tentativas de login erradas nos últimos 15 minutos."))
    if a.get("admin_alterado_15min", 0):
        problemas.append(("admin_alterado", "Um usuário administrador foi criado ou alterado. Confira se foi você."))
    if d.get("acessos") is not None and a.get("admins_ativos", 1) == 0:
        problemas.append(("sem_admin", "Nenhum administrador ativo."))
    carga = d.get("carga")
    horas = int(carga[2]) if carga and carga[2] not in (None, "") else None
    if carga and carga[0] == "LOGIN_VENCIDO":
        problemas.append(("login_databricks", "O login salvo do Databricks venceu: a carga diária parou."))
    elif carga and carga[0] == "ERRO":
        problemas.append(("carga_falhou", f"A última carga falhou ({carga[1]}). Veja /var/log/plataforma-sync.log."))
    elif horas is not None and horas >= HORAS_SEM_CARGA:
        # "AGUARDANDO" = a origem não atualizou (feriado, atraso da IATEC): só avisa se durar muito
        problemas.append(("sem_carga", f"A origem não atualiza há {horas} horas (última carga com sucesso)."))
    for servico in ("banco", "plataforma"):
        estado = (d.get("containers") or {}).get(servico)
        if d.get("containers") is not None and estado != "running":
            problemas.append((f"container_{servico}", f"O serviço {servico} não está rodando ({estado or 'ausente'})."))
    if d.get("saude") is None and "saude" in " ".join(d.get("erros_coleta", [])):
        problemas.append(("fora_do_ar", "A plataforma não respondeu no servidor."))
    if d.get("disco") is not None and d["disco"] >= LIMITE_DISCO:
        problemas.append(("disco", f"Disco do servidor com {d['disco']}% ocupado."))
    if d.get("certificado") is not None and d["certificado"] < DIAS_CERTIFICADO:
        problemas.append(("certificado", f"O certificado HTTPS vence em {d['certificado']} dias."))
    return problemas


def texto_resumo(d: dict, problemas: list[tuple[str, str]]) -> str:
    a = d.get("acessos") or {}
    carga = d.get("carga") or [None, None, None]
    linhas = [
        "**Plataforma contábil: resumo do dia**",
        f"Última carga: {carga[0] or '?'} em {carga[1] or '?'}",
        f"Logins (24h): {a.get('logins_24h', '?')} · tentativas erradas: {a.get('falhas_24h', '?')} · "
        f"bloqueios: {a.get('bloqueios_24h', '?')} · exportações: {a.get('exportacoes_24h', '?')}",
        f"Serviços: {', '.join(f'{k} {v}' for k, v in (d.get('containers') or {}).items()) or '?'}",
        f"Disco: {d.get('disco', '?')}% usado"
        + (f" · certificado vence em {d['certificado']} dias" if d.get("certificado") is not None else ""),
    ]
    linhas.append("Atenção: " + " ".join(t for _, t in problemas) if problemas else "Nenhum problema encontrado.")
    if d.get("erros_coleta"):
        linhas.append("Não foi possível verificar: " + ", ".join(d["erros_coleta"]))
    return "\n\n".join(linhas)


# ---------------------------------------------------------------------------
# Envio
# ---------------------------------------------------------------------------
def cartao_teams(texto: str) -> dict:
    """Mensagem no formato que o workflow "Postar em um canal quando receber uma solicitação de webhook" aceita."""
    return {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "type": "AdaptiveCard",
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "version": "1.4",
                    "body": [{"type": "TextBlock", "text": texto, "wrap": True}],
                },
            }
        ],
    }


def enviar(url: str, texto: str):
    if not url.startswith("https://"):
        raise SystemExit("TEAMS_WEBHOOK_URL ausente ou inválido no .env")
    pedido = urllib.request.Request(
        url, data=json.dumps(cartao_teams(texto)).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(pedido, timeout=20) as r:
        if r.status >= 300:
            raise RuntimeError(f"Teams respondeu {r.status}")


def novos(problemas, estado: dict, agora: datetime) -> list[tuple[str, str]]:
    """Problemas ainda não avisados nas últimas 24 horas."""
    saida = []
    for codigo, texto in problemas:
        ultimo = estado.get(codigo)
        if not ultimo or agora - datetime.fromisoformat(ultimo) >= REPETIR_APOS:
            saida.append((codigo, texto))
    return saida


def main():
    modo = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    grupo = modo.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--resumo", action="store_true")
    grupo.add_argument("--criticos", action="store_true")
    grupo.add_argument("--teste", action="store_true", help="manda uma mensagem de teste")
    args = modo.parse_args()

    env = ler_env()
    url = env.get("TEAMS_WEBHOOK_URL", "")
    if args.teste:
        enviar(url, "Teste de alerta da plataforma contábil: a ligação com o Teams funciona.")
        print("Mensagem de teste enviada.")
        return
    dados = coletar(env)
    problemas = avaliar(dados)
    if args.resumo:
        enviar(url, texto_resumo(dados, problemas))
        print(f"{datetime.now():%Y-%m-%d %H:%M} resumo enviado ({len(problemas)} problema(s)).")
        return
    estado = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    agora = datetime.now()
    avisar = novos(problemas, estado, agora)
    if avisar:
        enviar(url, "**Alerta da plataforma contábil**\n\n" + "\n\n".join(t for _, t in avisar))
        estado.update({c: agora.isoformat() for c, _ in avisar})
        ESTADO.parent.mkdir(exist_ok=True)
        ESTADO.write_text(json.dumps(estado))
    print(f"{agora:%Y-%m-%d %H:%M} críticos: {len(problemas)}, enviados: {len(avisar)}.")


if __name__ == "__main__":
    sys.exit(main())
