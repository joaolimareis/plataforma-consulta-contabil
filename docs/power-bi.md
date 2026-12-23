# Power BI

O Power BI pode ler a cópia local em vez do Databricks: as atualizações dos relatórios deixam de usar o
SQL Warehouse e ficam mais rápidas. O acesso é só de leitura e só a partir de máquinas liberadas.

## Como o acesso é protegido

| Camada | Como |
|---|---|
| Usuário | `leitura_bi`: só leitura, vê `contabil` e `educacao`, não vê `acesso` (usuários e logins) |
| Máquinas | O banco aceita `leitura_bi` só dos IPs liberados; o resto da rede interna é recusado, até com o administrador |
| Rede | O TI libera a porta do banco no firewall só para esses mesmos IPs |
| Porta | Aberta por um arquivo separado (`instalacao/compose.banco-rede.yml`), ligado e desligado pelo `.env` |

## Ligar (no servidor)

1. No `.env`, acrescente `:instalacao/compose.banco-rede.yml` ao fim da linha `COMPOSE_FILE` e a linha
   `IP_BANCO_REDE=<IP do servidor na rede>`.
2. Crie o usuário (a senha aparece uma vez; entregue em particular):
   ```bash
   sh scripts/criar_leitura_bi.sh
   ```
3. Libere as máquinas (a do gateway do Power BI e, se precisar, as dos analistas):
   ```bash
   sh scripts/liberar_ip_banco.sh <IP1> <IP2>
   sudo docker compose up -d
   ```
4. Peça ao TI para liberar a porta (padrão 5433) só para esses IPs.

Para trocar a senha, rode `criar_leitura_bi.sh` de novo. Para trocar os IPs, rode `liberar_ip_banco.sh`
de novo com a lista nova. Para fechar a porta, tire o arquivo do `COMPOSE_FILE` e rode `docker compose up -d`.

## Conferir

Da máquina liberada:

```powershell
Test-NetConnection <IP do servidor> -Port 5433
```

Conectado com `leitura_bi`, `SELECT inet_client_addr();` deve mostrar o IP da máquina. Se mostrar um
endereço interno do Docker (172.x), a regra por IP não está valendo: avise antes de usar.

## Conectar no Power BI

1. **Obter dados → Banco de dados PostgreSQL**; servidor `<IP do servidor>:5433`, banco do `.env`
   (`BANCO_NOME`), modo **Importar**.
2. Credenciais: aba **Banco de dados**, usuário `leitura_bi`.
3. No gateway (Power BI online), a mesma fonte com o mesmo usuário. Nunca use o usuário administrador.

## Trocar a origem de um relatório que usa o Databricks

Numa cópia do `.pbix`, no **Editor avançado** de cada consulta:

```powerquery
Fonte = PostgreSQL.Database("<IP do servidor>:5433", "<BANCO_NOME>"),
Tabela = Fonte{[Schema="contabil", Item="fatorazao"]}[Data]
```

| Diferença em relação ao Databricks | O que fazer |
|---|---|
| Nomes de colunas em minúsculas | Ajustar os passos que citam colunas (`ContaCod` → `contacod`) |
| Só as entidades configuradas | Relatórios de outras entidades continuam no Databricks |
| Tabelas ignoradas na carga não existem | Conferir a lista em `config/instituicao.toml` |
| Educação só com colunas sem dados pessoais | Relatórios com nome ou documento de aluno continuam no Databricks |
| Atualizada uma vez por dia (madrugada) | Agendar o Power BI depois da carga |

Antes de publicar, confira um total conhecido (por exemplo, o resultado de um mês) entre a versão antiga
e a nova.
