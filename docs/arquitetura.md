# Arquitetura

## Visão geral

```mermaid
flowchart TB
    subgraph Origem
        ERP[(Sistema contábil)] --> DBX[(Databricks<br/>views contábeis)]
    end
    subgraph Servidor [Servidor interno - Docker Compose]
        CRON[cron 05h/06h/07h] --> SYNC[container sincronizacao]
        SYNC -->|COPY + troca atômica| PG[(container banco<br/>PostgreSQL 16)]
        APP[container plataforma<br/>Streamlit] -->|usuário somente leitura| PG
    end
    DBX -->|SQL Warehouse<br/>Arrow em lotes| SYNC
    U[Navegador] --> APP
    APP -->|estrutura + pergunta| LLM[(Claude / OpenAI / Azure OpenAI)]
```

| Container | Função | Fica ligado? |
|---|---|---|
| `banco` | PostgreSQL com a cópia dos dados. Só aceita conexões de dentro do servidor. | Sim |
| `plataforma` | Site Streamlit (porta 8501). Usa o usuário `leitura_plataforma`. | Sim |
| `sincronizacao` | Copia as tabelas do Databricks. Roda pelo cron e termina. | Não |

## Esquemas do banco

| Schema | Conteúdo |
|---|---|
| `contabil` | Tabelas copiadas (fatos: razão, saldos, orçamento, alocação; dimensões; bridges de hierarquia) |
| `carga` | Área temporária da sincronização (fica vazia fora dela) |
| `plataforma` | `log_copia` (histórico das sincronizações) e `dicionario` (descrição das colunas) |

## Sincronização

1. Confere na tabela de controle se o pipeline de origem terminou hoje (configurável).
2. Lista as tabelas (`SHOW TABLES` + `DESCRIBE TABLE`), exceto as ignoradas.
3. Para cada tabela: `SELECT` no Databricks → lotes Arrow de 50 mil linhas → `COPY` em `carga.<tabela>`.
4. Cria os índices e troca `carga.<tabela>` por `contabil.<tabela>` numa transação.
5. Tabela acima de `max_linhas_por_tabela`: é pulada, o que foi gravado é descartado e a sincronização segue.
6. Grava o dicionário de dados e o registro em `plataforma.log_copia`.

Se a origem não terminou, nada é copiado e a plataforma continua com os dados do dia anterior.

## Convenções contábeis

- Em `fatorazao.valor` e nos saldos, **débito é positivo e crédito é negativo**.
- **Receitas** = `-SUM(valor)` das contas do grupo 3; **despesas** = `SUM(valor)` das contas do grupo 4.
- No orçamento, receitas são positivas e despesas negativas. A tela *Orçado x realizado* alinha os sinais por grupo.
- Hierarquias de conta e departamento usam as bridges (`bridgeconta`, `bridgedepartamento`).

## Assistente de consultas

```mermaid
sequenceDiagram
    participant U as Usuário
    participant P as Plataforma
    participant L as Provedor de IA
    participant B as PostgreSQL (somente leitura)
    U->>P: pergunta em português
    P->>L: pergunta + estrutura das tabelas + regras
    L-->>P: SQL + explicação
    P->>P: valida (SELECT, schema, entidades)
    P->>B: executa (transação read-only, 30 s, até 5.000 linhas)
    alt erro no SQL
        P->>L: erro do banco
        L-->>P: SQL corrigido
    end
    P->>L: resultado (opcional, IA_ENVIAR_RESULTADOS)
    L-->>P: resposta em texto
    P-->>U: resposta + tabela + "como foi calculado"
```

Camadas de proteção: validação do SQL, usuário do banco somente leitura, transação somente leitura,
`statement_timeout`, limite de linhas, restrição de entidades e registro das perguntas (sem os resultados).

## Configuração

| Onde | O quê |
|---|---|
| `config/instituicao.toml` (fora do Git) | Nome da instituição, entidades, origens do Databricks, tabelas ignoradas, regras do assistente |
| `.env` (fora do Git) | Senhas do banco, credenciais do Databricks, chave da IA, portas |
| `config/instituicao.exemplo.toml` | Modelo com dados fictícios (usado quando não há o arquivo real) |
