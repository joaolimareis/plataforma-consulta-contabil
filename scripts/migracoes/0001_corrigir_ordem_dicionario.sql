-- Correção única (21/12/2026): o dicionário de dados foi gravado com as colunas na ordem errada
-- (tabela criada pelos dados de teste com outra ordem de colunas). Reorganiza os valores.
-- Rodar uma vez:  ./scripts/psql.sh < scripts/migracoes/0001_corrigir_ordem_dicionario.sql
BEGIN;
CREATE TABLE plataforma.dicionario_novo AS
SELECT tabela         AS schema_destino,
       coluna         AS tabela,
       tipo           AS coluna,
       descricao      AS tipo,
       schema_destino AS descricao,
       ordem::integer AS ordem
FROM plataforma.dicionario
WHERE tabela = 'contabil';
DROP TABLE plataforma.dicionario;
ALTER TABLE plataforma.dicionario_novo RENAME TO dicionario;
GRANT SELECT ON plataforma.dicionario TO leitura_plataforma;
COMMIT;
SELECT tabela, coluna, tipo, left(descricao, 50) AS descricao FROM plataforma.dicionario ORDER BY tabela, ordem LIMIT 5;
