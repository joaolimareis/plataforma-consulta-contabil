"""Regras dos alertas do Teams (sem rede nem Docker: só as decisões e o formato da mensagem)."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alertas  # noqa: E402

TUDO_BEM = {
    "acessos": {"falhas_24h": "2", "falhas_15min": "0", "bloqueios_24h": "0", "logins_24h": "5",
                "exportacoes_24h": "1", "admin_alterado_15min": "0", "admins_ativos": "1"},
    "carga": ["OK", "2026-12-22 05:10", "6"],
    "containers": {"banco": "running", "plataforma": "running"},
    "disco": 40,
    "certificado": 200,
    "saude": True,
    "erros_coleta": [],
}  # fmt: skip


def _com(**mudancas):
    return {**TUDO_BEM, **mudancas}


def test_tudo_bem_nao_gera_alerta():
    assert alertas.avaliar(TUDO_BEM) == []


def test_situacoes_criticas():
    casos = {
        "falhas_login": _com(acessos={**TUDO_BEM["acessos"], "falhas_15min": "12"}),
        "admin_alterado": _com(acessos={**TUDO_BEM["acessos"], "admin_alterado_15min": "1"}),
        "login_databricks": _com(carga=["LOGIN_VENCIDO", "2026-12-22 05:10", "30"]),
        "carga_falhou": _com(carga=["ERRO", "2026-12-22 05:10", "20"]),
        "sem_carga": _com(carga=["AGUARDANDO", "2026-12-22 05:10", "80"]),
        "container_plataforma": _com(containers={"banco": "running", "plataforma": "exited"}),
        "disco": _com(disco=95),
        "certificado": _com(certificado=7),
        "fora_do_ar": _com(saude=None, erros_coleta=["saude: URLError"]),
    }
    for codigo, dados in casos.items():
        assert codigo in [c for c, _ in alertas.avaliar(dados)], codigo


def test_alerta_nao_se_repete_em_24_horas():
    agora = datetime(2026, 12, 22, 10, 0)
    problemas = [("disco", "Disco cheio")]
    assert alertas.novos(problemas, {"disco": (agora - timedelta(hours=2)).isoformat()}, agora) == []
    assert alertas.novos(problemas, {"disco": (agora - timedelta(hours=25)).isoformat()}, agora) == problemas


def test_mensagem_nao_leva_dados_pessoais_e_tem_formato_do_teams():
    texto = alertas.texto_resumo(TUDO_BEM, [])
    assert "@" not in texto and "Nenhum problema" in texto
    cartao = alertas.cartao_teams(texto)
    assert cartao["attachments"][0]["contentType"] == "application/vnd.microsoft.card.adaptive"
    assert cartao["attachments"][0]["content"]["body"][0]["text"] == texto


def test_origem_sem_atualizar_por_pouco_tempo_nao_alerta():
    assert alertas.avaliar(_com(carga=["AGUARDANDO", "2026-12-28 07:00", "30"])) == []
