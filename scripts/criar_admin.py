"""Cria (ou reativa) um administrador da plataforma e mostra uma senha temporária.

Uso no servidor:
  sudo docker compose exec plataforma python scripts/criar_admin.py --email nome@instituicao.edu.br --nome "Nome"

A senha temporária aparece uma única vez e precisa ser trocada no primeiro acesso.
Com --sem-senha, a pessoa entra só pela conta Microsoft.
"""

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.auth import gerar_hash, senha_temporaria  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--email", required=True)
    p.add_argument("--nome", required=True)
    p.add_argument("--sem-senha", action="store_true", help="só login Microsoft")
    a = p.parse_args()

    email = a.email.strip().lower()
    senha = None if a.sem_senha else senha_temporaria()
    url = os.environ.get("POSTGRES_URL_ACESSO") or os.environ["POSTGRES_URL"]
    with create_engine(url).begin() as conn:
        conn.execute(
            text("""
            INSERT INTO acesso.usuarios (email, nome, perfil, metodo, ativo, senha_hash, trocar_senha, criado_por)
            VALUES (:e, :n, 'admin', :m, true, :h, :t, 'criar_admin.py')
            ON CONFLICT (email) DO UPDATE SET nome = :n, perfil = 'admin', metodo = :m, ativo = true,
                senha_hash = COALESCE(:h, acesso.usuarios.senha_hash), trocar_senha = :t, falhas = 0, bloqueado_ate = NULL
            """),
            {
                "e": email,
                "n": a.nome,
                "m": "microsoft" if a.sem_senha else "ambos",
                "h": gerar_hash(senha) if senha else None,
                "t": bool(senha),
            },
        )
        conn.execute(
            text("INSERT INTO acesso.registro (email, evento, detalhe) VALUES (:e, 'admin_criado', 'criar_admin.py')"),
            {"e": email},
        )
    print(f"Administrador pronto: {email}")
    if senha:
        print(f"Senha temporária (aparece só agora; troque no primeiro acesso): {senha}")


if __name__ == "__main__":
    main()
