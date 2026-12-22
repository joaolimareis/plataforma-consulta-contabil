"""Gera .streamlit/secrets.toml a partir das variáveis de ambiente, antes de a plataforma subir.

O login Microsoft só é ligado se MS_CLIENT_ID, MS_CLIENT_SECRET, MS_TENANT_ID e MS_REDIRECT_URI estiverem
preenchidos no .env. Assim nenhum segredo fica em arquivo dentro do repositório.
"""

import json
import os
import secrets
from pathlib import Path

destino = Path(__file__).resolve().parents[1] / ".streamlit" / "secrets.toml"
campos = {
    k: os.environ.get(k, "").strip() for k in ("MS_CLIENT_ID", "MS_CLIENT_SECRET", "MS_TENANT_ID", "MS_REDIRECT_URI")
}

if all(campos.values()):
    cookie = os.environ.get("COOKIE_SECRET", "").strip() or secrets.token_hex(32)
    q = json.dumps  # string TOML básica com escape seguro
    conteudo = (
        "[auth]\n"
        f"redirect_uri = {q(campos['MS_REDIRECT_URI'])}\n"
        f"cookie_secret = {q(cookie)}\n\n"
        "[auth.microsoft]\n"
        f"client_id = {q(campos['MS_CLIENT_ID'])}\n"
        f"client_secret = {q(campos['MS_CLIENT_SECRET'])}\n"
        "server_metadata_url = "
        + q(f"https://login.microsoftonline.com/{campos['MS_TENANT_ID']}/v2.0/.well-known/openid-configuration")
        + "\n"
        'client_kwargs = { prompt = "select_account" }\n'
    )
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(conteudo, encoding="utf-8")
    destino.chmod(0o600)
    print("Login Microsoft: ligado")
else:
    if destino.exists() and os.environ.get("MANTER_SECRETS") != "sim":
        destino.unlink()
    print("Login Microsoft: desligado (preencha MS_* no .env para ligar)")
