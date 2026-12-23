-- Versão 0.14.0: botão "Buscar dados novos" (pedido de carga feito por um administrador).
-- A plataforma registra o pedido; o servidor (cron a cada 5 minutos) roda a carga e marca o resultado.
--
-- Rodar uma vez:  sh scripts/psql.sh < scripts/migracoes/0004_pedidos_de_carga.sql
-- Em instalações novas, roda sozinho na criação do banco (postgres-init/03_pedidos_de_carga.sh).

\set ON_ERROR_STOP on

CREATE TABLE IF NOT EXISTS acesso.pedidos_carga (
    id            bigserial PRIMARY KEY,
    pedido_em     timestamp NOT NULL DEFAULT now(),
    pedido_por    text NOT NULL,
    situacao      text NOT NULL DEFAULT 'pendente'
                  CHECK (situacao IN ('pendente', 'em andamento', 'concluido', 'erro')),
    iniciado_em   timestamp,
    concluido_em  timestamp,
    mensagem      text
);
CREATE INDEX IF NOT EXISTS ix_pedidos_carga_situacao ON acesso.pedidos_carga (situacao, pedido_em);

-- A plataforma só pede e acompanha; quem atualiza a situação é a sincronização (dono do banco)
GRANT SELECT, INSERT ON acesso.pedidos_carga TO acesso_plataforma;
GRANT USAGE ON SEQUENCE acesso.pedidos_carga_id_seq TO acesso_plataforma;

SELECT 'pedidos de carga instalados' AS resultado;
