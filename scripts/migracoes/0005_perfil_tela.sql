-- Versão 0.14.1: perfil "tela" (TV do escritório). Só vê os painéis: sem consultas, sem exportação,
-- sem botões de carga. Rodar uma vez:
--   sh scripts/psql.sh < scripts/migracoes/0005_perfil_tela.sql
DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT conname FROM pg_constraint
             WHERE conrelid = 'acesso.usuarios'::regclass AND contype = 'c'
               AND pg_get_constraintdef(oid) LIKE '%perfil%'
    LOOP
        EXECUTE format('ALTER TABLE acesso.usuarios DROP CONSTRAINT %I', r.conname);
    END LOOP;
END $$;

ALTER TABLE acesso.usuarios
    ADD CONSTRAINT usuarios_perfil_check CHECK (perfil IN ('admin', 'usuario', 'tela'));
