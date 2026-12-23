# Plataforma de Consulta Contábil

A plataforma copia, uma vez por dia, os dados contábeis (e os números agregados da educação básica) do
Databricks para um banco PostgreSQL próprio e mostra tudo num site interno com login: painéis, consultas,
exportações em Excel e PDF e um modo para TV.

```mermaid
flowchart LR
    DBX[(Databricks<br/>dados oficiais)] -->|carga diária<br/>só leitura| SYNC[Carga<br/>Python, cron]
    SYNC --> PG[(PostgreSQL<br/>cópia local)]
    PG -->|só leitura| APP[Site<br/>Streamlit + login]
    PG -->|leitura_bi, IPs liberados| BI[Power BI]
    APP --> U[Administração e TV]
```

O site nunca conversa com o Databricks: só lê a cópia local. Isso deixa as telas rápidas e limita o acesso
aos dados oficiais a uma carga por dia.

## Por onde começar

| Quero... | Leia |
|---|---|
| Entender como as partes se encaixam | [Arquitetura](arquitetura.md) |
| Instalar num servidor novo | [Instalação no servidor](instalacao.md) |
| Atualizar, conferir a carga, cadastrar usuários | [Operação do dia a dia](operacao.md) |
| Saber o que protege os dados e o que fazer num incidente | [Segurança e incidentes](seguranca.md) |
| Ligar o Power BI ao banco | [Power BI](power-bi.md) |
| Atualizar esta documentação | [Como manter esta documentação](documentacao.md) |
| Ver o que mudou em cada versão | [Histórico de versões](versoes.md) |

## Telas

| Tela | O que mostra | Quem vê |
|---|---|---|
| Resumo do ano | Receitas, despesas e resultado, comparação com o ano anterior, despesas por departamento | Todos |
| Balancete, Razão, Orçado x realizado | Consultas contábeis com filtros e exportação | Administrador e usuário |
| Matrículas e metas | Alunos distintos por ano letivo contra a meta | Todos |
| Inadimplência e recebimentos | A receber, recebido, em aberto e evolução | Todos |
| Assistente de consultas | Perguntas em português viram consultas de leitura (quando a chave da IA está configurada) | Administrador e usuário |
| Usuários | Cadastro, perfis, desbloqueio e registro de acessos | Administrador |

O perfil **tela** (TV) vê só Resumo, Matrículas e Inadimplência, em modo TV, sem exportar.

!!! note "Dados da instituição"
    Esta documentação é genérica: nomes de servidores, endereços, entidades e senhas ficam só na
    configuração do servidor (`.env` e `config/instituicao.toml`) e na documentação interna do TI.
