-- Versão 0.9.0: a coluna do registro de sincronização passa a ter nome genérico.
-- (A sincronização também faz isso sozinha; este script só adianta para a plataforma não ficar sem a data.)
-- Rodar uma vez:  ./scripts/psql.sh < scripts/migracoes/0002_renomear_coluna_log.sql
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'plataforma'
             AND table_name = 'log_copia' AND column_name = 'aasi_atualizado_em') THEN
    ALTER TABLE plataforma.log_copia RENAME COLUMN aasi_atualizado_em TO origem_atualizado_em;
  END IF;
END $$;
SELECT copiado_em, origem_atualizado_em, status FROM plataforma.log_copia ORDER BY copiado_em DESC LIMIT 1;
