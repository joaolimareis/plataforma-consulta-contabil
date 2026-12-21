# Histórico de versões

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e versionamento semântico.

## [0.9.0] - 2026-12-21

Primeira versão organizada para versionamento.

### Adicionado
- Configuração da instituição em `config/instituicao.toml` (fora do Git), com modelo fictício versionado.
- Variáveis `BANCO_NOME` e `BANCO_ADMIN` no `.env`.
- `scripts/exportar_razao.py` (razão completo para Excel, por período, entidades e departamentos).
- `scripts/psql.sh` (atalho para o banco) e `scripts/migracoes/`.
- Testes de unidade e de integração (Databricks simulado), ruff, GitHub Actions e Azure Pipelines.
- Documentação em `docs/`.

### Alterado
- Nomes da instituição, entidades, origens e regras do assistente saíram do código para a configuração.
- Coluna `plataforma.log_copia.aasi_atualizado_em` renomeada para `origem_atualizado_em`
  (a sincronização migra sozinha; ou rode a migração 0002).
- Logotipo das exportações: `assets/logo.png`.

### Migrações
- `0001_corrigir_ordem_dicionario.sql` (só para instalações anteriores a 21/12/2026 que já rodaram a correção: não repetir)
- `0002_renomear_coluna_log.sql`

### Atualizando uma instalação anterior
Antes de `docker compose up`, acrescente ao `.env` os nomes que o banco já usa
(instalações antigas: `BANCO_NOME=aasi` e `BANCO_ADMIN=admin_aasi`) e coloque o
`config/instituicao.toml` da instituição.

## [0.8.0] - 2026-12-21

- Filtros avançados em todas as telas; exportação Excel e PDF no modelo institucional.
- Restrição de entidades; orçado x realizado com sinais alinhados; correção do dicionário de dados.

## [0.7.0] - 2026-12-21

- Primeira carga real (21 tabelas, ~5,5 milhões de linhas); sincronização com listagem rápida,
  progresso e proteção contra tabelas grandes demais.

## [0.5.0] - 2026-12-16

- Plataforma Streamlit, sincronização pull a partir do servidor interno, Docker Compose,
  assistente de consultas com IA.
