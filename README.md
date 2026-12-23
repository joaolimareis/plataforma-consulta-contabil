# Plataforma de Consulta Contábil

Plataforma web interna para consultar dados contábeis **sem custo de consulta no Databricks**.
Uma vez por dia, o servidor copia as tabelas contábeis do Databricks para um PostgreSQL local. Durante o dia,
relatórios, filtros, exportações e um **assistente com IA** consultam essa cópia.

> Projeto desenvolvido por **João Victor Reis de Lima**. Esta versão pública usa configuração e dados
> **fictícios**: nomes da instituição, entidades, catálogos e regras de negócio reais ficam fora do repositório.

## O problema

Cada consulta, dashboard ou relatório ligava o SQL Warehouse do Databricks, que cobra pelo tempo em que fica
ligado. Com muitas pessoas consultando ao longo do dia, o warehouse ficava ligado por horas.

## A solução

```mermaid
flowchart LR
    ERP[(Sistema contábil)] --> DBX[(Databricks)]
    subgraph Servidor interno [Servidor interno - Docker]
        SYNC[Sincronização diária<br/>05:00] --> PG[(PostgreSQL)]
        PG --> APP[Plataforma web<br/>Streamlit]
        APP --> IA{{Assistente com IA}}
    end
    DBX -- ~5 min por dia --> SYNC
    APP --> U[Usuários administrativos]
    IA -. pergunta + estrutura .-> LLM[(Provedor de IA)]
```

- O Databricks liga **uma vez por dia, por poucos minutos**, em vez de ficar ligado o dia todo.
- O custo do Databricks **não cresce** com o número de usuários.
- As consultas ficam mais rápidas (cache + índices + banco local).

## Funcionalidades

| Tela | O que faz |
|---|---|
| **Resumo do ano** | Receitas, despesas e resultado por mês, por departamento e por conta |
| **Balancete** | Saldo anterior, débitos, créditos e saldo atual; agrupamento por conta, departamento ou fundo |
| **Razão** | Lançamentos com filtros por lote, conta, departamento, fundo, histórico, valor, usuário |
| **Orçado x realizado** | Execução do orçamento por conta e por mês, com sinais alinhados |
| **Matrículas e metas** | Educação básica: matriculados por ano letivo e série, meta, meta de fé, reservas e saídas |
| **Inadimplência e recebimentos** | Educação básica: a receber, recebido, em aberto, evolução, recebimentos por mês e pontualidade |
| **Usuários** | Cadastro de quem pode entrar, perfis, desbloqueio e registro de acessos (administradores) |
| **Assistente de consultas** | Perguntas em português viram SQL, executado com segurança, e a resposta vem em texto + tabela |

- **Filtros avançados** em todas as telas: listas com busca, "código começa com", exclusões, hierarquia
  (conta/departamento com os subordinados), fundo, restrição, subconta, tipo de lote, faixa de valor etc.
- **Exportação Excel e PDF** com cabeçalho institucional, filtros aplicados, data dos dados e totais.
- **Controle de acesso**: login com conta Microsoft (Entra ID) e/ou e-mail e senha, só para usuários
  cadastrados; senhas com scrypt, bloqueio por tentativas, senha temporária e registro de acessos.
- **Restrição de entidades**: a plataforma e o assistente só enxergam as entidades configuradas.

## Destaques técnicos

- **Sincronização robusta** (`sincronizacao/sincronizar.py`): descobre as tabelas sozinha, baixa em lotes Arrow,
  grava com `COPY`, cria índices e **troca as tabelas numa transação** (ninguém vê tabela vazia). Confere se o
  pipeline de origem terminou, pula tabelas acima de um limite de linhas, registra cada execução e não repete
  o trabalho se já sincronizou no dia. Autenticação por usuário de serviço (OAuth M2M), token ou login no navegador.
- **Assistente com IA seguro** (`core/ia.py`): a IA recebe só a **estrutura** das tabelas e as regras de negócio;
  o SQL gerado é **validado** (só leitura, só tabelas permitidas, só entidades permitidas) e executado com um
  **usuário somente leitura**, em transação somente leitura e com limite de tempo. Se a consulta falha, a IA
  recebe o erro e corrige. Funciona com Claude, OpenAI ou Azure OpenAI.
- **Configuração separada do código** (`config/`): o mesmo código serve a qualquer instituição.
- **Qualidade**: testes de unidade e de integração (com Databricks simulado), padrão de código com ruff e
  CI no GitHub Actions e no Azure Pipelines.

## Tecnologias

Python 3.12 · Streamlit · PostgreSQL 16 · Docker Compose · Databricks SQL Connector (Arrow) · pandas ·
SQLAlchemy/psycopg 3 · Plotly · openpyxl · ReportLab · OpenAI/Anthropic SDK · pytest · ruff

## Rodar localmente (com dados fictícios)

```bash
cp .env.example .env                      # e troque as senhas
docker compose up -d --build
docker compose run --rm -v "$PWD/dados_exemplo:/app/dados_exemplo" plataforma \
  python dados_exemplo/gerar_dados_exemplo.py "postgresql+psycopg://admin_contabil:SENHA_ADMIN@banco:5432/contabil"
docker compose exec plataforma python scripts/criar_admin.py --email voce@exemplo.com --nome "Seu Nome"
# abra http://localhost:8501 e entre com a senha temporária mostrada acima
```

## Testes

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
pytest                                                    # testes de unidade
POSTGRES_TESTE_URL="postgresql://postgres:senha@localhost:5432/postgres" pytest   # + integração
```

## Estrutura

```
app.py                  menu e páginas
paginas/                uma tela por arquivo
core/                   configuração, banco, interface, filtros, exportação e IA
sincronizacao/          cópia diária Databricks -> PostgreSQL
scripts/                exportação do razão, migrações SQL, atalho para o banco
config/                 configuração da instituição (o arquivo real não vai para o Git)
dados_exemplo/          estrutura das tabelas e gerador de dados fictícios
tests/                  testes de unidade e de integração
instalacao/             cron e Nginx
docs/                   arquitetura, instalação e operação
```

## Documentação

A documentação fica em `docs/` (Docs-as-Code) e vira um site a cada push: `mkdocs serve` para ver localmente.

- [Início](docs/index.md)
- [Arquitetura](docs/arquitetura.md)
- [Instalação no servidor](docs/instalacao.md)
- [Operação do dia a dia](docs/operacao.md)
- [Segurança e incidentes](docs/seguranca.md)
- [Power BI](docs/power-bi.md)
- [Como manter a documentação](docs/documentacao.md)
- [Histórico de versões](CHANGELOG.md)
