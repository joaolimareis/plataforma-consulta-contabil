-- Versão 0.15.0: pedidos do botão "Buscar dados novos" podem ser cancelados (expirados ou cancelados
-- à mão) sem aparecer como falha. Rodar uma vez:
--   sh scripts/psql.sh < scripts/migracoes/0006_pedido_cancelado.sql
DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT conname FROM pg_constraint
             WHERE conrelid = 'acesso.pedidos_carga'::regclass AND contype = 'c'
               AND pg_get_constraintdef(oid) LIKE '%situacao%'
    LOOP
        EXECUTE format('ALTER TABLE acesso.pedidos_carga DROP CONSTRAINT %I', r.conname);
    END LOOP;
END $$;

ALTER TABLE acesso.pedidos_carga ADD CONSTRAINT pedidos_carga_situacao_check
    CHECK (situacao IN ('pendente', 'em andamento', 'concluido', 'erro', 'cancelado'));

-- Pedidos antigos cancelados à mão (versão 0.14) passam a contar como cancelados
UPDATE acesso.pedidos_carga SET situacao = 'cancelado'
 WHERE situacao = 'erro' AND mensagem LIKE 'Cancelado%';
