-- Versão 0.10.0: controle de acesso (usuários, login e registro de acessos).
-- Cria o schema "acesso" e o usuário de banco "acesso_plataforma", que só enxerga esse schema.
--
-- Rodar uma vez (a senha vem do .env):
--   sh scripts/psql.sh -v senha="$(grep '^SENHA_ACESSO_BANCO=' .env | cut -d= -f2-)" < scripts/migracoes/0003_controle_de_acesso.sql
-- Em instalações novas, roda sozinho na criação do banco (postgres-init/02_controle_de_acesso.sh).

\set ON_ERROR_STOP on

CREATE SCHEMA IF NOT EXISTS acesso;

CREATE TABLE IF NOT EXISTS acesso.usuarios (
    email          text PRIMARY KEY CHECK (email = lower(email)),
    nome           text NOT NULL,
    perfil         text NOT NULL DEFAULT 'usuario' CHECK (perfil IN ('admin', 'usuario')),
    metodo         text NOT NULL DEFAULT 'ambos'   CHECK (metodo IN ('ambos', 'microsoft', 'senha')),
    ativo          boolean NOT NULL DEFAULT true,
    senha_hash     text,
    trocar_senha   boolean NOT NULL DEFAULT false,
    falhas         integer NOT NULL DEFAULT 0,
    bloqueado_ate  timestamp,
    ultimo_acesso  timestamp,
    criado_em      timestamp NOT NULL DEFAULT now(),
    criado_por     text
);

CREATE TABLE IF NOT EXISTS acesso.registro (
    id       bigserial PRIMARY KEY,
    quando   timestamp NOT NULL DEFAULT now(),
    email    text,
    evento   text NOT NULL,
    detalhe  text
);
CREATE INDEX IF NOT EXISTS ix_registro_quando ON acesso.registro (quando DESC);

-- Usuário de banco do controle de acesso (cria ou atualiza a senha)
SELECT format('CREATE ROLE acesso_plataforma LOGIN PASSWORD %L', :'senha')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'acesso_plataforma') \gexec
SELECT format('ALTER ROLE acesso_plataforma PASSWORD %L', :'senha') \gexec
ALTER ROLE acesso_plataforma SET statement_timeout = '15s';

GRANT USAGE ON SCHEMA acesso TO acesso_plataforma;
GRANT SELECT, INSERT, UPDATE, DELETE ON acesso.usuarios TO acesso_plataforma;
GRANT SELECT, INSERT ON acesso.registro TO acesso_plataforma;
GRANT USAGE ON SEQUENCE acesso.registro_id_seq TO acesso_plataforma;

SELECT 'controle de acesso instalado' AS resultado;
