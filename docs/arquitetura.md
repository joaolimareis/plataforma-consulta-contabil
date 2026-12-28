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
        NGINX[Nginx existente<br/>HTTPS] --> APP
    end
    DBX -->|SQL Warehouse<br/>Arrow em lotes| SYNC
    U[Navegador na rede interna] --> NGINX
    BI[Power BI / gateway<br/>IPs liberados] -->|leitura_bi, opcional| PG
    APP -->|estrutura + pergunta| LLM[(Claude / OpenAI / Azure OpenAI)]
```

| Container | Função | Fica ligado? |
|---|---|---|
| `banco` | PostgreSQL com a cópia dos dados. Só aceita conexões de dentro do servidor, salvo o acesso opcional do [Power BI](power-bi.md). | Sim |
| `plataforma` | Site Streamlit (porta 8501). Usa o usuário `leitura_plataforma`. | Sim |
| `sincronizacao` | Copia as tabelas do Databricks. Roda pelo cron e termina. | Não |

## Esquemas do banco

| Schema | Conteúdo |
|---|---|
| `contabil` | Tabelas copiadas (fatos: razão, saldos, orçamento, alocação; dimensões; bridges de hierarquia) |
| `educacao` | Educação básica: lista fechada de colunas, sem dados pessoais; aluno vira pseudônimo; histórico diário da inadimplência |
| `acesso` | Usuários, perfis, registro de acessos e exportações, fila do botão "Buscar dados novos" |
| `carga` | Área temporária da sincronização (fica vazia fora dela) |
| `plataforma` | `log_copia` (histórico das sincronizações) e `dicionario` (descrição das colunas) |

| Usuário do banco | Pode |
|---|---|
| administrador (`BANCO_ADMIN`) | Tudo; usado só pela carga e pela manutenção |
| `leitura_plataforma` | Ler `contabil`, `educacao` e `plataforma` (o site) |
| `acesso_plataforma` | Ler e gravar só no schema `acesso` (login e registros) |
| `leitura_bi` | O mesmo que `leitura_plataforma`, só a partir dos IPs liberados (opcional) |

## Sincronização

1. Uma trava no banco impede duas cargas ao mesmo tempo.
2. Pergunta à API do Unity Catalog (sem o SQL Warehouse) se a tabela de controle mudou. Se o catálogo já se
   mostrou confiável e não mudou, termina como `AGUARDANDO` sem ligar o Warehouse.
3. Confere na tabela de controle se há rodada nova da origem, com sucesso, mais nova que a da última carga.
   Se não houver, termina como `AGUARDANDO`. A conexão com o Databricks é uma só e sempre fechada no fim.
4. Lista as tabelas (`SHOW TABLES`), exceto as ignoradas. A estrutura de cada uma vem do dicionário da carga
   anterior; `DESCRIBE TABLE` só para tabela nova, no dia da carga completa ou quando a cópia falha.
5. Para cada tabela: `SELECT` no Databricks (só os anos recentes nas tabelas `incremental`, fora do dia da
   carga completa) → lotes Arrow de 50 mil linhas → `COPY` em `carga.<tabela>`; nas incrementais, os anos
   anteriores são copiados da tabela atual.
6. Cria os índices e troca `carga.<tabela>` por `contabil.<tabela>` numa transação.
7. Tabela acima de `max_linhas_por_tabela`: é pulada, o que foi gravado é descartado e a sincronização segue.
8. Grava o dicionário de dados e o registro em `plataforma.log_copia` (com o número de consultas feitas ao Databricks no log).

Sem novidade na origem, nada é copiado e a plataforma continua com os dados da última carga.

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

## Site e perfis

| Perfil | Vê |
|---|---|
| `admin` | Tudo, cadastro de usuários e pedido de carga nova |
| `usuario` | Consultas, painéis, exportações e o assistente (se configurado) |
| `tela` | Só os painéis, em modo TV; não exporta e não pede carga |

Sem login, o site mostra só a tela de entrada, sem menu. Cada login, tentativa errada e exportação fica em
`acesso.registro`; Excel e PDF levam "Gerado por e-mail em data".
